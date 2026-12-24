# 拆解注释索引：libsodium 密码原语与误用边界

本目录包含五篇逐段拆解注释，对 libsodium 标签 `1.0.23-RELEASE`（annotated tag 对象 `4d3871db9490f069a136fd280ce9a5dc74f22dcd`，解引用提交 `b31e16007ab367999aa20228e6e47bb069dd0693`，提交日期 2026-12-21）的公共入口、初始化与随机源、运行时 CPU 检测、常量时间比较与防御性内存、编解码、AEAD 与 secretbox/box、Ed25519/X25519、BLAKE2b/SipHash/KDF、口令哈希、流密码、HMAC 认证、构建元数据与测试脚本做原文节选和导读。五篇共 129 处节选，覆盖 64 个归档文件，全部节选由构建脚本从 `上游原文/libsodium-1.0.23-RELEASE/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 libsodium、构建工具、编译器或任何依赖，未运行任何编译、测试或探测，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-初始化随机源与运行时注释.md](01-初始化随机源与运行时注释.md) | 24 | 12 | `src/libsodium/include/sodium.h` L5-L83（节选 5-16、71-83）<br>`src/libsodium/include/sodium/core.h` L11-L22（节选 11-22）<br>`src/libsodium/sodium/core.c` L27-L220（节选 27-57、190-220）<br>`src/libsodium/include/sodium/version.h.in` L7-L11（节选 7-11）<br>`src/libsodium/sodium/version.c` L4-L29（节选 4-29）<br>`src/libsodium/include/sodium/runtime.h` L11-L55（节选 11-55）<br>`src/libsodium/sodium/runtime.c` L284-L377（节选 284-320、323-365、367-377）<br>`src/libsodium/include/sodium/randombytes.h` L19-L60（节选 19-60）<br>`src/libsodium/randombytes/randombytes.c` L79-L176（节选 79-102、127-176）<br>`src/libsodium/randombytes/sysrandom/randombytes_sysrandom.c` L242-L413（节选 242-301、354-385、400-413）<br>`src/libsodium/randombytes/internal/randombytes_internal_random.c` L117-L648（节选 117-144、533-552、573-597、605-633、641-648）<br>`src/libsodium/include/sodium/private/common.h` L74-L299（节选 74-111、283-299） |
| [02-常量时间防御工具与编解码注释.md](02-常量时间防御工具与编解码注释.md) | 24 | 4 | `src/libsodium/include/sodium/utils.h` L29-L148（节选 29-50、79-101、116-148）<br>`src/libsodium/sodium/utils.c` L65-L824（节选 65-90、122-165、183-210、228-274、276-321、323-370、414-437、439-470、603-644、646-667、676-705、751-790、794-824）<br>`src/libsodium/sodium/codecs.c` L14-L344（节选 14-39、41-102、104-115、165-182、184-248、275-344）<br>`src/libsodium/crypto_verify/verify.c` L27-L103（节选 27-56、58-103） |
| [03-AEAD与SecretboxBox注释.md](03-AEAD与SecretboxBox注释.md) | 27 | 12 | `src/libsodium/include/sodium/crypto_aead_chacha20poly1305.h` L14-L113（节选 14-35、92-113）<br>`src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` L20-L330（节选 20-58、91-133、135-164、247-300、302-330）<br>`src/libsodium/include/sodium/crypto_aead_xchacha20poly1305.h` L14-L33（节选 14-33）<br>`src/libsodium/crypto_aead/xchacha20poly1305/aead_xchacha20poly1305.c` L121-L227（节选 121-173、175-227）<br>`src/libsodium/include/sodium/crypto_aead_aes256gcm.h` L4-L61（节选 4-22、37-61）<br>`src/libsodium/crypto_aead/aes256gcm/aead_aes256gcm.c` L50-L157（节选 50-76、151-157）<br>`src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` L7-L1024（节选 7-30、32-45、736-776、901-944、1014-1024）<br>`src/libsodium/include/sodium/crypto_secretbox_xsalsa20poly1305.h` L15-L63（节选 15-29、53-63）<br>`src/libsodium/crypto_secretbox/crypto_secretbox_easy.c` L16-L136（节选 16-68、82-136）<br>`src/libsodium/crypto_secretbox/xsalsa20poly1305/secretbox_xsalsa20poly1305.c` L8-L55（节选 8-55）<br>`src/libsodium/crypto_box/curve25519xsalsa20poly1305/box_curve25519xsalsa20poly1305.c` L11-L49（节选 11-49）<br>`src/libsodium/crypto_box/crypto_box_easy.c` L20-L115（节选 20-61、91-115） |
| [04-签名曲线哈希与KDF注释.md](04-签名曲线哈希与KDF注释.md) | 26 | 16 | `src/libsodium/include/sodium/crypto_sign_ed25519.h` L22-L118（节选 22-40、78-118）<br>`src/libsodium/crypto_sign/ed25519/sign_ed25519.c` L44-L96（节选 44-96）<br>`src/libsodium/crypto_sign/ed25519/ref10/keypair.c` L12-L84（节选 12-30、45-84）<br>`src/libsodium/crypto_sign/ed25519/ref10/sign.c` L11-L128（节选 11-33、49-94、96-128）<br>`src/libsodium/crypto_sign/ed25519/ref10/open.c` L14-L97（节选 14-57、68-97）<br>`src/libsodium/include/sodium/crypto_scalarmult.h` L29-L40（节选 29-40）<br>`src/libsodium/crypto_scalarmult/curve25519/scalarmult_curve25519.c` L14-L35（节选 14-35）<br>`src/libsodium/crypto_scalarmult/curve25519/ref10/x25519_ref10.c` L16-L145（节选 16-70、72-145）<br>`src/libsodium/include/sodium/crypto_generichash_blake2b.h` L25-L67（节选 25-67）<br>`src/libsodium/include/sodium/crypto_generichash.h` L16-L48（节选 16-48）<br>`src/libsodium/crypto_generichash/blake2b/ref/generichash_blake2b.c` L12-L67（节选 12-26、46-67）<br>`src/libsodium/crypto_generichash/blake2b/ref/blake2b-ref.c` L178-L438（节选 178-213、291-331、334-369、410-438）<br>`src/libsodium/include/sodium/crypto_shorthash_siphash24.h` L16-L43（节选 16-43）<br>`src/libsodium/crypto_shorthash/siphash24/ref/shorthash_siphash24_ref.c` L5-L71（节选 5-71）<br>`src/libsodium/include/sodium/crypto_kdf_blake2b.h` L17-L38（节选 17-38）<br>`src/libsodium/crypto_kdf/blake2b/kdf_blake2b.c` L31-L52（节选 31-52） |
| [05-口令哈希流认证与构建测试注释.md](05-口令哈希流认证与构建测试注释.md) | 28 | 20 | `src/libsodium/include/sodium/crypto_pwhash.h` L21-L108（节选 21-27、97-108）<br>`src/libsodium/include/sodium/crypto_pwhash_argon2id.h` L17-L64（节选 17-64）<br>`src/libsodium/include/sodium/crypto_pwhash_argon2i.h` L17-L64（节选 17-64）<br>`src/libsodium/include/sodium/crypto_pwhash_scryptsalsa208sha256.h` L17-L77（节选 17-77）<br>`src/libsodium/crypto_pwhash/crypto_pwhash.c` L128-L207（节选 128-172、174-207）<br>`src/libsodium/crypto_pwhash/argon2/pwhash_argon2id.c` L135-L237（节选 135-179、181-237）<br>`src/libsodium/crypto_pwhash/argon2/pwhash_argon2i.c` L244-L294（节选 244-294）<br>`src/libsodium/crypto_pwhash/argon2/argon2.c` L86-L279（节选 86-166、210-279）<br>`src/libsodium/crypto_pwhash/scryptsalsa208sha256/pwhash_scryptsalsa208sha256.c` L18-L305（节选 18-53、157-188、244-305）<br>`src/libsodium/include/sodium/crypto_stream.h` L4-L10（节选 4-10）<br>`src/libsodium/include/sodium/crypto_stream_chacha20.h` L59-L72（节选 59-72）<br>`src/libsodium/crypto_stream/chacha20/stream_chacha20.c` L135-L158（节选 135-158）<br>`src/libsodium/crypto_stream/chacha20/ref/chacha20_ref.c` L45-L78（节选 45-78）<br>`src/libsodium/include/sodium/crypto_auth_hmacsha512256.h` L15-L34（节选 15-34）<br>`src/libsodium/crypto_auth/hmacsha512256/auth_hmacsha512256.c` L55-L94（节选 55-94）<br>`configure.ac` L1-L1087（节选 1-18、1045-1087）<br>`test/constcheck.sh` L1-L22（节选 1-22）<br>`test/default/verify1.c` L15-L66（节选 15-66）<br>`test/default/misuse.c` L1-L190（节选 1-64、118-190）<br>`README.markdown` L8-L40（节选 8-40） |
| 合计 | 129 | 64 | 五篇合计覆盖 64 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 64 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/libsodium-1.0.23-RELEASE/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-初始化随机源与运行时注释.md) | 第 3、4、12、14 章 | `sodium.h`、`core.h`/`core.c` 的统一入口、`sodium_init()` 与误用处理；`version.h.in`/`version.c` 的版本访问器；`runtime.h`/`runtime.c` 的 CPU 特性与 XCR0 检查；`randombytes.h`/`randombytes.c` 的接口和拒绝采样，`sysrandom` 与 `internal` 后端的初始化、填充、密钥演进和实现表；`common.h` 的端序读写与内存栅栏 |
| [02](02-常量时间防御工具与编解码注释.md) | 第 3、11 章 | `utils.h`/`utils.c` 的 `sodium_memzero()`、`sodium_memcmp()`、`sodium_compare()`、`sodium_is_zero()`、增减函数、页大小与金丝雀、`mlock`、保护页分配与释放、`sodium_pad()`/`sodium_unpad()`；`codecs.c` 的十六进制与 Base64 编解码、变体校验和常量时间映射；`verify.c` 的 SSE2 与通用定长比较 |
| [03](03-AEAD与SecretboxBox注释.md) | 第 5、6、13、15 章 | `crypto_aead_chacha20poly1305` 原始/IETF 构造与头文件常量、`crypto_aead_xchacha20poly1305` 的 HChaCha20 派生、`crypto_aead_aes256gcm` 头文件警告与占位回退、AESNI 实现的目标属性/并行参数/加密检查/解密校验/可用性查询；secretbox 头文件与 easy 分离实现、NaCl 兼容实现；Curve25519 box 密钥对、`beforenm()` 与 easy/open 包装 |
| [04](04-签名曲线哈希与KDF注释.md) | 第 7、8、13、15 章 | Ed25519 头文件常量与转换/预哈希接口、私钥拆分、种子密钥对夹紧、Ed25519 与 Curve25519 转换、DOM2 前缀与确定性签名、验证规范性与小阶点检查、组合打开清零；Curve25519 标量乘全零检查、小阶黑名单与 Montgomery 阶梯；BLAKE2b 头文件与校验/带密钥初始化/最终化/CPU 选择、SipHash-2-4 参考实现、BLAKE2b KDF 的盐与个人化字段 |
| [05](05-口令哈希流认证与构建测试注释.md) | 第 4、9、10、13、14、15 章 | 口令哈希算法常量、Argon2i/Argon2id 与 scrypt 参数范围、`crypto_pwhash` 分发、Argon2 原始/字符串/验证与重哈希、scrypt 参数选择与验证、流密码不认证警告与 ChaCha20 IETF 计数边界/状态布局、HMAC-SHA-512/256 截断与验证；`configure.ac` 版本与特性检测、`constcheck.sh`、`verify1.c` 与 `misuse.c` 测试链、`README.markdown` 发布模型 |

主文第 1、2、3、16 章提供版本、归档取舍、接口总览、检测衔接与已知缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码、构建元数据与测试脚本；[检测映射.md](../检测映射.md) 的 C1～C9 则把注释中的初始化、随机源、AEAD 与 box、签名与曲线、哈希/KDF、口令哈希、流密码/认证、防御性工具与构建测试线索转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，逐行保持原始字节内容；如果要在本地复核，建议直接对 `上游原文/libsodium-1.0.23-RELEASE/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、常量值、分支描述与失败路径都来自这一固定提交；在阅读 [上游原文/README.md](../上游原文/README.md) 时可以对照分组与体量说明，判断某个源文件是否完整归档。

