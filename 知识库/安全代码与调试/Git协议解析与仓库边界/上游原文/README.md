# Git 2.98.0 上游原文归档说明

本目录保存本专题的 90 个上游归档文件与 `SHA256SUMS.txt`，对应 git 标签 `v2.98.0`（annotated tag 对象 `b60b2389f55791d8feaca2ecfc362d3a745eb110`，解引用提交 `dec13ab65fd1479d0d70a320aeac692fd289dcf2`，提交日期 2026-12-21）。全部内容为静态阅读，未安装、未编译、未执行、未实测任何 Git 组件、测试或脚本。专题总说明见 [专题 README](../README.md)，主文见 [机制与源码拆解](../机制与源码拆解.md)，检测草稿见 [检测映射](../检测映射.md)，逐段节选见 [拆解注释索引](../拆解注释/README.md)，来源说明见 [来源说明](../../../参考资料/来源说明/红队与对抗/Git协议解析与仓库边界.md)。

## 固定版本与许可

- 上游仓库：`https://github.com/git/git`
- 标签：`v2.98.0`（annotated tag）
- 标签对象：`b60b2389f55791d8feaca2ecfc362d3a745eb110`
- 标签者与标签时间：`Junio C Hamano <gitster@pobox.com>`，`1797861813 -0800`（2026-12-21）
- 标签消息：`Git 2.98`，附 `-----BEGIN PGP SIGNATURE-----` 签名块；未导入密钥、未验证签名
- 解引用提交：`dec13ab65fd1479d0d70a320aeac692fd289dcf2`
- 提交树：`6a55152821aa09d3e2df6e22624f333ac7595606`
- 父提交：`d6f672ee67c1a10a1a4cfdb238bb39515d15734d`
- 作者与提交者：`Junio C Hamano <gitster@pobox.com>`，时间 `1797861805 -0800`（2026-12-21）
- 提交消息：`Git 2.98` 与 `Signed-off-by: Junio C Hamano <gitster@pobox.com>`（无 PGP 签名文本）
- 版本声明：`GIT-VERSION-GEN` 第 3 行 `DEF_VER=v2.98.0`
- 取得与归档日期：2026-12-23
- 许可文件：`COPYING` 与 `LGPL-2.1` 按原始字节归档；本专题不作法律解释

## 选取与排除

归档只保留能支撑协议解析与仓库边界分析的文档与源码，共 5 组 90 个文件：组一为根目录、许可、协议与格式文档；组二为 pkt-line、协议握手与 fetch/push/传输客户端；组三为 upload-pack/receive-pack 与 pack 编解码；组四为对象库、引用、reftable 与 fsck；组五为配置、路径、钩子、子模块、凭据、HTTP 与仓库边界。选取时要求文件为合法 UTF-8、不含回车、非空、小于 5,000,000 字节、带末尾换行，以便行号与字节稳定对应。

未选入的 4,791 个条目主要包括：测试套件 `t/`、大量历史发布说明与其他文档、翻译文件 `po/`、GUI 子项目 `git-gui/` 与 `gitk-git/`、`contrib/`、`compat/` 平台适配、`tools/`、`ci/` 与其他辅助目录；同时也排除 3 个 `120000` 符号链接 blob（`RelNotes`、`subprojects/git-gui`、`subprojects/gitk`）与 1 个本地对象缺失的 gitlink（`sha1collisiondetection`）。完整项目节点分布与未选数量见下表。

