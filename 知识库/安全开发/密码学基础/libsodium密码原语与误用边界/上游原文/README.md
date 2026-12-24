# 上游原文说明：libsodium 1.0.23-RELEASE

本目录保存从 `jedisct1/libsodium` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 libsodium、Autotools、Zig、编译器、测试程序或任何依赖，未运行任何编译、测试、构建或探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/jedisct1/libsodium>
- 标签：`1.0.23-RELEASE`（annotated tag，`git cat-file -t 1.0.23-RELEASE` 返回 `tag`）
- 标签对象：`4d3871db9490f069a136fd280ce9a5dc74f22dcd`
- 标签者：`Frank Denis <github@pureftpd.org>`
- 标签时间：时间戳 `1797872756 +0100`（`2026-12-21T17:05:56+00:00`）
- 标签消息：`1.0.23-RELEASE`（附 `-----BEGIN PGP SIGNATURE-----` 文本，签名未在本地验证）
- 解引用提交：`b31e16007ab367999aa20228e6e47bb069dd0693`
- 树对象：`5977f70f2e3c3902f3b7d4c881ec0253c843be1a`
- 提交作者与提交者：`Frank Denis <github@pureftpd.org>`
- 作者与提交时间：时间戳 `1797870479 +0100`（`2026-12-21 17:27:59 +0100`，UTC 为 `2026-12-21T16:27:59+00:00`）
- 提交主题：`emscripten: keep the ready promise after falling back to asm.js`
- 取得与归档日期：2026-12-23
- 浅克隆状态：本地 `sub_libsodium` 是浅克隆，`git rev-parse --is-shallow-repository` 返回 `true`，`git rev-list --count HEAD` 为 1，`git show` 无父提交行；父提交关系不可见，不能把本提交称为根提交。本专题未检出历史、未拉取其它分支、未在 `sub_libsodium` 中执行任何写操作。
- 版本声明：`configure.ac` L1-2 要求 Autoconf 2.69 并声明 `AC_INIT([libsodium],[1.0.23],...)`，L15-18 定义 `SODIUM_LIBRARY_VERSION_MAJOR=26`、`SODIUM_LIBRARY_VERSION_MINOR=5`、`DLL_VERSION=26`、`SODIUM_LIBRARY_VERSION=31:0:5`；`ChangeLog` L1-14 首条为 `* Version 1.0.23`，列出相对 1.0.22-stable 的后量子签名、SHA-256 指令加速、WebAssembly/WASI 移除、Zig 0.17+ 与 JavaScript BigInt 参数变化；`README.markdown` L8-10 说明 libsodium 是 NaCl 的可移植分支并保持 API 兼容，L33-40 说明点发布与稳定发布两级机制，L78-80 声明 ISC 许可。
- 许可：根目录 `LICENSE`（18 行、823 字节）为 ISC 许可正文，版权行 `Copyright (c) 2013-2026` 与 `Frank Denis <j at pureftpd dot org>`，内容允许为任何目的使用、复制、修改与再分发，但要求保留版权声明与许可声明，并按“按现状提供、不附带任何担保”的条款排除责任；`README.markdown` L78-80 声明项目按 ISC 许可分发。归档文件中未包含单独的第三方许可文件；本专题未对许可文本作法律解释，归档文件、逐段节选与自写文档的再分发需自行核查许可与署名义务。

固定提交下仓库树共有 749 个树条目，全部是 blob 文件，没有 gitlink 子模块。全树统计中，36 个文件包含 CR 字节，12 个为空文件，0 个不小于 5 MB，49 个文件原始字节没有末尾换行，1 个文件不是合法 UTF-8，即根目录 `logo.png`（13,739 字节）。按“无 CR、非空、小于 5 MB”筛选后的合规候选为 701 个。本目录归档其中 90 个文件，共 548,943 字节、17,611 行；其余 659 个路径仅登记未复制，范围见下一节。

## 选取与排除

