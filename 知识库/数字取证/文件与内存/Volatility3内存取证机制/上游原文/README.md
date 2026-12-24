# 上游原文：volatilityfoundation/volatility3 v2.28.2

本目录保存本专题引用的 Volatility3 上游原文、文档与许可文件，供静态复核使用。所有文件取自 `volatilityfoundation/volatility3` 标签 `v2.28.2`（提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`），许可为 Volatility Software License 1.0（根目录 `LICENSE.txt`，含 copyleft/衍生作品条款，详见下文），取得日期 2026-12-21。未安装、导入或运行 Volatility3、任何插件、符号表下载或内存镜像；本目录仅作原文归档与校验。

## 固定版本与取得方式

- 仓库：<https://github.com/volatilityfoundation/volatility3>，标签 `v2.28.2`，提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`，取得日期 2026-12-21。
- 取得方式：浅克隆后按清单选取（`git clone --depth 1 --branch v2.28.2`，仅检出固定提交工作树；经本地代理访问 GitHub），从工作树逐文件原样复制，未修改原始字节，未使用标签压缩包；未检出历史与其它分支。
- 行尾说明：归档文件保留 Git 工作树原始字节。若检出环境启用 `core.autocrlf`，文本文件行尾为 CRLF（本归档实际为 CRLF）；本专题 Markdown 中展示的代码块在抽取时去掉行尾回车符以保持 LF，代码字符未改动。`SHA256SUMS.txt` 按归档文件原始字节计算。

## 许可提示

- 根目录 `LICENSE.txt` 为 Volatility Software License 1.0，不是常见的 MIT/Apache/BSD 模板；其中包含对分发、修改和衍生作品的条款（含 copyleft 性质的要求）。本专题只做原文归档与中文注释/机制分析，不重新分发修改后的 Volatility3 源码；如需再分发本目录文件或注释中的派生内容，应先阅读 `LICENSE.txt` 全文并按许可履行义务。本专题不提供法律意见。

## 选取与排除范围

- 选取：根目录 `LICENSE.txt`、`README.md`、`pyproject.toml`、`vol.py`、`volshell.py`、`API_CHANGES.md`；`doc/source/` 的基础文档 8 篇（`index.rst`、`basics.rst`、`simple-plugin.rst`、`complex-plugin.rst`、`using-as-a-library.rst`、`symbol-tables.rst`、`vol-cli.rst`、`volshell.rst`）；`volatility3/framework/` 顶层的 `__init__.py`、`exceptions.py`、`deprecation.py`、`versionutils.py`；`automagic/` 全部 8 个文件；`configuration/` 全部 2 个文件；`contexts/__init__.py`；`interfaces/` 全部 9 个文件；`layers/` 顶层 13 个文件与 `layers/scanners/__init__.py`；`objects/` 全部 3 个文件；`plugins/` 顶层 9 个文件；`renderers/` 全部 3 个文件；`symbols/` 全部 5 个文件；`volatility3/cli/` 6 个文件（含 `volshell/__init__.py`、`volshell/generic.py`）；`volatility3/schemas/__init__.py` 与 `schema-6.3.0.json`；插件样本 10 个：`windows/pslist.py`、`windows/psscan.py`、`windows/poolscanner.py`、`windows/cmdline.py`、`windows/netscan.py`、`windows/netstat.py`、`windows/malware/malfind.py`、`windows/registry/hivelist.py`、`linux/pslist.py`、`mac/pslist.py`。
- 归档中用 `volatility3/framework/plugins/windows/poolscanner.py` 替换了早期候选的 `doc/source/vol2to3.rst`，以保持 90 个文件并覆盖池扫描机制。
- 排除（未归档）：`.github/`、测试目录、`development/`、`volatility3/symbols/` 符号包与任何内存镜像；`framework/layers/` 中除清单外的平台/格式层实现（`swap` 等未列入清单的层文件）；`framework/plugins/` 下除上述 10 个样本外的其它插件（包括其它 windows/registry、windows/filescan、windows/handles、linux/mac 的其余插件）；`doc/source/` 的其余文档（含 `vol2to3.rst` 等）；`volatility3/schemas/` 的其它版本 schema 文件；`volatility3/cli/volshell/` 之外的调试/辅助脚本；打包与构建配置、依赖锁文件、第三方子模块与所有二进制文件。
- 单个文件均小于 5 MB；最大文件为 `Volatility3-v2.28.2/volatility3/framework/objects/__init__.py`（40,023 字节）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `根目录` | 6 | 16,904 | 456 |
| `doc/source/` | 8 | 93,147 | 1,651 |
| `volatility3/framework/（顶层）` | 4 | 22,093 | 551 |
| `volatility3/framework/automagic/` | 8 | 119,999 | 2,851 |
| `volatility3/framework/configuration/` | 2 | 29,574 | 732 |
| `volatility3/framework/contexts/` | 1 | 19,007 | 464 |
| `volatility3/framework/interfaces/` | 9 | 132,143 | 3,348 |
| `volatility3/framework/layers/` | 14 | 143,116 | 3,528 |
| `volatility3/framework/objects/` | 3 | 57,432 | 1,488 |
| `volatility3/framework/renderers/` | 3 | 28,501 | 756 |
| `volatility3/framework/symbols/` | 5 | 60,751 | 1,436 |
| `volatility3/cli/` | 6 | 128,263 | 3,212 |
| `volatility3/schemas/` | 2 | 16,953 | 666 |
| `volatility3/framework/plugins/windows/` | 8 | 136,974 | 3,404 |
| `volatility3/framework/plugins/linux/` | 1 | 12,250 | 327 |
| `volatility3/framework/plugins/mac/` | 1 | 12,656 | 339 |
| `volatility3/framework/plugins/` | 9 | 57,335 | 1,451 |
| 合计 | 90 | 1,087,098 | 26,660 |