| 顶层目录 | 全树条目数 | 已归档 | 未选条目数 |
| --- | ---: | ---: | ---: |
| `t/` | 2564 | 0 | 2564 |
| `Documentation/` | 992 | 14 | 978 |
| `(root)` | 532 | 58 | 474 |
| `builtin/` | 130 | 6 | 124 |
| `compat/` | 107 | 0 | 107 |
| `contrib/` | 90 | 0 | 90 |
| `git-gui/` | 89 | 0 | 89 |
| `tools/` | 43 | 0 | 43 |
| `reftable/` | 41 | 5 | 36 |
| `perl/` | 31 | 0 | 31 |
| `po/` | 29 | 0 | 29 |
| `gitk-git/` | 26 | 0 | 26 |
| `mergetools/` | 24 | 0 | 24 |
| `trace2/` | 22 | 0 | 22 |
| `templates/` | 21 | 0 | 21 |
| `ci/` | 20 | 0 | 20 |
| `gitweb/` | 18 | 0 | 18 |
| `xdiff/` | 15 | 0 | 15 |
| `odb/` | 14 | 3 | 11 |
| `oss-fuzz/` | 12 | 0 | 12 |
| `refs/` | 9 | 4 | 5 |
| `subprojects/` | 8 | 0 | 8 |
| `.github/` | 7 | 0 | 7 |
| `src/` | 7 | 0 | 7 |
| `ewah/` | 6 | 0 | 6 |
| `negotiator/` | 6 | 0 | 6 |
| `sha1dc/` | 6 | 0 | 6 |
| `sha256/` | 5 | 0 | 5 |
| `bin-wrappers/` | 3 | 0 | 3 |
| `block-sha1/` | 2 | 0 | 2 |
| `compiler-tricks/` | 1 | 0 | 1 |
| `sha1/` | 1 | 0 | 1 |
| 合计 | 4881 | 90 | 4791 |

## 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、协议与格式文档 | 19 | 400,382 | 10,052 |
| pkt-line、协议握手与 fetch/push/传输客户端 | 16 | 334,985 | 12,339 |
| upload-pack/receive-pack 与 pack 编解码 | 16 | 539,279 | 19,926 |
| 对象库、引用、reftable 与 fsck | 20 | 837,072 | 30,795 |
| 配置、路径、钩子、子模块、凭据、HTTP 与仓库边界 | 19 | 858,059 | 31,997 |
| 合计 | 90 | 2,969,777 | 105,109 |

单文件最大为 `builtin/pack-objects.c`，155,161 字节、5,584 行。

## 全树扫描与归档统计

- 全树条目 4,881 个：其中 blob 4,880 个（其中 3 个为 120000 符号链接 blob）、gitlink 1 个（`sha1collisiondetection`，模式 `160000`）；模式分布为 `100644` 3569 个、`100755` 1308 个、`120000` 3 个、`160000` 1 个。
- 全树 blob 合计 51,863,928 字节、1,742,760 行。
- 全树含回车字节文件 7 个，空文件 15 个，非合法 UTF-8 文件 24 个，无末尾换行文件 20 个，达到或超过 5,000,000 字节的文件 0 个。
- 仅排除含回车、空文件与超大文件后的候选为 4,858 个（4,880 减 7 减 15）；归档取舍在候选之上另要求合法 UTF-8 与末尾换行。
- 全树禁用字面量命中 514 个文件、2,218 行：K1 466 行、K2 38 行、K3 0 行、K4 0 行、K5 14 行、K6 1,700 行、K7 0 行。
- 归档 90 个文件合计 2,969,777 字节、105,109 行；全部为合法 UTF-8、无 CR、非空、小于 5,000,000 字节，无末尾换行的归档文件 0 个。
- 归档禁用字面量命中 15 个文件、30 行：K1 25 行、K2 2 行、K6 3 行，其余类别为 0；这些行均未被选入五篇注释的节选区间。

全树中未进入归档的不合格文件清单（均为全树统计，不在归档内）：

- 含回车字节（7）：`gitweb/static/git-favicon.png`、`gitweb/static/git-logo.png`、`t/lib-gpg/gpgsm_cert.p12`、`t/t0013/shattered-1.pdf`、`t/t5000/huge-object`、`t/test-binary-1.png`、`t/test-binary-2.png`。
- 空文件（15）：`contrib/credential/netrc/test.netrc.gpg`、`t/greplint/bare-grep-lint-ok.expect`、`t/greplint/filter-command-substitution.expect`、`t/greplint/filter-pipe-input.expect`、`t/greplint/filter-pipe-output.expect`、`t/greplint/filter-redirect-output.expect`、`t/greplint/filter-stdin-redirect.expect`、`t/greplint/grep-as-argument.expect`、`t/greplint/grep-as-value.expect`、`t/t5100/empty`、`t/t5100/msg0013`、`t/t5100/msg0015`、`t/t5100/patch0007`、`t/t5100/patch0008`、`t/t5100/patch0013`。
- 非合法 UTF-8（24）：`git-gui/lib/git-gui.ico`、`gitweb/static/git-favicon.png`、`gitweb/static/git-logo.png`、`t/lib-gpg/gpgsm_cert.p12`、`t/t0013/shattered-1.pdf`、`t/t3434/ISO8859-1.txt`、`t/t3434/eucJP.txt`、`t/t3900/ISO8859-1.txt`、`t/t3900/UTF-16.txt`、`t/t3900/eucJP.txt`、`t/t3901/8859-1.txt`、`t/t4201-shortlog.sh`、`t/t5000/huge-object`、`t/t5003/infozip-symlinks.zip`、`t/t5004/big-pack.zip`、`t/t5100/patch0005`、`t/t5319/no-objects.midx`、`t/t7813-grep-icase-iso.sh`、`t/t8005/euc-japan.txt`、`t/t8005/sjis.txt`、`t/t9350/broken-iso-8859-7-commit-message.txt`、`t/t9350/simple-iso-8859-7-commit-message.txt`、`t/test-binary-1.png`、`t/test-binary-2.png`。
- 达到或超过 5,000,000 字节：0 个。

