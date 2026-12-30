# cryptsetup v2.8.9 上游原文归档说明

本目录收录 cryptsetup 固定标签 `v2.8.9`（解引用提交 `25d1fb4892b0390dba18a044342a8f4b18f03068`）的 90 个上游原始文件，原始字节逐字节取自固定提交对象库，未转码、未补换行、未改任何字符。本说明仅做静态阅读与文本核对，未安装、未编译、未启动或执行任何被分析组件、依赖、测试或脚本，未执行任何验证流程，未实测任何磁盘格式或运行时行为。

## 一、固定版本与提交元数据

- 上游仓库：`https://github.com/mbroz/cryptsetup`
- 固定标签：`v2.8.9`，类型为 annotated tag
- 标签对象：`d6e9e8d17211b110955af41906f59326fbabf0ac`
- tagger：Milan Broz `<gmazyland@gmail.com>`，标签时间戳 1795454253，时区 `+0100`，对应 `2026-11-23T18:17:33+01:00`（UTC `2026-11-23T17:17:33Z`）
- 标签消息：`Version 2.8.9.`；消息之后附有一段 PGP 签名块，本轮仅登记该签名块存在，未验证签名
- 解引用提交：`25d1fb4892b0390dba18a044342a8f4b18f03068`
- 提交树：`aa3745cce21cedc56f61d0dabf167ab3678cad47`
- 父提交：`99ef75505fd456c772e5a38a5984f0451d15997d`
- 作者：Milan Broz `<gmazyland@gmail.com>`，作者时间 1795443876，时区 `+0100`，对应 `2026-11-23T15:24:36+01:00`（UTC `2026-11-23T14:24:36Z`）
- 提交者：Milan Broz `<gmazyland@gmail.com>`，提交时间 1795447862，时区 `+0100`，对应 `2026-11-23T16:31:02+01:00`（UTC `2026-11-23T15:31:02Z`）
- 提交主题：`Version 2.8.9.`；提交消息正文无额外独立行（与主题相同）
- 提交签名状态：提交对象不含 `gpgsig` 头，未签名
- 取得与归档日期：2026-12-30

版本声明在归档文件中的位置如下：`configure.ac` 第 2 行 `AC_INIT([cryptsetup],[2.8.9])`，`configure.ac` 第 6 行 `LIBCRYPTSETUP_VERSION_INFO=24:0:12`，`meson.build` 第 5 行 `version: '2.8.9'`，`README.md` 第 42 行 `**The latest stable cryptsetup release version is 2.8.9**`，`docs/v2.8.9-ReleaseNotes` 第 1 行 `Cryptsetup 2.8.9 Release Notes`，`lib/libcryptsetup.sym` 第 199 行 `CRYPTSETUP_2.8.9 {`。归档目录为 `cryptsetup-v2.8.9/`，共 90 个文件、1,776,308 字节、58,520 行。

## 二、许可与项目声明

归档根目录保留两个许可相关文件，均保持原始字节与末尾换行：

- `COPYING`：18,802 字节、354 行，为 GPL-2.0-or-later 全文，开头为 GNU General Public License 标题段，末尾换行保留。
- `README.licensing`：752 字节、20 行，说明项目并非对所有代码与文档使用同一许可；文中列出 GPL-2.0-or-later、LGPL-2.1-or-later WITH cryptsetup-OpenSSL-exception、LGPL-2.1-or-later、Apache-2.0、CC-BY-SA-4.0 与 Public Domain，并说明 `./COPYING` 为未显式声明许可代码的默认许可；末尾换行保留。

此外，归档还包含 `docs/licenses/` 下的四个许可文本：`docs/licenses/COPYING.LGPL-2.1-or-later-WITH-cryptsetup-OpenSSL-exception`（27,247 字节、526 行）、`docs/licenses/COPYING.GPL-2.0-or-later-WITH-cryptsetup-OpenSSL-exception`（18,802 字节、354 行）、`docs/licenses/COPYING.Apache-2.0`（11,358 字节、202 行）、`docs/licenses/COPYING.CC-BY-SA-4.0`（20,138 字节、428 行），以及 `SECURITY.md`、`AUTHORS`、`README.md` 等项目声明文件。各文件头部的 SPDX 标识与版权注释保持原样。本页只登记许可文件与字节统计，不做法律解释。