需要特别留意归档边界与实现差异：归档共 90 个文件，覆盖 64 个文件中的 129 处节选，其余 26 个归档文件只在主文、检测映射或上游说明中引用；`sodium_malloc()` 公开头注释写填充 `0xd0`，而 `utils.c` 实际定义并使用 `GARBAGE_VALUE 0xdb`；`crypto_generichash_blake2b` 公开头声明密钥最小 16 字节，但实现层只拒绝超过 64 字节的密钥；`crypto_secretbox_open_detached()` 在标签失败时不改写明文缓冲，而 Ed25519 组合打开与 Argon2/ChaCha20 等路径会在失败时清零或覆盖输出。这些差异均以归档源码为准，五篇讲解已分别注明。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、12,440 字节，自身 SHA-256 为 `00807b415b851933351a99a377fbe5fc865235dc56a41386f8a301911a4bd3da`，首行为 `421a6649175a18f9c321e7518e8558acca6695c7642cff46042b670da0adadaf  libsodium-1.0.23-RELEASE/ChangeLog`，末行为 `486ddd960ce80be2ed8db0a185dd3c2b6fd0ab6c9e2fe22feb17663d3b005caf  libsodium-1.0.23-RELEASE/test/default/verify1.c`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/libsodium-1.0.23-RELEASE/` 读取 1-based 闭区间，逐行与代码块比较；归档为 LF 换行、无 CR，90 个文件均以 LF 结尾，没有需要保留无末尾换行的文件。
3. 核对节选数量与索引：五篇导语分别声明“节选 24 处”“节选 24 处”“节选 27 处”“节选 26 处”“节选 28 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 129 处、去重覆盖 64 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `00807b41…` 与 12,440 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 libsodium、Autotools、Zig、编译器或任何依赖，未执行任何编译、测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-初始化随机源与运行时注释.md](01-初始化随机源与运行时注释.md)
- [02-常量时间防御工具与编解码注释.md](02-常量时间防御工具与编解码注释.md)
- [03-AEAD与SecretboxBox注释.md](03-AEAD与SecretboxBox注释.md)
- [04-签名曲线哈希与KDF注释.md](04-签名曲线哈希与KDF注释.md)
- [05-口令哈希流认证与构建测试注释.md](05-口令哈希流认证与构建测试注释.md)

<!-- kb-navigation:end -->