## 完整文件清单

以下列出归档目录 `git-v2.98.0/` 下的全部 90 个文件；路径均相对归档根，SHA-256 列为前 12 位摘要，完整值见 `SHA256SUMS.txt`。

### 根目录、许可、协议与格式文档

| 文件路径 | 字节 | 行数 | SHA-256 前 12 位 | 禁用命中 |
| --- | ---: | ---: | --- | --- |
| `COPYING` | 18,765 | 360 | `5b2198d1645f` | — |
| `LGPL-2.1` | 26,859 | 520 | `1922f45d2c49` | — |
| `README.md` | 3,808 | 75 | `da0bd9ed3f4e` | — |
| `SECURITY.md` | 2,136 | 55 | `19b4685d8789` | — |
| `GIT-VERSION-GEN` | 2,451 | 106 | `f249db22b51b` | — |
| `Documentation/RelNotes/2.98.0.adoc` | 56,608 | 1,160 | `d3890d800c8b` | — |
| `Documentation/gitprotocol-common.adoc` | 3,179 | 120 | `bcb00e39ed96` | — |
| `Documentation/gitprotocol-capabilities.adoc` | 15,311 | 396 | `daa6f4477fa0` | — |
| `Documentation/gitprotocol-pack.adoc` | 27,693 | 727 | `7b65e9c17d41` | — |
| `Documentation/gitprotocol-v2.adoc` | 36,808 | 904 | `64ef6a810d28` | — |
| `Documentation/gitprotocol-http.adoc` | 18,078 | 544 | `7eef045c485e` | K1 L366,443,463,477,480,528 |
| `Documentation/gitformat-pack.adoc` | 27,494 | 704 | `ec285ba4f4e1` | — |
| `Documentation/gitformat-bundle.adoc` | 3,256 | 111 | `699b92c6b6a3` | — |
| `Documentation/gitignore.adoc` | 9,535 | 253 | `5f80b81bb6b1` | — |
| `Documentation/gitattributes.adoc` | 50,608 | 1,385 | `4ca89456d5b3` | K6 L734,830 |
| `Documentation/gitcredentials.adoc` | 12,183 | 335 | `9add927564a2` | — |
| `Documentation/githooks.adoc` | 33,020 | 830 | `5b3808fb0dcd` | — |
| `Documentation/technical/partial-clone.adoc` | 15,065 | 369 | `8deb20f75663` | — |
| `Documentation/technical/reftable.adoc` | 37,525 | 1,098 | `41cbe4aa9fe7` | — |

### pkt-line、协议握手与 fetch/push/传输客户端

