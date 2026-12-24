# 密码学攻击与 CTF：上游原文清单

本目录归档 CTF Wiki 中文版密码学章节中与五类经典攻击直接相关的 6 个 Markdown 源文件与许可证：Padding Oracle、CBC 字节反转、填充方案差异、RSA 模数相关攻击（含共模与非互素）、哈希长度扩展、伪随机数生成器分类与问题。

## 来源、固定版本与许可

| 项 | 内容 |
| --- | --- |
| 来源项目 | `ctf-wiki/ctf-wiki` |
| 来源 URL | `https://github.com/ctf-wiki/ctf-wiki` |
| 固定提交 | commit `197f49fafc7fc5b22b332f1bd1ce8e2dd27d4027`（2026-12-07T18:42:20+11:00，默认分支浅克隆获取） |
| 取得时间 | 2026-12-24 |
| 许可 | CC BY-NC-SA 4.0（Attribution-NonCommercial-ShareAlike 4.0 International），见 [LICENSE](ctf-wiki/LICENSE) |
| 归档方式 | 保留上游相对路径复制，未修改正文与换行；逐文件哈希见 [SHA256SUMS.txt](SHA256SUMS.txt) |

CTF Wiki 为 **CC BY-NC-SA 4.0（非 MIT、含非商业与相同方式共享条款）**，**独立归档，不并入自写 MIT 内容**。主文档只做短句摘录、行号定位与独立中文机制说明；引用与再分发须遵守署名、非商业与相同方式共享条件。

## 文件说明

| 库内文件 | 上游路径 | 内容要点 |
| --- | --- | --- |
| [padding-oracle-attack.md](ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md) | `docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md` | 攻击前提（PKCS5 Padding、CBC、可拦截密文、可获得 padding 是否正确反馈，第 5–18 行）、逐字节恢复中间值原理（第 20–51 行）、HITCON Secret Server 变形案例（第 55–129 行） |
| [cbc.md](ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) | `docs/zh/docs/crypto/blockcipher/mode/cbc.md` | CBC 加解密流程与 IV 要求（第 1–48 行）；字节反转攻击（修改 `C_n` 使下一明文块变为目标值，第 52–70 行）；Padding Oracle 小节（第 165 行起） |
| [padding.md](ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding.md) | `docs/zh/docs/crypto/blockcipher/mode/padding.md` | 填充不正确会抛异常这一侧信道来源（第 7 行）；PKCS5、`0x80` 补零、末字节记长度、零填充、空格填充等方案（第 9–66 行）；填充处理不当的 CTF 案例（第 68 行起） |
| [rsa_module_attack.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md) | `docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md` | 暴力分解、`|p-q|` 大小关系、`p±1` 光滑、模不互素（第 487 行起）、共模攻击条件与扩展欧几里得推导（第 542–565 行） |
| [attack.md](ctf-wiki/docs/zh/docs/crypto/hash/attack.md) | `docs/zh/docs/crypto/hash/attack.md` | 哈希长度扩展攻击前提与原理（第 18–56 行）：`H(key ∥ message)` 构造、Merkle–Damgård 填充与链接变量续算；后接算法设计有误案例 |
| [intro.md](ctf-wiki/docs/zh/docs/crypto/streamcipher/prng/intro.md) | `docs/zh/docs/crypto/streamcipher/prng/intro.md` | PRNG 种子决定序列、随机性/不可预测性/不可重现性三类对照（第 5–25 行）、周期与 LCG/Mersenne Twister/xorshift/LFSR 等分类（第 27–46 行） |

## 排除范围与核验

- 未复制图片、其他语言版本、古典密码、椭圆曲线、格攻击与 RSA 侧信道等相邻章节，只取主文档直接引用的 6 个文件。
- 未运行任何 CTF 题目脚本；代码与公式仅作静态摘录核对。

证据状态：`静态摘录`。

## b41 批次增补上游（R-DEEP-134 / R-DEEP-135）

取得时间均为 2026-12-24，逐文件 SHA-256 已并入 [SHA256SUMS.txt](SHA256SUMS.txt)（共 24 条，原 7 条保持不变）。