## 三、全树统计与选取范围

固定提交的全树统计如下：条目数 564，其中 blob 数 564，gitlink 0 个，符号链接 0 个；全树原始字节 18,892,843 字节，可解码文本行 240,890 行（`text_lines` 仅统计 strict UTF-8 可解码 blob 的 `splitlines()` 结果，非 UTF-8 blob 不计行数）；空文件 0 个，含 CR 的 blob 27 个，非 UTF-8 blob 28 个，无末尾换行 blob 0 个，字节数达到或超过 5,000,000 的 blob 1 个（全树最大 blob 为 `tests/conversion_imgs.tar.xz`，8,135,164 字节），合规候选 536 个，全树含禁用字面量的文件 72 个、行数 460 行，路径含禁用字面量的条目 0 个。

本轮从合规候选中选取 90 个文件归档，未选条目共 474 个，其中合规但未选 446 个，不合规 28 个（2 个 PDF 文档与 26 个测试镜像压缩包，原因包括含 CR、非 UTF-8 与体积超限）。未选条目按顶层分布为：`(root)` 6 个、`.github` 5 个、`.gitlab` 22 个、`docs` 75 个、`lib` 67 个、`m4` 1 个、`man` 25 个、`misc` 7 个、`po` 29 个、`scripts` 3 个、`src` 21 个、`tests` 207 个、`tokens` 6 个。选取原则是保留许可与版本元数据、官方设计说明与手册契约、LUKS2 与 LUKS1 主路径、密码后端与 KDF 限额、令牌与密钥环、在线重加密、其他格式、设备锁与擦写随机数、命令行前端与示例；不选本地化翻译、CI 配置、测试镜像、生成脚本与打包脚本。

## 四、归档分组与体量

90 个归档文件分为九个主题组，体量如下：

| 组 | 主题 | 文件数 | 字节 | 行数 |
| --- | --- | --- | --- | --- |
| A | 许可、版本与构建元数据 | 10 | 112,472 | 2,712 |
| B | 官方设计文档、许可文本与示例 | 8 | 93,899 | 2,004 |
| C | 手册页与命令行契约 | 12 | 118,757 | 2,533 |
| D | LUKS2 元数据、摘要、密钥槽与令牌 | 14 | 426,401 | 15,170 |
| E | LUKS1 密钥槽、AF 拆分与密钥上下文 | 8 | 96,788 | 3,692 |
| F | 密码后端与 KDF 校验 | 10 | 75,380 | 2,860 |
| G | 其它加密卷格式、完整性校验与 Recovery | 9 | 173,441 | 5,889 |
| H | 核心入口、设备、IO、锁、随机与擦除 | 11 | 440,047 | 15,406 |
| I | 命令行前端、reencrypt 辅助与外部令牌/工具 | 8 | 239,123 | 8,254 |
| 合计 | 九个主题组 | 90 | 1,776,308 | 58,520 |

归档中体积最大的文件为 `lib/setup.c`，224,253 字节、8,154 行；整个归档合计 1,776,308 字节、58,520 行，全部 90 个文件均以原始字节保存，无末尾换行的归档文件为 0 个。

## 五、90 个归档文件清单

以下按九个主题组列出全部归档文件。路径相对 `cryptsetup-v2.8.9/`，字节与行数由归档文件原始字节与 UTF-8 解码后的 `splitlines()` 计算。