| 文件路径 | 字节 | 行数 | SHA-256 前 12 位 | 禁用命中 |
| --- | ---: | ---: | --- | --- |
| `pkt-line.c` | 16,825 | 711 | `708420106f01` | — |
| `pkt-line.h` | 9,240 | 254 | `972cec291ca2` | — |
| `sideband.c` | 13,164 | 479 | `a904c66d4433` | — |
| `sideband.h` | 1,618 | 47 | `bc0e9089ffc9` | — |
| `protocol.c` | 2,671 | 99 | `ec9495a7b214` | — |
| `protocol.h` | 1,690 | 55 | `b2af84643d12` | — |
| `protocol-caps.c` | 3,838 | 163 | `3dc3b0ff8a5b` | — |
| `connect.c` | 40,363 | 1,568 | `02363f9f84e6` | — |
| `connect.h` | 1,642 | 45 | `18317ecf4c72` | — |
| `serve.c` | 9,273 | 378 | `834f019139da` | — |
| `ls-refs.c` | 5,710 | 224 | `4e69723183ea` | — |
| `fetch-pack.c` | 67,521 | 2,355 | `d9084a4c809f` | — |
| `send-pack.c` | 21,165 | 782 | `6ce1ac02945c` | — |
| `transport.c` | 49,559 | 1,788 | `f4676d15009c` | — |
| `transport-helper.c` | 45,186 | 1,707 | `24653368ce4a` | — |
| `remote-curl.c` | 45,520 | 1,684 | `d747738e3474` | — |

### upload-pack/receive-pack 与 pack 编解码

| 文件路径 | 字节 | 行数 | SHA-256 前 12 位 | 禁用命中 |
| --- | ---: | ---: | --- | --- |
| `upload-pack.c` | 50,888 | 1,886 | `eadfbeacb111` | — |
| `builtin/receive-pack.c` | 70,788 | 2,692 | `c296cdfc55da` | — |
| `packfile.c` | 59,260 | 2,232 | `fa275a4bda0b` | — |
| `packfile.h` | 11,562 | 361 | `91a15f2c1d39` | — |
| `pack-write.c` | 17,948 | 645 | `ec940c15bb1d` | — |
| `pack-check.c` | 5,873 | 211 | `34460e64d8c6` | — |
| `pack-objects.c` | 5,505 | 243 | `9c0ad7eb05f8` | — |
| `builtin/index-pack.c` | 60,133 | 2,157 | `cafd382d8b98` | K1 L2126 |
| `builtin/unpack-objects.c` | 17,357 | 698 | `fecbc7d115a0` | — |
| `builtin/pack-objects.c` | 155,161 | 5,584 | `e4891a19c975` | — |
| `builtin/verify-pack.c` | 2,414 | 96 | `bbae52701f53` | — |
| `pack-revindex.c` | 16,294 | 609 | `da53dc05c124` | — |
| `patch-delta.c` | 2,380 | 94 | `506ed2d0340c` | — |
| `tmp-objdir.c` | 8,943 | 371 | `fdb9576e7c5b` | — |
| `builtin/fsck.c` | 26,345 | 987 | `03636f4b98e6` | K1 L515,522,639,770,949 |
| `midx.c` | 28,428 | 1,060 | `177c45258226` | K1 L1008 |

### 对象库、引用、reftable 与 fsck

| 文件路径 | 字节 | 行数 | SHA-256 前 12 位 | 禁用命中 |
| --- | ---: | ---: | --- | --- |
| `object-file.c` | 41,382 | 1,564 | `0b7bd7d2ed77` | — |
| `object-name.c` | 49,022 | 1,901 | `96d23cbc4130` | K6 L1362 |
| `loose.c` | 7,886 | 324 | `5ad301eba8da` | — |
| `promisor-remote.c` | 37,932 | 1,452 | `83688c62a933` | — |
| `promisor-remote.h` | 3,203 | 88 | `a3fc663da215` | — |
| `odb/source-loose.c` | 30,914 | 1,164 | `a19512419cae` | K1 L1000 |
| `odb/source-packed.c` | 26,075 | 1,013 | `fcfd38388753` | — |
| `odb/source-files.c` | 37,939 | 1,353 | `03f0fc8a2fcd` | — |
| `fsck.c` | 40,502 | 1,488 | `8408bb58ba44` | — |
| `refs.c` | 96,734 | 3,629 | `76ff8cda3221` | K1 L2374 |
| `refs.h` | 52,681 | 1,450 | `8fdc409ef6b2` | — |
| `refs/files-backend.c` | 117,237 | 4,138 | `af6767bd9043` | K1 L3186 |
| `refs/packed-backend.c` | 60,053 | 2,191 | `aa59ef5c6988` | — |
| `refs/reftable-backend.c` | 82,247 | 2,893 | `f52376d87cf7` | K1 L1359,1564,2211,2262 |
| `refs/ref-cache.c` | 14,781 | 587 | `fb30cd6fdcde` | — |
| `reftable/block.c` | 17,884 | 689 | `71ee6d3f2ca6` | — |
| `reftable/record.c` | 33,451 | 1,322 | `9b79393ba58a` | — |
| `reftable/table.c` | 18,431 | 790 | `3010bcd1bed6` | — |
| `reftable/writer.c` | 21,984 | 896 | `a5457d7aba18` | — |
| `reftable/stack.c` | 46,734 | 1,863 | `f6944a62a766` | — |