选取原则是保留“构建与许可元数据 → 公共入口与核心工具、随机源与运行时 → 主要原语的公开头、代表性实现与内部头 → 关键测试脚本与样例行”链条上可直接引用的文件。`root` 组归档 8 个：`LICENSE`、`README.markdown`、`configure.ac`、`ChangeLog`、`Makefile.am`、`build.zig`、`src/libsodium/Makefile.am` 与 `test/check-version-consistency.sh`。`core` 组归档 17 个：`sodium.h`、`core.h`/`core.c`、`utils.h`/`utils.c`、`runtime.h`/`runtime.c`、`version.h.in`/`version.c`、`randombytes.h`/`randombytes.c`、`sysrandom` 与 `internal` 两个随机后端、`common.h`、`implementations.h` 与 `crypto_verify/verify.c`。`primitives` 组归档 60 个：28 个头文件（26 个公开头与 `shorthash_siphash_ref.h`、`argon2-core.h` 两个内部头）与 32 个 `.c` 实现文件，覆盖 ChaCha20-Poly1305、XChaCha20-Poly1305、AES-256-GCM、secretbox、box、Ed25519、Curve25519、BLAKE2b、SipHash、BLAKE2b KDF、Argon2i、Argon2id、scrypt、XSalsa20/ChaCha20 流密码与 HMAC-SHA-512/256 等。`tests` 组归档 5 个：`test/constcheck.sh`、`test/default/run.sh`、`test/default/Makefile.am`、`test/default/misuse.c` 与 `test/default/verify1.c`。

未归档的 659 个路径按顶层目录分布为：`src` 264 个（其中 `src/libsodium` 262 个、`src` 2 个）、`test` 212 个（`test/default` 209 个、`test` 2 个、`test/quirks` 1 个）、`builds` 101 个（`builds/msvc` 86 个、`builds/wasm32-freestanding` 12 个、其余 `builds` 3 个）、`m4` 16 个、`dist-build` 15 个、根目录 14 个、`build-aux` 8 个、`packaging` 7 个（`packaging/nuget` 4 个、`packaging/dotnet-core` 3 个）、`regen-msvc` 7 个、`.github` 6 个（`.github/workflows`）、`ci` 6 个（`ci/appveyor`）与 `contrib` 3 个，合计 659 个。未归档内容包含 AEGIS128L/256、KEM（ML-KEM-768、XWing）、后量子签名（ML-DSA-44、SLH-DSA-SHA2-128s）、SHA-256/SHA-512/SHA3/XOF、HKDF、IPcrypt、`crypto_kx`、`crypto_box_seal`、Poly1305 与 HSalsa20/HChaCha20 底层、Argon2 的 SIMD 填充/编码器/`blake2b-long`、scrypt 的 `escrypt`/`crypto_scrypt`、Ed25519 ref10 的 `ge25519`/`sc25519`/`fe25519` 与 SHA-512、X25519 底层域运算与 sandy2x、ChaCha20 SIMD 后端、BLAKE2b SIMD 压缩后端、HMAC-SHA-512 实现、AES-GCM 的 ARMCRYPTO 实现、`cmptest.h` 与绝大多数测试源文件，以及平台构建、打包、CI 与维护脚本。归档范围不影响本专题对已归档 90 个文件的逐行核对，但未归档实现与测试不能逐行验证，相关限制已在主文与检测映射中注明。

