# nonce 重用与 ECDSA 偏差：AEAD 密钥流复用、确定性 k 与校验实现缺陷

## 标题与范围

本文整理三类与「一次性值」直接相关的密码学失效：AEAD/流密码的 `(key, nonce)` 重用、ECDSA 签名临时标量 `k` 的重用与偏差，以及签名校验实现缺失导致的无效签名被接受（CVE-2022-21449）。重点是给出每条结论成立的前提、可逐行核对的上游原文位置、修复取舍与检测观测边界，供短上下文模型按题查资料并给出出处。不涉及真实服务探测或真实密钥。

证据状态：**静态摘录**。上游原文与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；未编译、未运行 libsodium、未对任何线上服务发起测试。

## 1. AEAD nonce 唯一性要求与重用后果

上游依据：[RFC 5116 §3.1](上游原文/rfc/rfc5116.html)、[RFC 8439 §2.8](上游原文/rfc/rfc8439.html)、[libsodium `crypto_aead_aes256gcm.h` L4-22](上游原文/libsodium-1.0.23-RELEASE/src/libsodium/include/sodium/crypto_aead_aes256gcm.h)。

- RFC 5116 §3.1 原文要求："It is essential for security that the nonces be constructed in a manner that respects the requirement that each nonce value be distinct for each invocation of the authenticated encryption operation, for any fixed value of the key." 同一密钥下多设备加密必须协调 nonce 唯一性；长期密钥跨重启使用时要对 nonce 做非易失存储检查点（"checkpointing of the nonce"），并等待存储确认后再推进；协调困难时应更换密钥，而不是复用 nonce。
- RFC 8439 §2.8 对 IETF ChaCha20-Poly1305 定义 96-bit nonce，并规定 "Words 13-15 are a nonce, which MUST not be repeated for the same key"；同一 `(key, nonce)` 下块计数器从 1 递增生成密钥流，因此两次加密不同明文会得到 `C1 ⊕ C2 = P1 ⊕ P2`，同时 Poly1305 一次性认证密钥由首块前 32 字节派生，重用还会泄露认证密钥并允许伪造标签。
- libsodium 头文件 [crypto_aead_aes256gcm.h L4-22](上游原文/libsodium-1.0.23-RELEASE/src/libsodium/include/sodium/crypto_aead_aes256gcm.h) 摘录："No more than ~ 350 GB of input data should be encrypted with a given key." 以及 "nonces are short and repeated nonces would totally destroy the security of this scheme. Nonces should thus come from atomic counters, which can be difficult to set up in a distributed environment." 头文件建议在无强需求时改用 `crypto_aead_xchacha20poly1305_ietf_*()`（24 字节 nonce）或 `crypto_secretbox()`。
- 复用模式判断：随机 96-bit nonce 在单密钥约 2^32 条消息后碰撞概率显著；原子计数器在进程重启、容器副本、虚拟机快照回滚时容易回退。TLS 1.3 以每连接独立流量密钥缩小 scope，但同一连接内仍禁止计数器回绕。

## 2. 常量时间验证与失败清零：libsodium 1.0.23 对照

上游依据：[`verify.c` L27-83](上游原文/libsodium-1.0.23-RELEASE/src/libsodium/crypto_verify/verify.c)、[`aead_chacha20poly1305.c` L247-300](上游原文/libsodium-1.0.23-RELEASE/src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c)、[`randombytes.c` L127-176](上游原文/libsodium-1.0.23-RELEASE/src/libsodium/randombytes/randombytes.c)。