### 配置、路径、钩子、子模块、凭据、HTTP 与仓库边界

| 文件路径 | 字节 | 行数 | SHA-256 前 12 位 | 禁用命中 |
| --- | ---: | ---: | --- | --- |
| `config.c` | 94,236 | 3,721 | `b157ab6323ed` | — |
| `dir.c` | 117,293 | 4,269 | `4c3fdb67955b` | K1 L4157、K2 L657 |
| `pathspec.c` | 23,341 | 895 | `5f839150bbbf` | K2 L537 |
| `attr.c` | 35,118 | 1,367 | `c5d49ce3f01c` | — |
| `wildmatch.c` | 8,256 | 290 | `58541e5550a0` | — |
| `setup.c` | 91,807 | 3,150 | `dc8e219b379c` | — |
| `hook.c` | 24,712 | 865 | `0b3a4928a051` | — |
| `run-command.c` | 49,361 | 2,139 | `5cdcbaccf88f` | — |
| `submodule.c` | 76,110 | 2,775 | `1622643a793a` | K1 L685,2111 |
| `submodule-config.c` | 28,048 | 1,047 | `bb6ed99f5986` | — |
| `credential.c` | 19,217 | 710 | `7d9ddaf3978a` | — |
| `remote.c` | 85,064 | 3,220 | `a51f14d08065` | — |
| `http.c` | 86,753 | 3,181 | `5ca0509a2148` | — |
| `http-backend.c` | 20,218 | 822 | `f208e7f03f6c` | — |
| `urlmatch.c` | 22,521 | 756 | `a2e11d4e8ee2` | — |
| `worktree.c` | 30,901 | 1,133 | `2ea84d9710c0` | — |
| `bundle.c` | 16,904 | 651 | `795db5d77e37` | K1 L266 |
| `shallow.c` | 25,425 | 897 | `c2a706385421` | K1 L123 |
| `replace-object.c` | 2,774 | 109 | `b1bc68713c1d` | — |

## 禁用语汇逐文件逐行登记

归档文件中命中禁用字面量的 15 个文件、共 30 行如下。命中行号为 1-based 行号，同一文件同一类别可能命中多行；这些行不被选入拆解注释的任何节选区间，也不在自写文档中复现其字面量。

| 归档文件 | 类别码 | 命中行号 | 行数 |
| --- | --- | --- | ---: |
| `Documentation/gitattributes.adoc` | K6 | L734、L830 | 2 |
| `Documentation/gitprotocol-http.adoc` | K1 | L366、L443、L463、L477、L480、L528 | 6 |
| `builtin/fsck.c` | K1 | L515、L522、L639、L770、L949 | 5 |
| `builtin/index-pack.c` | K1 | L2126 | 1 |
| `bundle.c` | K1 | L266 | 1 |
| `dir.c` | K1 | L4157 | 1 |
| `dir.c` | K2 | L657 | 1 |
| `midx.c` | K1 | L1008 | 1 |
| `object-name.c` | K6 | L1362 | 1 |
| `odb/source-loose.c` | K1 | L1000 | 1 |
| `pathspec.c` | K2 | L537 | 1 |
| `refs.c` | K1 | L2374 | 1 |
| `refs/files-backend.c` | K1 | L3186 | 1 |
| `refs/reftable-backend.c` | K1 | L1359、L1564、L2211、L2262 | 4 |
| `shallow.c` | K1 | L123 | 1 |
| `submodule.c` | K1 | L685、L2111 | 2 |
| 合计 | — | — | 30 |

分类合计：K1 25 行（12 个文件）、K2 2 行（2 个文件）、K6 3 行（2 个文件）；K3、K4、K5、K7 为 0 行。

## 无末尾换行清单

归档的 90 个文件中无末尾换行的文件为 0 个。为说明全树扫描口径，全树中无末尾换行的 20 个文件如下（均未归档）：