### 组 A：许可、版本与构建元数据（10 个文件，112,472 字节，2,712 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `AUTHORS` | 137 | 4 |
| `COPYING` | 18,802 | 354 |
| `Makefile.am` | 2,172 | 90 |
| `README.licensing` | 752 | 20 |
| `README.md` | 6,493 | 137 |
| `SECURITY.md` | 490 | 10 |
| `configure.ac` | 33,821 | 900 |
| `docs/v2.8.9-ReleaseNotes` | 14,642 | 331 |
| `meson.build` | 27,927 | 807 |
| `meson_options.txt` | 7,236 | 59 |

### 组 B：官方设计文档、许可文本与示例（8 个文件，93,899 字节，2,004 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `docs/Keyring.txt` | 3,899 | 79 |
| `docs/LUKS2-locking.txt` | 3,965 | 97 |
| `docs/examples/crypt_log_usage.c` | 2,177 | 81 |
| `docs/examples/crypt_luks_usage.c` | 6,313 | 237 |
| `docs/licenses/COPYING.Apache-2.0` | 11,358 | 202 |
| `docs/licenses/COPYING.CC-BY-SA-4.0` | 20,138 | 428 |
| `docs/licenses/COPYING.GPL-2.0-or-later-WITH-cryptsetup-OpenSSL-exception` | 18,802 | 354 |
| `docs/licenses/COPYING.LGPL-2.1-or-later-WITH-cryptsetup-OpenSSL-exception` | 27,247 | 526 |

### 组 C：手册页与命令行契约（12 个文件，118,757 字节，2,533 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `man/common_options.adoc` | 59,874 | 1,291 |
| `man/cryptsetup-luksAddKey.8.adoc` | 3,018 | 61 |
| `man/cryptsetup-luksChangeKey.8.adoc` | 2,097 | 38 |
| `man/cryptsetup-luksDump.8.adoc` | 1,811 | 39 |
| `man/cryptsetup-luksFormat.8.adoc` | 2,583 | 44 |
| `man/cryptsetup-luksHeaderBackup.8.adoc` | 1,079 | 30 |
| `man/cryptsetup-luksKillSlot.8.adoc` | 1,503 | 35 |
| `man/cryptsetup-luksResume.8.adoc` | 892 | 25 |
| `man/cryptsetup-open.8.adoc` | 8,001 | 144 |
| `man/cryptsetup-reencrypt.8.adoc` | 6,468 | 172 |
| `man/cryptsetup-token.8.adoc` | 2,020 | 45 |
| `man/cryptsetup.8.adoc` | 29,411 | 609 |

### 组 D：LUKS2 元数据、摘要、密钥槽与令牌（14 个文件，426,401 字节，15,170 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `lib/luks2/luks2.h` | 15,139 | 516 |
| `lib/luks2/luks2_digest.c` | 15,336 | 607 |
| `lib/luks2/luks2_digest_pbkdf2.c` | 5,882 | 207 |
| `lib/luks2/luks2_disk_metadata.c` | 24,166 | 838 |
| `lib/luks2/luks2_internal.h` | 13,637 | 418 |
| `lib/luks2/luks2_json_format.c` | 14,253 | 480 |
| `lib/luks2/luks2_json_metadata.c` | 92,810 | 3,341 |
| `lib/luks2/luks2_keyslot.c` | 26,158 | 994 |
| `lib/luks2/luks2_keyslot_luks2.c` | 23,921 | 817 |
| `lib/luks2/luks2_reencrypt.c` | 135,840 | 4,626 |
| `lib/luks2/luks2_reencrypt_digest.c` | 11,781 | 465 |
| `lib/luks2/luks2_segment.c` | 16,339 | 633 |
| `lib/luks2/luks2_token.c` | 27,894 | 1,100 |
| `lib/luks2/luks2_token_keyring.c` | 3,245 | 128 |