| 库内文件 | 来源 URL / 固定版本 | 许可 | 用途 |
| --- | --- | --- | --- |
| [rfc/rfc2104.html](rfc/rfc2104.html) | `https://www.rfc-editor.org/rfc/rfc2104.html`（RFC 2104，1997-02） | IETF Trust / RFC 文档许可 | HMAC 构造与 `H(secret ∥ msg)` 修复依据 |
| [rfc/rfc5116.html](rfc/rfc5116.html) | `https://www.rfc-editor.org/rfc/rfc5116.html`（RFC 5116，2008-01） | IETF Trust / RFC 文档许可 | AEAD nonce 生成与 §3.1 唯一性要求 |
| [rfc/rfc6979.html](rfc/rfc6979.html) | `https://www.rfc-editor.org/rfc/rfc6979.html`（RFC 6979，2013-08） | IETF Trust / RFC 文档许可 | §3.2 确定性 k 生成流程 |
| [rfc/rfc8439.html](rfc/rfc8439.html) | `https://www.rfc-editor.org/rfc/rfc8439.html`（RFC 8439，2018-06） | IETF Trust / RFC 文档许可 | ChaCha20-Poly1305 96-bit nonce 与 §2.8 AEAD 构造 |
| [rfc/rfc8446.html](rfc/rfc8446.html) | `https://www.rfc-editor.org/rfc/rfc8446.html`（RFC 8446，2018-08） | IETF Trust / RFC 文档许可 | §4.1.3 降级哨兵与 §4.2.1 supported_versions |
| [nvd-cve-2022-21449.json](nvd-cve-2022-21449.json) | `https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2022-21449`（NVD API 原始响应） | NVD 公共数据（美国政府作品，公共领域） | CVE-2022-21449 影响版本与描述原文，非 HTML 页面 |
| [libsodium-1.0.23-RELEASE/LICENSE](libsodium-1.0.23-RELEASE/LICENSE) | `https://github.com/jedisct1/libsodium.git`，tag `1.0.23-RELEASE`，commit `b31e16007ab367999aa20228e6e47bb069dd0693` | ISC | 常量时间比较与 AEAD nonce 边界源码的许可文本 |
| [libsodium-1.0.23-RELEASE/src/libsodium/crypto_verify/verify.c](libsodium-1.0.23-RELEASE/src/libsodium/crypto_verify/verify.c) | 同上 | ISC | `crypto_verify_16/32/64()` 常量时间比较实现 |
| [libsodium-1.0.23-RELEASE/src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c](libsodium-1.0.23-RELEASE/src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c) | 同上 | ISC | 先验证标签后解密与失败清零实现 |
| [libsodium-1.0.23-RELEASE/src/libsodium/include/sodium/crypto_aead_aes256gcm.h](libsodium-1.0.23-RELEASE/src/libsodium/include/sodium/crypto_aead_aes256gcm.h) | 同上 | ISC | AES-GCM nonce 重用与 350 GB 数据上限注释 |
| [libsodium-1.0.23-RELEASE/src/libsodium/randombytes/randombytes.c](libsodium-1.0.23-RELEASE/src/libsodium/randombytes/randombytes.c) | 同上 | ISC | `randombytes_uniform()` 拒绝采样与确定性伪随机边界 |
| [ctf-wiki/.../rsa_coppersmith_attack.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_coppersmith_attack.md) | `https://github.com/ctf-wiki/ctf-wiki`，commit `197f49fafc7fc5b22b332f1bd1ce8e2dd27d4027` | CC BY-NC-SA 4.0（独立归档） | Coppersmith 单变量小根、广播/线性填充/高位已知攻击 |
| [ctf-wiki/.../rsa_e_attack.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_e_attack.md) | 同上 | CC BY-NC-SA 4.0（独立归档） | 小公钥指数 e 与 Rabin 算法 |
| [ctf-wiki/.../rsa_pkcs_attack.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_pkcs_attack.md) | 同上 | CC BY-NC-SA 4.0（独立归档） | Bleichenbacher PKCS#1 v1.5 签名伪造条目（上游标注「待补充」） |
| [ctf-wiki/.../rsa_complex.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_complex.md) | 同上 | CC BY-NC-SA 4.0（独立归档） | RSA parity oracle 与复杂题目（第 78–98 行） |
| [ctf-wiki/.../rsa_d_attack.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_d_attack.md) | 同上 | CC BY-NC-SA 4.0（独立归档） | 私钥 d 泄露与 Wiener 攻击条件 |
| [ctf-wiki/.../rsa_extending_wiener.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_extending_wiener.md) | 同上 | CC BY-NC-SA 4.0（独立归档） | 扩展 Wiener 攻击（多小 d 与连分数扩展） |

libsodium 为 ISC 许可，可与自写 MIT 内容并存但须保留许可文本与署名；CTF Wiki 为 CC BY-NC-SA 4.0，**独立归档，不并入自写 MIT 内容**；IETF RFC 与 NVD 数据按各自文档许可与公共数据条款引用。所有新增归档文件均排除 vendor、二进制与 >5 MB 文件，未执行任何源码或脚本。

## b40 批次增补上游（R-DEEP-133）

取得时间均为 2026-12-24。本批新增 12 个文件并全部保留原许可文本；当前 [SHA256SUMS.txt](SHA256SUMS.txt) 已按目录实际文件重新计算，共 36 条（原 7 条 + b41 增补 17 条 + 本批 12 条），不含 `README.md` 与 `SHA256SUMS.txt` 自身。非 MIT 许可材料均**独立归档，不并入自写 MIT 内容**。