## 校验文件

- `SHA256SUMS.txt`：90 行，11,261 字节，SHA-256 为 `466c700923e48d6f9598229f9c2cc0e9ff168288a7d1d5b8ab1025ac21665851`。路径相对本目录（形如 `Volatility3-v2.28.2/volatility3/framework/contexts/__init__.py`），两空格分隔，UTF-8 无 BOM、LF，不含 `README.md` 与自身。
- 复验：在本目录（`上游原文/`）执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。生成后已逐项复算，90/90 一致。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `Volatility3-v2.28.2/API_CHANGES.md` | 3,739 | 146 | `645719e73cc9df97` |
| 2 | `Volatility3-v2.28.2/LICENSE.txt` | 3,956 | 46 | `160b57ccd7f7a66e` |
| 3 | `Volatility3-v2.28.2/README.md` | 5,888 | 136 | `7999194ba48e7048` |
| 4 | `Volatility3-v2.28.2/doc/source/basics.rst` | 13,072 | 176 | `8b26043b4e8e6a2e` |
| 5 | `Volatility3-v2.28.2/doc/source/complex-plugin.rst` | 21,259 | 357 | `4c3e6b9b339f893c` |
| 6 | `Volatility3-v2.28.2/doc/source/index.rst` | 850 | 44 | `d2024bc51249ec46` |
| 7 | `Volatility3-v2.28.2/doc/source/simple-plugin.rst` | 17,841 | 309 | `760ff450713ba295` |
| 8 | `Volatility3-v2.28.2/doc/source/symbol-tables.rst` | 6,634 | 97 | `5a22047522b702f0` |
| 9 | `Volatility3-v2.28.2/doc/source/using-as-a-library.rst` | 14,278 | 263 | `3d42371d7003ab5d` |
| 10 | `Volatility3-v2.28.2/doc/source/vol-cli.rst` | 6,997 | 158 | `d5b8554aacd53f04` |
| 11 | `Volatility3-v2.28.2/doc/source/volshell.rst` | 12,216 | 247 | `3d5c5d2a6a870387` |
| 12 | `Volatility3-v2.28.2/pyproject.toml` | 2,469 | 101 | `b2b73f3ee8ff0921` |
| 13 | `Volatility3-v2.28.2/vol.py` | 520 | 16 | `e04155fd0da0aa43` |
| 14 | `Volatility3-v2.28.2/volatility3/cli/__init__.py` | 38,249 | 942 | `9c9fd5757642634e` |
| 15 | `Volatility3-v2.28.2/volatility3/cli/text_filter.py` | 3,326 | 99 | `c79df05b8059c869` |
| 16 | `Volatility3-v2.28.2/volatility3/cli/text_renderer.py` | 27,608 | 744 | `d895ca44613f4bfa` |
| 17 | `Volatility3-v2.28.2/volatility3/cli/volargparse.py` | 5,091 | 117 | `b2f8ca457bc92cc2` |
| 18 | `Volatility3-v2.28.2/volatility3/cli/volshell/__init__.py` | 14,631 | 411 | `55d598ffe9e34cf5` |
| 19 | `Volatility3-v2.28.2/volatility3/cli/volshell/generic.py` | 39,358 | 899 | `89d7efd8f5b5eacd` |
| 20 | `Volatility3-v2.28.2/volatility3/framework/__init__.py` | 8,460 | 216 | `7d1c956f765573ea` |
| 21 | `Volatility3-v2.28.2/volatility3/framework/automagic/__init__.py` | 6,245 | 141 | `d7e60e39e584cc42` |
| 22 | `Volatility3-v2.28.2/volatility3/framework/automagic/construct_layers.py` | 3,903 | 87 | `c213f0f8ef92b20c` |
| 23 | `Volatility3-v2.28.2/volatility3/framework/automagic/linux.py` | 17,807 | 428 | `9a7552104cc1ebf8` |
| 24 | `Volatility3-v2.28.2/volatility3/framework/automagic/pdbscan.py` | 23,837 | 535 | `add0e38aa1fc9cd0` |
| 25 | `Volatility3-v2.28.2/volatility3/framework/automagic/stacker.py` | 14,571 | 334 | `f035dfb079b5003a` |
| 26 | `Volatility3-v2.28.2/volatility3/framework/automagic/symbol_cache.py` | 23,196 | 586 | `36a38595bc8ee812` |
| 27 | `Volatility3-v2.28.2/volatility3/framework/automagic/symbol_finder.py` | 8,269 | 199 | `b662b97446e717c6` |
| 28 | `Volatility3-v2.28.2/volatility3/framework/automagic/windows.py` | 22,171 | 541 | `a55733f6f4385255` |
| 29 | `Volatility3-v2.28.2/volatility3/framework/configuration/__init__.py` | 270 | 5 | `3b75f74d5fabf7dd` |
| 30 | `Volatility3-v2.28.2/volatility3/framework/configuration/requirements.py` | 29,304 | 727 | `bb2048d4f9443be3` |
| 31 | `Volatility3-v2.28.2/volatility3/framework/contexts/__init__.py` | 19,007 | 464 | `741a21b045aad6b6` |
| 32 | `Volatility3-v2.28.2/volatility3/framework/deprecation.py` | 6,845 | 147 | `f685d77d366fdc90` |
| 33 | `Volatility3-v2.28.2/volatility3/framework/exceptions.py` | 5,864 | 165 | `0bbb9bd00d44d4d1` |
| 34 | `Volatility3-v2.28.2/volatility3/framework/interfaces/__init__.py` | 966 | 24 | `63e8e0431f923352` |
| 35 | `Volatility3-v2.28.2/volatility3/framework/interfaces/automagic.py` | 6,952 | 167 | `c7423731763d98e0` |
| 36 | `Volatility3-v2.28.2/volatility3/framework/interfaces/configuration.py` | 32,875 | 818 | `b2886c3e1a012bda` |
| 37 | `Volatility3-v2.28.2/volatility3/framework/interfaces/context.py` | 14,063 | 368 | `6918a29cebef481d` |
| 38 | `Volatility3-v2.28.2/volatility3/framework/interfaces/layers.py` | 29,804 | 726 | `e90f2ed88141d4a9` |
| 39 | `Volatility3-v2.28.2/volatility3/framework/interfaces/objects.py` | 14,774 | 371 | `1e16817ab30f8eed` |
| 40 | `Volatility3-v2.28.2/volatility3/framework/interfaces/plugins.py` | 6,996 | 169 | `db7fefe03732bc4d` |
| 41 | `Volatility3-v2.28.2/volatility3/framework/interfaces/renderers.py` | 10,472 | 312 | `05ba558986cb2ad3` |
| 42 | `Volatility3-v2.28.2/volatility3/framework/interfaces/symbols.py` | 15,241 | 393 | `00980f1879f88131` |
| 43 | `Volatility3-v2.28.2/volatility3/framework/layers/__init__.py` | 190 | 3 | `4619b572c1c7d323` |
| 44 | `Volatility3-v2.28.2/volatility3/framework/layers/avml.py` | 8,904 | 230 | `43d8711ddaae474c` |
| 45 | `Volatility3-v2.28.2/volatility3/framework/layers/crash.py` | 11,895 | 290 | `63ee7586d8c335a7` |
| 46 | `Volatility3-v2.28.2/volatility3/framework/layers/elf.py` | 5,081 | 137 | `cfaa541b2c0b5122` |
| 47 | `Volatility3-v2.28.2/volatility3/framework/layers/intel.py` | 26,039 | 645 | `03e1cf15935dd34b` |
| 48 | `Volatility3-v2.28.2/volatility3/framework/layers/lime.py` | 3,965 | 110 | `5856125ed796da4a` |
| 49 | `Volatility3-v2.28.2/volatility3/framework/layers/linear.py` | 4,116 | 95 | `6e8462398c4b32a7` |
| 50 | `Volatility3-v2.28.2/volatility3/framework/layers/physical.py` | 8,409 | 222 | `2e90785825b0b4a0` |
| 51 | `Volatility3-v2.28.2/volatility3/framework/layers/qemu.py` | 22,612 | 505 | `85bf72fd4628b90f` |
| 52 | `Volatility3-v2.28.2/volatility3/framework/layers/registry.py` | 14,740 | 370 | `7d459662a811daa8` |
| 53 | `Volatility3-v2.28.2/volatility3/framework/layers/resources.py` | 13,742 | 336 | `c7629d8d3cc97d44` |
| 54 | `Volatility3-v2.28.2/volatility3/framework/layers/scanners/__init__.py` | 5,328 | 143 | `242453c7099a969b` |
| 55 | `Volatility3-v2.28.2/volatility3/framework/layers/segmented.py` | 7,380 | 187 | `f960c24346b192c8` |
| 56 | `Volatility3-v2.28.2/volatility3/framework/layers/vmware.py` | 10,715 | 255 | `ee377d62bb7bea1a` |
| 57 | `Volatility3-v2.28.2/volatility3/framework/objects/__init__.py` | 40,023 | 1,035 | `81b1b9bb88ebe0d2` |
| 58 | `Volatility3-v2.28.2/volatility3/framework/objects/templates.py` | 5,527 | 139 | `ba41124145984e63` |
| 59 | `Volatility3-v2.28.2/volatility3/framework/objects/utility.py` | 11,882 | 314 | `ec39cae35074c9b1` |
| 60 | `Volatility3-v2.28.2/volatility3/framework/plugins/__init__.py` | 2,593 | 67 | `bbfc0bc6836e80ad` |
| 61 | `Volatility3-v2.28.2/volatility3/framework/plugins/banners.py` | 3,736 | 98 | `b7d7db12f3741cbd` |
| 62 | `Volatility3-v2.28.2/volatility3/framework/plugins/configwriter.py` | 2,205 | 62 | `f6ab056d26a80cb2` |
| 63 | `Volatility3-v2.28.2/volatility3/framework/plugins/isfinfo.py` | 8,398 | 204 | `5cf9557a9be2b002` |
| 64 | `Volatility3-v2.28.2/volatility3/framework/plugins/layerwriter.py` | 5,779 | 137 | `05cce256299bd5a3` |
| 65 | `Volatility3-v2.28.2/volatility3/framework/plugins/linux/pslist.py` | 12,250 | 327 | `f2315775364a6883` |
| 66 | `Volatility3-v2.28.2/volatility3/framework/plugins/mac/pslist.py` | 12,656 | 339 | `27bdcb6238a88514` |
| 67 | `Volatility3-v2.28.2/volatility3/framework/plugins/regexscan.py` | 3,719 | 97 | `9814ab301d9d810e` |
| 68 | `Volatility3-v2.28.2/volatility3/framework/plugins/timeliner.py` | 13,266 | 336 | `bc696bda70ed23ff` |
| 69 | `Volatility3-v2.28.2/volatility3/framework/plugins/vmscan.py` | 8,911 | 224 | `589c2cba40c51f55` |
| 70 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/cmdline.py` | 4,132 | 114 | `a16803cd76eeb2d9` |
| 71 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/malware/malfind.py` | 11,803 | 296 | `77dad3bba2529651` |
| 72 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/netscan.py` | 23,009 | 524 | `e19f90d761202a20` |
| 73 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/netstat.py` | 32,475 | 805 | `cc3d0da161bf87f6` |
| 74 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/poolscanner.py` | 23,794 | 609 | `747ffe9dc4baef3f` |
| 75 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/pslist.py` | 14,181 | 371 | `1733804da35a9c93` |
| 76 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/psscan.py` | 13,462 | 356 | `d8b72b71e0b3b801` |
| 77 | `Volatility3-v2.28.2/volatility3/framework/plugins/windows/registry/hivelist.py` | 14,118 | 329 | `963e155cb4804cd6` |
| 78 | `Volatility3-v2.28.2/volatility3/framework/plugins/yarascan.py` | 8,728 | 226 | `5c792bff0d3865b7` |
| 79 | `Volatility3-v2.28.2/volatility3/framework/renderers/__init__.py` | 20,221 | 515 | `39bff6b485215144` |
| 80 | `Volatility3-v2.28.2/volatility3/framework/renderers/conversion.py` | 5,418 | 150 | `8054538ccc5d818e` |
| 81 | `Volatility3-v2.28.2/volatility3/framework/renderers/format_hints.py` | 2,862 | 91 | `d8415f88a65332da` |
| 82 | `Volatility3-v2.28.2/volatility3/framework/symbols/__init__.py` | 14,360 | 349 | `06ce91a1dfe2e3f7` |
| 83 | `Volatility3-v2.28.2/volatility3/framework/symbols/intermed.py` | 36,568 | 839 | `68d5cdc2be4a7ea0` |
| 84 | `Volatility3-v2.28.2/volatility3/framework/symbols/metadata.py` | 3,718 | 105 | `c78ae16d77a32367` |
| 85 | `Volatility3-v2.28.2/volatility3/framework/symbols/native.py` | 5,237 | 116 | `e23efb9ff59054cd` |
| 86 | `Volatility3-v2.28.2/volatility3/framework/symbols/wrappers.py` | 868 | 27 | `3d4cfd1818f7de8d` |
| 87 | `Volatility3-v2.28.2/volatility3/framework/versionutils.py` | 924 | 23 | `bb6d43f80c41cebd` |
| 88 | `Volatility3-v2.28.2/volatility3/schemas/__init__.py` | 5,706 | 159 | `75c3f45130ef9f7b` |
| 89 | `Volatility3-v2.28.2/volatility3/schemas/schema-6.3.0.json` | 11,247 | 507 | `efa6a55a086cfddb` |
| 90 | `Volatility3-v2.28.2/volshell.py` | 332 | 11 | `d96f0a5846a6156c` |

说明：

- 行数按 LF 分行统计；CRLF 文件的 `\r` 不计入行数统计中的行分隔。归档字节与行尾以此目录实际文件为准，SHA-256 清单按原始字节计算。完整 SHA-256 以 `SHA256SUMS.txt` 为准，表中只列前 16 位便于快速核对。
- 原文版权头与 `LICENSE.txt`（Volatility Software License 1.0）保留原样；引用或再分发请遵守该许可。
- 本目录 `README.md` 由项目自行补写（许可 MIT），不在 `SHA256SUMS.txt` 中。

<!-- kb-navigation:start -->

- [Volatility3-v2.28.2/](Volatility3-v2.28.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