### 组 E：LUKS1 密钥槽、AF 拆分与密钥上下文（8 个文件，96,788 字节，3,692 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `lib/keyslot_context.c` | 31,503 | 1,256 |
| `lib/keyslot_context.h` | 4,642 | 180 |
| `lib/luks1/af.c` | 3,749 | 162 |
| `lib/luks1/af.h` | 1,538 | 52 |
| `lib/luks1/keyencryption.c` | 7,294 | 258 |
| `lib/luks1/keymanage.c` | 37,970 | 1,325 |
| `lib/luks1/luks.h` | 4,413 | 179 |
| `lib/volumekey.c` | 5,679 | 280 |

### 组 F：密码后端与 KDF 校验（10 个文件，75,380 字节，2,860 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `lib/crypto_backend/argon2_generic.c` | 2,408 | 98 |
| `lib/crypto_backend/cipher_check.c` | 3,566 | 149 |
| `lib/crypto_backend/crc32.c` | 9,503 | 181 |
| `lib/crypto_backend/crypto_backend.h` | 5,646 | 151 |
| `lib/crypto_backend/crypto_backend_internal.h` | 1,760 | 52 |
| `lib/crypto_backend/crypto_openssl.c` | 20,768 | 945 |
| `lib/crypto_backend/crypto_storage.c` | 8,246 | 350 |
| `lib/crypto_backend/pbkdf2_generic.c` | 6,158 | 218 |
| `lib/crypto_backend/pbkdf_check.c` | 11,154 | 435 |
| `lib/crypto_backend/utf8.c` | 6,171 | 281 |

### 组 G：其它加密卷格式、完整性校验与 Recovery（9 个文件，173,441 字节，5,889 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `lib/bitlk/bitlk.c` | 53,660 | 1,693 |
| `lib/bitlk/bitlk.h` | 3,698 | 139 |
| `lib/fvault2/fvault2.c` | 26,939 | 1,023 |
| `lib/integrity/integrity.c` | 15,594 | 523 |
| `lib/integrity/integrity.h` | 3,103 | 99 |
| `lib/tcrypt/tcrypt.c` | 35,907 | 1,194 |
| `lib/verity/verity.c` | 13,608 | 450 |
| `lib/verity/verity_fec.c` | 8,655 | 323 |
| `lib/verity/verity_hash.c` | 12,277 | 445 |

### 组 H：核心入口、设备、IO、锁、随机与擦除（11 个文件，440,047 字节，15,406 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `lib/internal.h` | 11,817 | 296 |
| `lib/libcryptsetup.h` | 117,290 | 3,283 |
| `lib/libcryptsetup.sym` | 4,714 | 202 |
| `lib/random.c` | 4,766 | 231 |
| `lib/setup.c` | 224,253 | 8,154 |
| `lib/utils_device.c` | 27,251 | 1,179 |
| `lib/utils_device_locking.c` | 12,324 | 493 |
| `lib/utils_io.c` | 6,531 | 288 |
| `lib/utils_keyring.c` | 11,714 | 549 |
| `lib/utils_pbkdf.c` | 9,576 | 343 |
| `lib/utils_wipe.c` | 9,811 | 388 |

### 组 I：命令行前端、reencrypt 辅助与外部令牌/工具（8 个文件，239,123 字节，8,254 行）

| 路径 | 字节 | 行 |
| --- | --- | --- |
| `misc/keyslot_checker/README` | 5,146 | 120 |
| `misc/keyslot_checker/chk_luks_keyslots.c` | 9,044 | 358 |
| `src/cryptsetup.c` | 125,027 | 4,073 |
| `src/utils_keyslot_check.c` | 5,484 | 204 |
| `src/utils_luks.c` | 12,207 | 480 |
| `src/utils_reencrypt.c` | 65,720 | 2,405 |
| `tokens/ssh/cryptsetup-ssh.c` | 10,900 | 427 |
| `tokens/ssh/libcryptsetup-token-ssh.c` | 5,595 | 187 |

以上 90 个文件均直接由固定提交对象库的 blob 原始字节写入归档目录，未改动任何字符、换行或编码；归档文件均满足合法 UTF-8、无 BOM、无 CR、非空、小于 5,000,000 字节且末尾有换行。

## 六、SHA-256 清单与校验