本目录 90 个归档文件全部由 `git -C sub_libsodium cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，没有复制工作区文件，也没有经过编辑器换行转换；全部为合法 UTF-8、LF 换行、无 CR、非空、小于 5 MB，且全部以 LF 结尾。单文件最大为 `ChangeLog`（41,782 字节、818 行，SHA-256 为 `421a6649175a18f9c321e7518e8558acca6695c7642cff46042b670da0adadaf`）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与构建元数据（`root`） | 8 | 120793 | 3029 |
| 公共头、核心工具与随机源（`core`） | 17 | 111157 | 4307 |
| 原语头、实现与测试辅助（`primitives`） | 60 | 293263 | 9313 |
| 测试脚本与样例行（`tests`） | 5 | 23730 | 962 |
| 合计 | 90 | 548943 | 17611 |

四个分组合计 90 个文件、548,943 字节、17,611 行。分组口径与 `sod_selection.py`、`sod_archive_stats.json` 一致：`root` 根目录、许可与构建元数据 8 个 / 120,793 字节 / 3,029 行；`core` 公共头、核心工具与随机源 17 个 / 111,157 字节 / 4,307 行；`primitives` 原语头、实现与测试辅助 60 个 / 293,263 字节 / 9,313 行；`tests` 测试脚本与样例行 5 个 / 23,730 字节 / 962 行。行数按 `splitlines()` 口径统计，全部文件以 LF 结尾。归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、12,440 字节，UTF-8 无 BOM、LF 换行，自身 SHA-256 为 `00807b415b851933351a99a377fbe5fc865235dc56a41386f8a301911a4bd3da`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `libsodium-1.0.23-RELEASE/ChangeLog`；首行为 `421a6649175a18f9c321e7518e8558acca6695c7642cff46042b670da0adadaf  libsodium-1.0.23-RELEASE/ChangeLog`，末行为 `486ddd960ce80be2ed8db0a185dd3c2b6fd0ab6c9e2fe22feb17663d3b005caf  libsodium-1.0.23-RELEASE/test/default/verify1.c`，按路径码点排序。清单不包含 `上游原文/README.md` 与自身。

复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或使用 Python `hashlib.sha256` 读取 `SHA256SUMS.txt` 逐行计算比对，应 90 项全部通过；单独核验清单自身时，对 `SHA256SUMS.txt` 计算 SHA-256 并对照 `00807b415b851933351a99a377fbe5fc865235dc56a41386f8a301911a4bd3da` 与 12,440 字节；单个文件字节数应为上表与下方清单所列值。清单只证明归档文件字节完整性，不证明上游语义、运行结果或 PGP 签名有效性；本专题未编译、未执行任何归档文件。

## 标记词与禁用语汇说明

本专题自写文档禁止出现七类字面量：三类常见英文草稿标记、一个中文占位词、HTML 注释起始符、双 `@` 符号与节选标记起始符，具体常量表由本地自检脚本维护，本文不转写这些字面量。对归档的 90 个文件逐文件检索的结果是：含上述禁用语汇的 0 个文件、0 处、0 行，行号清单为空（0 行）。归档文件按原始字节保存，未因检索结果做任何修改；五篇注释共 129 处节选的闭区间均逐行取自归档原文，自写文档中不出现上述字面量。若后续继续从归档摘录，仍以本清单与校验脚本的检索结果为准。

## 非 UTF-8 文件说明

归档的 90 个文件全部通过 UTF-8 严格解码校验，非 UTF-8 文件清单为无（0 个）；全部文件不含 CR、非空、小于 5 MB、以 LF 结尾，无末尾换行清单为无（0 个），无末尾换行文件数量为 0。上游全树中的非 UTF-8 文件只有根目录 `logo.png`（13,739 字节），未纳入归档；全树中 36 个含 CR、12 个空、49 个无末尾换行的文件同样未纳入本专题归档，因此本目录的 0 计数只针对已选取的 90 个文件。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `libsodium-1.0.23-RELEASE/`）、字节数与行数；行数按 `splitlines()` 口径统计，全部文件以 LF 结尾。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

### 根目录、许可与构建元数据（`root`，8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 823 | 18 |
| `README.markdown` | 3762 | 80 |
| `configure.ac` | 35629 | 1088 |
| `ChangeLog` | 41782 | 818 |
| `Makefile.am` | 320 | 24 |
| `build.zig` | 14756 | 344 |
| `src/libsodium/Makefile.am` | 14807 | 372 |
| `test/check-version-consistency.sh` | 8914 | 285 |

### 公共头、核心工具与随机源（`core`，17 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/libsodium/include/sodium.h` | 3173 | 85 |
| `src/libsodium/include/sodium/core.h` | 391 | 28 |
| `src/libsodium/include/sodium/utils.h` | 6652 | 184 |
| `src/libsodium/include/sodium/runtime.h` | 1063 | 61 |
| `src/libsodium/include/sodium/version.h.in` | 597 | 33 |
| `src/libsodium/include/sodium/randombytes.h` | 1853 | 72 |
| `src/libsodium/include/sodium/private/common.h` | 7092 | 301 |
| `src/libsodium/include/sodium/private/implementations.h` | 658 | 15 |
| `src/libsodium/sodium/core.c` | 4422 | 220 |
| `src/libsodium/sodium/utils.c` | 21741 | 824 |
| `src/libsodium/sodium/codecs.c` | 16667 | 625 |
| `src/libsodium/sodium/runtime.c` | 12892 | 461 |
| `src/libsodium/sodium/version.c` | 381 | 30 |
| `src/libsodium/randombytes/randombytes.c` | 4470 | 198 |
| `src/libsodium/randombytes/sysrandom/randombytes_sysrandom.c` | 10606 | 413 |
| `src/libsodium/randombytes/internal/randombytes_internal_random.c` | 16092 | 654 |
| `src/libsodium/crypto_verify/verify.c` | 2407 | 103 |