- `crypto_verify_n()` 非 SSE2 路径（`verify.c` L62-83）把全部字节异或累积到 `volatile uint16_t d`，循环内不提前 `return`，再用 `__asm__ __volatile__("" : "+r"(d) :)` 与 `optblocker_u16` 阻止编译器把循环优化为逐字节早退，最后 `d--; d = ((d >> 13) ^ optblocker_u16) >> 2; return (int) d - 1;`。相等返回 0、不等返回 -1，比较耗时与首个不同字节的位置无关。SSE2 路径（L31-56）用 `_mm_xor_si128` / `_mm_or_si128` 累积 16 字节块并 `_mm_movemask_epi8` 汇总。
- `crypto_aead_chacha20poly1305_ietf_decrypt_detached()`（`aead_chacha20poly1305.c` L247-300）先按 "AD + pad0 + C + pad0 + len(AD) + len(C)" 重算 Poly1305，调用 `crypto_verify_16(computed_mac, mac)`，清零 `computed_mac`；`m == NULL` 时只返回比较结果；`ret != 0` 时 `memset(m, 0, mlen)` 再返回 -1；仅认证通过后才执行 `ACQUIRE_FENCE` 并以 `crypto_stream_chacha20_ietf_xor_ic(..., 1U, k)` 解密。这一顺序保证填充/标签错误不泄露明文，也不给攻击者通过解密输出做区分的通道。
- `randombytes_uniform()`（`randombytes.c` L127-148）以 `min = (1U + ~upper_bound) % upper_bound` 作拒绝阈值，拒绝小于 `min` 的 32 位随机数后再取模，避免简单 `% upper_bound` 的模偏差；用于把随机值映射到 `k` 的合法区间等场景。
- `randombytes_buf_deterministic()`（`randombytes.c` L159-176）以 32 字节种子作 ChaCha20-IETF 密钥、固定 12 字节 nonce `libsodiumDRG` 产生确定性输出。相同种子必得相同输出，因此**不能**把它当跨会话 nonce 或通用随机源；它适用于测试向量复现或确定性派生。
- 源码关键段落摘录（`verify.c` L70-82）：`volatile uint16_t d = 0U;` → `for (i = 0; i < n; i++) { d |= x[i] ^ y[i]; }` → `__asm__ __volatile__("" : "+r"(d) :);` → `d--; d = ((d >> 13) ^ optblocker_u16) >> 2; return (int) d - 1;`。若 `x == y` 则 `d = 0`，`d--` 后为 `0xffff`，`((0xffff >> 13) ^ optblocker_u16) >> 2` 经返回式得 0；任一字节不同则 `d >= 1`，`d--` 后最高位为 0，返回 -1。整段没有基于秘密数据的分支或内存访问索引。
- 解密路径关键段落摘录（`aead_chacha20poly1305.c` L282-296）：`ret = crypto_verify_16(computed_mac, mac);` → `sodium_memzero(computed_mac, sizeof computed_mac);` → `if (ret != 0) { memset(m, 0, mlen); return -1; }` → `ACQUIRE_FENCE;` → `crypto_stream_chacha20_ietf_xor_ic(m, c, mlen, npub, 1U, k);`。顺序不可颠倒：先校验再解密，且失败时主动覆盖调用方明文缓冲；若调用方复用未清零缓冲，错误标签仍可能留下旧数据，应由调用方另外管理缓冲生命周期。

### 2.1 库保证与调用方职责边界

| 接口/机制 | 库提供的保证 | 调用方仍须负责 |
| --- | --- | --- |
| `crypto_aead_*_encrypt` | 常量时间标签生成、按构造处理 AAD 与长度字段 | nonce 唯一性、消息不超过 `MESSAGEBYTES_MAX`（超限调用 `sodium_misuse()` 终止进程） |
| `crypto_aead_*_decrypt_detached` | 先验证标签、失败清零明文缓冲 | 检查返回值 `-1`、统一对外错误响应、不在失败分支复用脏缓冲 |
| `crypto_verify_16/32/64` | 常量时间比较、相等返回 0 | 对全部比较路径调用同一函数，避免先按长度或首字节分流 |
| `randombytes_uniform()` | 拒绝采样消除模偏差 | 用 CSPRNG 而非确定性后端生成 `k`/nonce；范围上界正确 |

## 3. ECDSA 的 k 重用、偏差与 RFC 6979 确定性 k

上游依据：[RFC 6979 §3.2](上游原文/rfc/rfc6979.html)、[NVD CVE-2022-21449 原始描述](上游原文/nvd-cve-2022-21449.json)。