- `Documentation/howto/coordinate-embargoed-releases.adoc`
- `RelNotes`
- `git-gui/lib/git-gui.ico`
- `gitweb/static/git-favicon.png`
- `gitweb/static/git-logo.png`
- `subprojects/git-gui`
- `subprojects/gitk`
- `t/lib-gpg/gpgsm_cert.p12`
- `t/t5000/huge-and-future.tar`
- `t/t5000/huge-object`
- `t/t5000/pax.tar`
- `t/t5003/infozip-symlinks.zip`
- `t/t5004/big-pack.zip`
- `t/t5004/empty-with-pax-header.tar`
- `t/t5004/empty.zip`
- `t/t5319/no-objects.midx`
- `t/t9350/broken-iso-8859-7-commit-message.txt`
- `t/t9350/simple-iso-8859-7-commit-message.txt`
- `t/test-binary-1.png`
- `t/test-binary-2.png`

## 校验文件说明

`SHA256SUMS.txt` 位于本目录根下，供逐文件校验归档字节是否被改动：

- 行数：90 行；字节：8,548 字节；自身 SHA-256：`45eebf49329d2c8788647770477ceddfacb9ddb034dd4032e951363fc4f0a074`。
- 编码与换行：UTF-8 无 BOM、LF 行尾、末尾换行。
- 格式：每行 `<64 位小写 SHA-256>  git-v2.98.0/<相对路径>`，两空格分隔；按路径 Unicode 码点排序；不包含本 README，也不包含清单自身。
- 首行：`5b2198d1645f767585e8a88ac0499b04472164c0d2da22e75ecf97ef443ab32e  git-v2.98.0/COPYING`
- 末行：`2ea84d9710c030c9e3c2e2ad56cf064c62e95758099f201e08ae0f519d5f5ed5  git-v2.98.0/worktree.c`

归档总体：90 个文件、2,969,777 字节、105,109 行；单文件最大为 `builtin/pack-objects.c`（155,161 字节、5,584 行）。
行数统计口径：归档统计使用 Unicode 行分隔（splitlines）计数；`LGPL-2.1` 含 9 个换页符（0x0c），其 520 行中有 511 个 LF 换行，该文件未进入任何节选；节选行号涉及的文件均无换页符，按 LF 1-based 行号核对。

## 标记词与禁用语汇说明

专题与本目录文档不直接写出七类禁用字面量，只以类别码 K1–K7 登记：

- K1：常见任务标记类（英文）。
- K2：修复标记类（英文）。
- K3：待定标记类（英文）。
- K4：中文表示尚未完善含义的短语类。
- K5：HTML 注释起始符号类。
- K6：补丁上下文双符号类。
- K7：摘录标记前缀类。

上述七类字面量在任何自写 Markdown 文档（含代码块）中均为 0 命中；归档原文中的命中行在上一节逐行登记，供读者避开，也便于复验脚本校验节选区间无命中。

## 取得方式与静态边界

归档来自隔离环境中的只读上游克隆 `sub_git`，通过只读 `git -C sub_git ls-tree`、`cat-file`、`show-ref`、`rev-parse` 获取树条目、固定标签与 blob 原始字节，再按相对路径写入本目录；未修改 `sub_git`，未在 `repo` 中执行 Git 写操作。归档文件与清单均保持 LF 行尾与原始字节。全部内容为静态阅读，未安装、未编译、未启动或执行 Git、git-upload-pack、git-receive-pack、测试或外部脚本，未进行网络探测，未验证 PGP 签名，所有结论未执行、未实测。

## 复验方法

一是归档完整性：用标准 SHA-256 工具根据 `SHA256SUMS.txt` 逐行校验本目录 `git-v2.98.0/` 下的 90 个文件，并核对清单自身的 SHA-256、行数、字节数与首末行。二是原文对照：对任一归档文件可按 1-based 行号与固定提交的只读对象比对字节，对五篇注释中的每处节选可重新按标记行给出的路径与闭区间抽取并逐行比对。三是统计核对：核对归档总文件数、总字节数、总行数、分组体量、禁用字面量命中表与无末尾换行清单是否与本文一致；任何数字、路径、行号或哈希值偏离都说明归档、清单或文档不一致。

<!-- kb-navigation:start -->

- [git-v2.98.0/](git-v2.98.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