| 库内文件 | 来源 URL / 固定版本 | 许可 | 用途与行号 |
| --- | --- | --- | --- |
| [rfc/rfc5246.txt](rfc/rfc5246.txt) | `https://www.rfc-editor.org/rfc/rfc5246.txt`（RFC 5246，2008-08，TLS 1.2） | IETF Trust / RFC 文档许可 | §6.2.3.2 `GenericBlockCipher`、随机显式 IV、`bad_record_mac` 强制条款与 `padding_length` 0..255 定义（第 1223–1280 行） |
| [openssl-1.1.1w/LICENSE](openssl-1.1.1w/LICENSE) | `https://github.com/openssl/openssl`，tag `OpenSSL_1_1_1w`（标签对象 `529ba79d5b9cc7e7139c32819e995cb123ab6f93`），commit `e04bd3433fd84e1861bf258ea37928d9845e6a86` | OpenSSL License + SSLeay License（双许可，非 MIT） | 许可文本 |
| [openssl-1.1.1w/ssl/record/ssl3_record.c](openssl-1.1.1w/ssl/record/ssl3_record.c) | 同上 | 同上（OpenSSL + SSLeay，独立归档） | `tls1_cbc_remove_padding` 定义（第 1431–1507 行）、调用处（第 1151–1174 行）、`bad_record_mac` 归一与日志防泄露注释（第 529–565、591–645、669–678 行）、ETM 先验 MAC（第 508–523 行） |
| [openssl-1.1.1w/ssl/s3_cbc.c](openssl-1.1.1w/ssl/s3_cbc.c) | 同上 | 同上（OpenSSL + SSLeay，独立归档） | `ssl3_cbc_digest_record` 定义（第 128 行起）与常量时间构造哈希块/填充（第 402–445 行），防 Lucky13 时序 oracle |
| [openssl-3.6.5/LICENSE.txt](openssl-3.6.5/LICENSE.txt) | `https://github.com/openssl/openssl`，tag `openssl-3.6.5`（标签对象 `f93be98fe7c796e92fc999dd1a21a5212d4e4f8e`），commit `c8bd5a57108599ac650bbae77fcabe3109dab2e8` | Apache-2.0 | 许可文本（独立归档） |
| [openssl-3.6.5/ssl/record/methods/tls_pad.c](openssl-3.6.5/ssl/record/methods/tls_pad.c) | 同上 | Apache-2.0（独立归档） | SSLv3 `ssl3_cbc_remove_padding_and_mac`（第 37–79 行）、TLS `tls1_cbc_remove_padding_and_mac`（第 82–164 行）、`ssl3_cbc_copy_mac` 用 `RAND_bytes_ex` 生成 `randmac` 并在 `good==0` 时返回随机 MAC（第 182–310 行，尤其第 239–240、288–291、304–306 行） |
| [openssl-3.6.5/ssl/record/methods/ssl3_meth.c](openssl-3.6.5/ssl/record/methods/ssl3_meth.c) | 同上 | Apache-2.0（独立归档） | `ssl3_cipher` 返回值契约注释（第 89–94 行）、公开无效长度预检（第 145–150 行）、provider `EVP_CipherUpdate`+`OSSL_CIPHER_PARAM_TLS_MAC` 路径（第 155–177 行）与遗留 CBC 分支调用（第 180–195 行）、`bad_record_mac` 责任划分注释 |
| [python-paddingoracle/LICENSE](python-paddingoracle/LICENSE) | `https://github.com/mwielgoszewski/python-paddingoracle`（PyPI 包名 `paddingoracle`，PyPI 版本 `0.2.2`），固定 commit `0b6c100515c60e0236fa4c0fcc79ba47748cf857`（HEAD） | BSD 3-Clause（Copyright (c) 2015, Marcin Wielgoszewski） | 许可文本（独立归档） |
| [python-paddingoracle/paddingoracle.py](python-paddingoracle/paddingoracle.py) | 同上 | BSD 3-Clause（独立归档） | `BadPaddingException`（第 15–20 行）、`PaddingOracle` 基类与 `oracle`/`analyze` 契约（第 23–65 行）、`encrypt`（第 67–108 行）、`decrypt`（第 110–159 行）、`bust` 枚举与 `max_retries`/`last_ok` 重试及异常处理（第 161–265 行） |
| [python-paddingoracle/utils.py](python-paddingoracle/utils.py) | 同上 | BSD 3-Clause（独立归档） | .NET `ScriptResource.axd`/`WebResource.axd` Base64 格式转换与 MS10-070 密文块对齐辅助（第 5–27 行） |
| [python-paddingoracle/example.py](python-paddingoracle/example.py) | 同上 | BSD 3-Clause（独立归档） | 上游用法示例（静态阅读，未运行） |
| [python-paddingoracle/README.rst](python-paddingoracle/README.rst) | 同上 | BSD 3-Clause（独立归档） | 上游说明、`oracle` 子类写法与安装说明（PyPI 包名为 `paddingoracle`） |

未归档材料说明：Vaudenay（EUROCRYPT 2002）与 Bleichenbacher（CRYPTO 1998）原论文 PDF 受出版商版权限制、无开放再分发许可，仅在主文档写明书目信息并交叉核对机制，不伪造原文摘录。python-paddingoracle 仅归档源码静态阅读，未安装或执行。