- 签名方程 `s = k^{-1}(z + r·d) mod n`（`z` 为消息摘要整数，`r = (kG).x mod n`）。若同一私钥 `d` 对两条不同摘要 `z1、z2` 使用同一 `k`，则 `r1 = r2`，由 `s1 - s2 = k^{-1}(z1 - z2)` 直接得 `k = (z1 - z2)/(s1 - s2) mod n`，进而 `d = (s1·k - z1)/r1 mod n`。因此 ECDSA 的 `k` 与 AEAD nonce 同属「一次一值」，重用即私钥泄露。
- 不明显重用但高位/低位有偏差（弱 RNG、时间种子、部分截断）时，`s_i = k_i^{-1}(z_i + r_i·d)` 可改写为关于未知小整数 `k_i` 与 `d` 的隐藏数问题（HNP），用格规约（LLL/BKZ）在偏差足够大、样本足够多时恢复 `d`。CTF 场景常见 `k` 由 LCG 或固定前缀生成；判断依据是能否写出线性关系并估计格维度与样本量，不在真实服务上试探。
- RFC 6979 §3.2 给出确定性 `k` 生成：先 `h1 = H(m)`，`V = 0x01` 重复至 `hlen`、`K = 0x00` 重复至 `hlen`；再 `K = HMAC_K(V || 0x00 || int2octets(x) || bits2octets(h1))`、`V = HMAC_K(V)`、`K = HMAC_K(V || 0x01 || int2octets(x) || bits2octets(h1))`、`V = HMAC_K(V)`，最后循环 `T = HMAC_K(V || ...)` 直到落在 `[1, q-1]`。确定性消除了 RNG 故障导致的重用，但**同一私钥对同一消息必然产生同一签名**，且侧信道或私钥泄露后可通过 `x` 复算 `k`，因此仍要求私钥保密与恒定时间实现。API 设计上应优先使用带 RFC 6979 的成熟库（或 Ed25519 这类确定性构造），不要自行拼接 `k`。
- **CVE-2022-21449（Java SE / GraalVM ECDSA 校验缺陷）**：[NVD 记录](上游原文/nvd-cve-2022-21449.json) 原文列出受影响版本为 Oracle Java SE 17.0.2、18 与 Oracle GraalVM Enterprise Edition 21.3.1、22.0.0.2，CVSS 3.1 基础分 7.5（完整性影响）。该缺陷属于验证侧实现错误：当 `r`、`s` 均为 0 时部分实现未拒绝而直接接受签名，导致可伪造任意消息的 ECDSA 签名。修复口径是升级到已修补的 JDK/GraalVM 版本，并在自写校验逻辑中显式拒绝 `r = 0`、`s = 0`、非规范编码与不在 `[1, n-1]` 范围的标量；上游 JDK 源码未归档，本条按 NVD 来源报告与公开机制说明记录，版本细节写卡时以官方公告核对。

### 3.1 k 偏差的格归约边界与常见误用模式

- 设 `k_i` 的未知低位（或高位）比特数为 `b`，样本数 `m`，椭圆曲线标量域阶为 `n`。把 `s_i = k_i^{-1}(z_i + r_i·d) mod n` 改写为 `k_i - a_i·d ≡ u_i (mod n)`（其中 `a_i = r_i·s_i^{-1} mod n`，`u_i = z_i·s_i^{-1} mod n`），unknowns 为小整数 `k_i` 与标量 `d`，构成隐藏数问题。格构造中的检测界随 `m` 增长、`b` 减小而改善；当 `b` 接近 `log2(n)` 或样本不足时，格维度与运行时间迅速上升，**不能**仅凭「存在偏差」断言可立即恢复私钥。
- 常见误用模式（代码审计口径）：① 用 `time(NULL)`、`getpid()`、进程启动计数或固定种子初始化 `k`；② 用 `random()`、`Math.random()` 等非 CSPRNG 生成 `k`；③ 签名前对 `k` 做简单 `% n` 而未做拒绝采样；④ 多实例共享同一 HSM 槽位状态导致计数器回退；⑤ 为「提高性能」缓存 `k` 或复现测试向量后忘记切回随机源。
- RFC 6979 的局限：确定性 `k` 把安全性集中到私钥与哈希 HMAC 实现上；若同一私钥与同一消息被重复签名，输出完全相同（可用于检测意外重用，也要求上层协议不得以「签名不同」作为唯一新鲜性来源）。侧信道（时序/功耗/缓存）仍可能泄露 `x` 并由此复算全部 `k`。

## 4. 检测观测与核对清单