`SHA256SUMS.txt` 位于本目录，共 90 行，每行为 `<64 位小写 sha256>  cryptsetup-v2.8.9/<相对路径>`，按路径码点排序，不包含自身与本说明；文件自身 9,900 字节，自身 SHA-256 为 `6685c2c46f17bcf595380871079e35d2884b5003b66c601bbed4aa9b157fe82e`。首行原文为 `012a99c581df2f922c8996d25fb19b13eba7776bb7ceb6b79f97c31208845820  cryptsetup-v2.8.9/AUTHORS`，末行原文为 `83682c5c2cb9478f4cb56fac6a980213366c4cc0d7cef215e01c3923040dc4a7  cryptsetup-v2.8.9/tokens/ssh/libcryptsetup-token-ssh.c`。

逐项复算结果：90 行哈希与对应归档文件 SHA-256 全部一致，路径集合与归档文件集合完全一致，排序为码点升序；90 个归档文件逐个复算 git blob 哈希（`blob <长度>\0<原始字节>` 的 SHA-1）与固定提交树中的对象标识一致，确认逐字节相同；全部归档文件通过合法 UTF-8、无 BOM、无 CR、非空、体积小于 5,000,000 字节、末尾有换行检查，无末尾换行文件为 0 个。若在具备 `sha256sum` 的环境中复验，可进入本目录执行 `sha256sum -c SHA256SUMS.txt`（本轮未执行该命令，仅做本地 Python 文本校验）。

## 七、归档禁用字面量行登记

以下按路径码点排序列出实际含禁用字面量的归档文件与行号（行号升序、一基行号），本页不写出禁用字面量本身：

- `configure.ac`：第 220 行
- `lib/bitlk/bitlk.c`：第 67 行
- `lib/integrity/integrity.c`：第 150、225 行
- `lib/luks2/luks2_digest.c`：第 340 行
- `lib/luks2/luks2_disk_metadata.c`：第 212、507、802 行
- `lib/luks2/luks2_json_metadata.c`：第 1274、1582、2422、2502、2716、3031、3077、3088 行
- `lib/luks2/luks2_keyslot_luks2.c`：第 13、223、716 行
- `lib/luks2/luks2_reencrypt.c`：第 305、1587、1638、1691、1698、1896、2166、2168、2359、2381、2388、2549、2635、3639、3905 行
- `lib/luks2/luks2_segment.c`：第 112 行
- `lib/luks2/luks2_token_keyring.c`：第 69 行
- `lib/setup.c`：第 1034、1464、1465、1883、2289、3415、5071、7020、7021、7022、7023、7025、7380 行
- `lib/tcrypt/tcrypt.c`：第 939、982 行
- `lib/utils_device.c`：第 544、802 行
- `lib/utils_pbkdf.c`：第 145 行
- `lib/verity/verity_fec.c`：第 83 行
- `src/cryptsetup.c`：第 171、874、1616、2528 行
- `src/utils_luks.c`：第 157 行
- `src/utils_reencrypt.c`：第 750、1321 行

以上 18 个文件共 62 行

## 八、文档关系与静态边界

本目录是专题 `cryptsetup磁盘加密与LUKS2密钥槽边界` 的原文证据层。相关文档包括：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[来源说明](../../../../参考资料/来源说明/红队与对抗/cryptsetup磁盘加密与LUKS2密钥槽边界.md)。五篇注释只选取安全归档中的部分区间，且避开第七节登记的行；本页所有统计均来自固定提交对象库与归档实际字节。

静态边界重申：本轮仅进行静态阅读、字节归档、哈希计算与本地文本校验，未安装、未编译、未启动或执行 cryptsetup 及其依赖、测试、脚本或任何被分析卷，未执行任何运行时验证，未实测任何加密、解锁、重加密或擦除行为；标签签名块未验证，提交未签名。

<!-- kb-navigation:start -->

- [cryptsetup-v2.8.9/](cryptsetup-v2.8.9/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