### 原语头、实现与测试辅助（`primitives`，60 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/libsodium/include/sodium/crypto_aead_chacha20poly1305.h` | 8782 | 180 |
| `src/libsodium/include/sodium/crypto_aead_xchacha20poly1305.h` | 4848 | 100 |
| `src/libsodium/include/sodium/crypto_aead_aes256gcm.h` | 7980 | 179 |
| `src/libsodium/include/sodium/crypto_box.h` | 6838 | 177 |
| `src/libsodium/include/sodium/crypto_box_curve25519xsalsa20poly1305.h` | 4697 | 112 |
| `src/libsodium/include/sodium/crypto_secretbox.h` | 3316 | 93 |
| `src/libsodium/include/sodium/crypto_secretbox_xsalsa20poly1305.h` | 2419 | 69 |
| `src/libsodium/include/sodium/crypto_sign.h` | 3353 | 107 |
| `src/libsodium/include/sodium/crypto_sign_ed25519.h` | 4341 | 124 |
| `src/libsodium/include/sodium/crypto_scalarmult.h` | 1184 | 46 |
| `src/libsodium/include/sodium/crypto_scalarmult_curve25519.h` | 1098 | 42 |
| `src/libsodium/include/sodium/crypto_generichash.h` | 2495 | 84 |
| `src/libsodium/include/sodium/crypto_generichash_blake2b.h` | 3993 | 122 |
| `src/libsodium/include/sodium/crypto_shorthash.h` | 960 | 41 |
| `src/libsodium/include/sodium/crypto_shorthash_siphash24.h` | 1236 | 50 |
| `src/libsodium/include/sodium/crypto_pwhash.h` | 4929 | 147 |
| `src/libsodium/include/sodium/crypto_pwhash_argon2i.h` | 3859 | 122 |
| `src/libsodium/include/sodium/crypto_pwhash_argon2id.h` | 3919 | 122 |
| `src/libsodium/include/sodium/crypto_pwhash_scryptsalsa208sha256.h` | 4602 | 120 |
| `src/libsodium/include/sodium/crypto_kdf.h` | 1308 | 53 |
| `src/libsodium/include/sodium/crypto_kdf_blake2b.h` | 1059 | 44 |
| `src/libsodium/include/sodium/crypto_stream.h` | 1615 | 59 |
| `src/libsodium/include/sodium/crypto_stream_xsalsa20.h` | 1874 | 61 |
| `src/libsodium/include/sodium/crypto_stream_chacha20.h` | 3708 | 106 |
| `src/libsodium/include/sodium/crypto_auth.h` | 1143 | 46 |
| `src/libsodium/include/sodium/crypto_auth_hmacsha512256.h` | 2133 | 65 |
| `src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` | 14334 | 402 |
| `src/libsodium/crypto_aead/xchacha20poly1305/aead_xchacha20poly1305.c` | 9446 | 263 |
| `src/libsodium/crypto_aead/aes256gcm/aead_aes256gcm.c` | 5029 | 157 |
| `src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` | 34919 | 1024 |
| `src/libsodium/crypto_box/crypto_box.c` | 2383 | 114 |
| `src/libsodium/crypto_box/crypto_box_easy.c` | 3718 | 115 |
| `src/libsodium/crypto_box/curve25519xsalsa20poly1305/box_curve25519xsalsa20poly1305.c` | 4617 | 159 |
| `src/libsodium/crypto_secretbox/crypto_secretbox_easy.c` | 5137 | 149 |
| `src/libsodium/crypto_secretbox/xsalsa20poly1305/secretbox_xsalsa20poly1305.c` | 2453 | 97 |
| `src/libsodium/crypto_sign/ed25519/sign_ed25519.c` | 2245 | 97 |
| `src/libsodium/crypto_sign/ed25519/ref10/keypair.c` | 2002 | 84 |
| `src/libsodium/crypto_sign/ed25519/ref10/sign.c` | 3599 | 128 |
| `src/libsodium/crypto_sign/ed25519/ref10/open.c` | 2685 | 98 |
| `src/libsodium/crypto_scalarmult/crypto_scalarmult.c` | 579 | 33 |
| `src/libsodium/crypto_scalarmult/curve25519/scalarmult_curve25519.c` | 1470 | 60 |
| `src/libsodium/crypto_scalarmult/curve25519/ref10/x25519_ref10.c` | 5953 | 185 |
| `src/libsodium/crypto_generichash/crypto_generichash.c` | 2037 | 91 |
| `src/libsodium/crypto_generichash/blake2b/generichash_blake2.c` | 1216 | 55 |
| `src/libsodium/crypto_generichash/blake2b/ref/generichash_blake2b.c` | 4030 | 119 |
| `src/libsodium/crypto_generichash/blake2b/ref/blake2b-ref.c` | 12277 | 438 |
| `src/libsodium/crypto_shorthash/siphash24/ref/shorthash_siphash24_ref.c` | 1710 | 71 |
| `src/libsodium/crypto_shorthash/siphash24/ref/shorthash_siphash_ref.h` | 606 | 24 |
| `src/libsodium/crypto_pwhash/crypto_pwhash.c` | 4777 | 212 |
| `src/libsodium/crypto_pwhash/argon2/pwhash_argon2i.c` | 8083 | 294 |
| `src/libsodium/crypto_pwhash/argon2/pwhash_argon2id.c` | 6594 | 238 |
| `src/libsodium/crypto_pwhash/argon2/argon2.c` | 8659 | 291 |
| `src/libsodium/crypto_pwhash/argon2/argon2-core.c` | 15606 | 542 |
| `src/libsodium/crypto_pwhash/argon2/argon2-core.h` | 9642 | 275 |
| `src/libsodium/crypto_pwhash/scryptsalsa208sha256/pwhash_scryptsalsa208sha256.c` | 8998 | 305 |
| `src/libsodium/crypto_kdf/blake2b/kdf_blake2b.c` | 1635 | 52 |
| `src/libsodium/crypto_stream/xsalsa20/stream_xsalsa20.c` | 1692 | 66 |
| `src/libsodium/crypto_stream/chacha20/stream_chacha20.c` | 6415 | 198 |
| `src/libsodium/crypto_stream/chacha20/ref/chacha20_ref.c` | 8466 | 312 |
| `src/libsodium/crypto_auth/hmacsha512256/auth_hmacsha512256.c` | 2562 | 94 |

### 测试脚本与样例行（`tests`，5 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `test/constcheck.sh` | 742 | 22 |
| `test/default/run.sh` | 175 | 9 |
| `test/default/Makefile.am` | 15923 | 658 |
| `test/default/misuse.c` | 4794 | 197 |
| `test/default/verify1.c` | 2096 | 76 |

以上 90 个文件的字节数合计 548,943，行数合计 17,611；单文件最大为 `ChangeLog`（`root` 组，41,782 字节、818 行），全部文件均小于 5 MB。

引用入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[SHA256SUMS.txt](SHA256SUMS.txt) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/libsodium密码原语与误用边界.md)。本目录全部说明均为静态阅读，未安装、未编译、未执行、未实测。

<!-- kb-navigation:start -->

- [libsodium-1.0.23-RELEASE/](libsodium-1.0.23-RELEASE/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