| 信号 | 日志/事件字段（按目标系统核对） | 误报边界 |
| --- | --- | --- |
| 同一密钥下 nonce 重复或计数器回退 | 应用加密审计日志的 `key_id`、`nonce`/`iv`、`timestamp`；容器重启/快照回滚事件 | 测试环境固定 nonce 向量、解密侧只读重放同一密文 |
| 同源大量 AEAD 认证失败 | TLS `bad_record_mac`、应用 `decrypt_error`/`tag_mismatch`、WAF 单会话高频微改密文 | 密钥轮换窗口、负载均衡节点密钥不一致、客户端损坏 |
| 同私钥 ECDSA 签名出现相同 `r` 或 `r=0/s=0` | 签名服务审计 `pubkey_id`、`r`、`s`、`msg_hash`；证书/令牌验签失败日志 | 同一消息确定性地重复签名（RFC 6979 预期行为）、不同私钥碰巧同 `r`（概率极低但需比对 `pubkey_id`） |
| 签名验收通过但标量非法 | 验签库错误码、JDK/GraalVM 版本清单、JWT/代码签名验签结果 | 旧版兼容模式或自研非标准签名格式需单独核对 |

- 修复优先级：先停写并轮换受影响密钥，再定位 nonce/k 生成源；仅「换哈希算法」不能修复 `H(secret ∥ msg)` 或 nonce 重用。
- 本地复现边界：只在回环或自编题目上用自有测试密钥验证 `C1 ⊕ C2 = P1 ⊕ P2` 与 `r1 = r2` 的推导；不向第三方部署发送微调密文或伪造签名。
- ATT&CK ID：写卡时核对（nonce/k 重用与签名校验缺陷属于密码学实现弱点，不对应固定 technique）。

核对清单：
- [ ] 已枚举同一 `key_id` 下所有 `(key, nonce)` 组合，包含重启/回滚后的计数器状态。
- [ ] 已确认 AEAD 解密为先验证标签后解密，失败路径统一清零；比较函数为常量时间。
- [ ] 已确认 ECDSA `k` 来自 CSPRNG 并做范围拒绝采样，或采用 RFC 6979；实现拒绝 `r/s` 为 0 与越界。
- [ ] 已确认 `randombytes_buf_deterministic()` 未用作跨会话 nonce。
- [ ] 已核对依赖库版本是否覆盖 CVE-2022-21449 等已知验签缺陷；Oracle 原始 CPU 公告与修补版本号写卡时按官方公告复核。
- [ ] 已在多实例/容器重启路径上验证加密计数器不会回退到已用值。
- [ ] 已确认错误响应不区分「认证失败」与「解密失败」，且不输出部分明文。

## 5. 来源与许可

- **上游标准**：RFC 5116（McGrew，2008-01，`https://www.rfc-editor.org/rfc/rfc5116.html`）、RFC 6979（Pornin，2013-08，`https://www.rfc-editor.org/rfc/rfc6979.html`）、RFC 8439（Nir & Langley，2018-06，`https://www.rfc-editor.org/rfc/rfc8439.html`），取得时间 2026-12-24，库内 [rfc/](上游原文/rfc/)；IETF Trust 文档许可，仅短句摘录与章节定位。
- **上游源码**：`jedisct1/libsodium`，tag `1.0.23-RELEASE`，commit `b31e16007ab367999aa20228e6e47bb069dd0693`，取得时间 2026-12-24，许可 ISC（见 [LICENSE](上游原文/libsodium-1.0.23-RELEASE/LICENSE)），库内 [libsodium-1.0.23-RELEASE/](上游原文/libsodium-1.0.23-RELEASE/)，保留原许可与署名。
- **漏洞记录**：NVD `CVE-2022-21449`，`https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2022-21449`，取得时间 2026-12-24，库内 [nvd-cve-2022-21449.json](上游原文/nvd-cve-2022-21449.json)；NVD 公共数据。Oracle 原始 CPU 公告页面未归档，版本与影响以 NVD 记录为准，写卡时须以官方公告复核。
- **适用条件与证据状态**：证据状态 **`静态摘录`**；本文中文分析、表格与核对清单为本项目补写（MIT）。仅用于授权靶场、自有测试密钥与离线代码审记，不执行上游源码，不对真实第三方部署发起验证或攻击。
- **相关库内材料**：[长度扩展.md](长度扩展.md)、[RSA攻击族与TLS降级.md](RSA攻击族与TLS降级.md)、[密码学误用检测检查卡](../检查卡/密码学误用检测.md)、[libsodium 机制与源码拆解](../libsodium密码原语与误用边界/机制与源码拆解.md)。
