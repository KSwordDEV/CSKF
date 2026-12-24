# 密码学攻击与 CTF：填充 Oracle、CBC 翻转、长度扩展、弱随机与 RSA 共模

## 标题与范围

本文整理密码学 CTF 与授权靶场中最常复现的五类经典攻击：分组密码的 Padding Oracle、CBC 字节翻转（bit flipping）、Merkle–Damgård 哈希长度扩展、弱伪随机数生成器（LCG 等）与 RSA 共模/模不互素。目标是把「攻击成立需要哪些前提、逐字节如何推导、填充校验与 MAC 校验的差异、如何修复与检测」写成可核对材料，供短上下文模型按题查资料、给出出处。

证据状态：**静态摘录**。上游 CTF Wiki 中文版 6 个 Markdown 源文件与许可证已归档于 [上游原文/ctf-wiki/](上游原文/README.md)，固定提交与逐文件哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本文未运行任何 CTF 题目脚本或靶场服务，所有代码片段仅作本地实验与复现思路说明。上游采用 CC BY-NC-SA 4.0，**独立归档，不并入自写 MIT 内容**；本文中文分析由本项目补写，采用 MIT 许可。

适用条件：仅在自建隔离靶场、自编题目或明确授权的测试环境复现；不得对第三方在线服务发起 padding 探测、会话解密或 RSA 分解请求。

## 1. Padding Oracle Attack（PKCS#5/#7 + CBC）

上游依据：[padding-oracle-attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md) 第 5–18 行、[padding.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding.md) 第 7 行、[cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) 第 25–35、165 行。

### 成立前提

上游第 5–18 行列出四个条件：分组模式为 CBC、填充为 PKCS5（或 CBC 下常见 PKCS#7 按块长补 1–16 字节）、攻击者能截获密文、并且能与服务端交互获得「填充是否正确」的区分反馈（错误页、状态码、连接重置、响应时间差均可构成 oracle）。上游第 14–18 行给出效果：**不需要密钥与 IV 就能逐块解出任意密文**。

### 推导要点

- CBC 解密为 `P_i = D_k(C_i) ⊕ C_{i-1}`（首块 `C_0 = IV`，见 [cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) 第 25–33 行）。攻击者能改的是前一块 `C_{i-1}`，改 1 字节就会让 `P_i` 对应字节同时翻转同样值。
- 从最后一个字节开始，令已知篡改后目标填充为 `0x01`，枚举 `C'_{i-1}[n]` 使服务端返回「填充合法」，即得到 `D_k(C_i)[n] = C'_{i-1}[n] ⊕ 0x01`，再异或原 `C_{i-1}[n]` 得明文该字节（[padding-oracle-attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md) 第 44–47 行）。
- 依次构造 `0x02 0x02`、`0x03 0x03 0x03` … 直到整块；注意 PKCS#7 合法填充长度为 `1..block_size`，这是 oracle 可区分的关键。
- 若服务端在填充校验之后还要校验 MAC/签名且错误反馈统一，标准 Padding Oracle 往往失效；上游第 53 行提示真实题目常需要变形（截断、混合返回、多块联动等）。

### 本地复现环境与修复

- 复现：在回环上起自编服务，接收密文、解密、去掉 PKCS#7 填充，仅返回 `padding_ok / padding_bad`，只用于验证脚本逻辑；不要碰任何真实服务。
- 修复：改用 AEAD（AES-GCM、ChaCha20-Poly1305）并先验 MAC 再解密；必须用 CBC 时采用 Encrypt-then-MAC，且所有解密失败路径返回同一种错误、恒定时间比较 MAC。
- 检测观测：应用日志中同一来源短时间大量 `decrypt/padding/500/400` 交替；TLS 记录层若实现相关，表现为大量 `bad record mac` 或握手重试；WAF 对单连接重复提交微调密文的模式识别。误报边界：客户端库损坏、密钥轮换中旧密文、负载均衡后端密钥不一致也会产生统一解密失败，需结合密文变化率与单一来源判断。ATT&CK ID：写卡时核对（密码学实现弱点本身不属于典型 ATT&CK technique）。

## 2. CBC 字节翻转（Ciphertext Bit Flipping）

上游依据：[cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) 第 52–70 行。

- 性质：修改第 `n` 个密文块 `C_n` 会可控地改变第 `n+1` 个明文块，同时以不可预测方式破坏第 `n` 个明文块（解密结果随机化）。上游原文：`P_{n+1} = C_n xor f(C_{n+1})`，把 `C_n` 改为 `C_n xor P_{n+1} xor A` 即可让下一块明文变成 `A`（第 62–70 行）。
- 典型 CTF 场景：应用用 CBC 加密用户数据结构（如 `role=guest;uid=...`），攻击者能提交密文并让服务端解密使用；在不知道密钥的情况下把 `role=guest` 改为 `role=admin`，代价是前一块明文变成乱码。若前一块是无关字段（如注释、随机前缀、padding 区）即可利用。
- 前提：IV/前一块可控、应用解密后直接信任明文、且没有完整性保护（或 MAC 只覆盖部分字段）。
- 修复：对完整密文做 AEAD 或 MAC，禁止把未认证的 CBC 密文当作可信配置；服务端对解密后的敏感字段做二次授权校验，不以密文内容单独决定权限。
- 检测观测：同一会话密文提交后出现权限字段变化但其他字段乱码的异常请求；服务端记录解密后字段校验失败与权限提升事件。误报边界：正常 IV 轮换不应产生乱码明文；若出现需排查实现是否把 IV 拼接错。ATT&CK ID：写卡时核对。

## 3. 哈希长度扩展（Hash Length Extension）

上游依据：[attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/hash/attack.md) 第 18–56 行。

- 适用构造：`H(key ∥ message)`，`key` 前缀且长度可猜/可爆破；MD5、SHA-1、SHA-256 等基于 Merkle–Damgård 的哈希均受影响。
- 为何成立：这类哈希先按固定规则填充（追加 `0x80`、补零至 `len ≡ 448 mod 512`、再写 64 位原消息长度），再把最后的链接变量（链值）作为最终摘要输出。若已知 `H(key ∥ s)`，可把该摘要当作初始状态继续压缩 `padding(s) ∥ extra`，从而算出 `H(key ∥ s ∥ padding ∥ extra)`，全程无需知道 `key`（[attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/hash/attack.md) 第 23–56 行）。
- 前提：`key` 长度已知或可枚举；攻击者能控制追加到 `message` 末尾的内容；服务端把 `H(secret ∥ user_input)` 当认证 token 或签名。
- 工具链：`hashpump`、`hash_extender` 一类工具，参数为原摘要、原消息、`key` 长度与追加串；离线对自编码题验证。
- 修复：不要用 `H(secret ∥ data)` 做 MAC，改用 HMAC（`HMAC(K, m)`）或带密钥的 AEAD；在长度已知场景还可直接用 SHA-256 等仍受 MD 构造影响，所以换 HMAC 而不是简单换哈希算法。
- 检测观测：请求 token 中十六进制摘要长度固定但附带异常二进制/不可见填充字符、或校验接口对几乎相同前缀出现不同摘要通过；应用日志记录签名验证失败与异常 `User-Agent`/编码。误报边界：编码差异、代理对原始字节改写也会导致校验失败，需要看归一化前后字节。ATT&CK ID：写卡时核对。

## 4. 弱随机与可预测 PRNG

上游依据：[intro.md](上游原文/ctf-wiki/docs/zh/docs/crypto/streamcipher/prng/intro.md) 第 5–46 行。

- 概念：PRNG 由种子确定全部序列；上游第 17–25 行把随机数分为弱伪随机（随机性有、不可预测性/不可重现性无）、强伪随机（随机性+不可预测性）、真随机三类，密码学应使用强伪随机。第 35–46 行列出 LCG、Mersenne Twister、xorshift、LFSR 等常见发生器。
- 典型突破口：
  - **时间种子**：`srand(time(NULL))`/`random.seed(int(time()))` 在同秒启动时种子空间极小，可离线枚举复现。
  - **LCG**：`X_{n+1} = (a X_n + c) mod m`，已知连续输出或高位泄漏时可解模线性方程恢复 `a, c, m`，进而预测下一个值（详见上游 `streamcipher/lcg/challenge.md`，未归档，方法以数学推导为准）。
  - **Mersenne Twister**：状态可被 624 个 32 位输出恢复，Python `random` 默认 MT19937 适合 CTF 预测题，但不可用于密码学令牌。
  - **重复 IV/nonce**：CBC 随机 IV 缺失、CTR/流密码 nonce 复用会导致密钥流复用，异或两份密文即可消去密钥流。
- 修复：令牌、IV、nonce、密钥一律使用操作系统 CSPRNG（`secrets`、`getrandom(2)`、`BCryptGenRandom`），禁止以时间戳/进程号/固定种子生成安全值；每个加密会话使用唯一 nonce。
- 检测观测：同一服务多实例/多进程在相近时间生成完全相同的 token、验证码或 IV；会话 ID 呈递增或线性模式；审计日志中同一毫秒内相同随机值。误报边界：测试环境固定种子便于复现属于预期，不应按生产事件处理。ATT&CK ID：写卡时核对。

## 5. RSA 共模攻击与模不互素

上游依据：[rsa_module_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md) 第 487–565 行。

- **共模攻击**：两个用户使用相同模数 `N`、不同公钥指数 `e1, e2`（通常互素），加密同一明文 `m` 得 `c1 = m^e1 mod N`、`c2 = m^e2 mod N`。用扩展欧几里得求 `r e1 + s e2 = 1`，则 `c1^r * c2^s mod N = m`（`s` 为负时在模 `N` 下求逆）。上游第 542–565 行给出完整公式与 CTF 示例。前提：`gcd(e1, e2) = 1`、同一 `N`、同一明文直接 RSA 加密（未加随机填充）。
- **模不互素**：两把不同 RSA 公钥若 `gcd(N1, N2) = g > 1`，则 `g` 即为其中一个大素数因子，可分别分解两把公钥；上游第 487–493 行给出原理。触发原因多为批量生成密钥时随机数质量差或共享素数。
- 修复：密钥生成使用 CSPRNG，避免批量脚本共享素数；RSA 加密使用 OAEP 填充，签名使用 PSS；不同用户/服务不得复用同一模数；生产密钥定期做共享素数检测。
- 检测观测：资产清点中发现多个 TLS 证书/SSH 主机密钥/代码签名密钥模数相同或存在共同因子；证书透明度日志中同一 `n` 出现在不同主体。误报边界：测试自签证书复用密钥不是攻击证据；需确认跨主体使用。ATT&CK ID：写卡时核对。

## 6. 填充与 MAC 校验差异、修复顺序

| 机制 | 校验对象 | 先做/后做 | 典型结果 |
| --- | --- | --- | --- |
| PKCS#7 去填充（CBC 解密后） | 末尾字节结构 | 解密后立即 | 错误可泄露 `padding_ok`，形成 Padding Oracle |
| Encrypt-then-MAC | 密文完整字节 | 先验 MAC 再解密 | MAC 失败统一拒绝，不泄露填充信息 |
| MAC-then-Encrypt | 明文 | 先 MAC 再加密 | 历史协议多采用，错误侧信道与填充组合仍有风险，现代设计不推荐 |
| AEAD（GCM/ChaCha20-Poly1305） | 密文 + AAD | 解密同时验 tag | 任一字节篡改/错误 nonce 统一认证失败 |

修复核对顺序：① 是否自行实现 CBC + PKCS#7 并返回区分性错误 → 换 AEAD 或 Encrypt-then-MAC；② 是否用 `H(secret∥msg)` 当 MAC → 换 HMAC；③ 随机源是否来自 CSPRNG；④ 是否存在共享 RSA 模数或固定种子；⑤ 错误响应是否统一、比较是否恒定时间。检测侧不要把单次 TLS/应用解密失败当攻击，重点看**同源高频微调密文**、**权限字段异常的已解密请求**、**成对公钥共享素因子**三类组合信号。

## 7. 核对清单

- [ ] Padding Oracle 前提逐项确认：CBC 模式、PKCS#7 填充、错误可区分、密文可截获；修复时确认改用 AEAD 或先验 MAC。
- [ ] CBC 翻转利用只改相邻块；确认修复方案不是「隐藏错误页」而是完整密文认证 + 解密后二次授权。
- [ ] 长度扩展：确认认证结构是否为 `H(key ∥ msg)`；若是改用 HMAC；注意 key 长度未知时需先枚举。
- [ ] 弱随机：检查 IV/nonce/token 是否来自 CSPRNG 且每会话唯一；禁止时间戳种子进入生产安全值。
- [ ] RSA：检查 `gcd(N1, N2)` 是否大于 1、是否存在同模多公钥；确认使用 OAEP/PSS 且随机源可靠。
- [ ] 本地复现仅在回环/自编题目，不向公网服务或真实证书体系发送探测。

## b41 批次新增专题

- [nonce重用与ECDSA偏差.md](nonce重用与ECDSA偏差.md)：AEAD/流密码 nonce 唯一性、libsodium 1.0.23 常量时间与失败清零、RFC 6979 确定性 k 与 CVE-2022-21449。
- [长度扩展.md](长度扩展.md)：Merkle–Damgård 续算、密钥长度枚举、RFC 2104 HMAC 修复与检测边界。
- [RSA攻击族与TLS降级.md](RSA攻击族与TLS降级.md)：Coppersmith、Wiener、共模/小指数、Bleichenbacher 与 RFC 8446 §4.1.3/§4.2.1 降级防护。

## 8. 来源与许可

- **上游项目**：`ctf-wiki/ctf-wiki`（`https://github.com/ctf-wiki/ctf-wiki`），固定提交 `197f49fafc7fc5b22b332f1bd1ce8e2dd27d4027`，提交时间 `2026-12-07T18:42:20+11:00`，取得时间 2026-12-24；库内路径 [上游原文/ctf-wiki/](上游原文/ctf-wiki/)。
- **许可**：上游为 CC BY-NC-SA 4.0（见 [上游原文/ctf-wiki/LICENSE](上游原文/ctf-wiki/LICENSE)），非 MIT、含非商业与相同方式共享条款，**独立归档，不并入自写 MIT 内容**；本文仅短句摘录与行号定位，中文分析与核对表由本项目补写，采用 MIT。
- **引用依据**：[padding-oracle-attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md)、[cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md)、[padding.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding.md)、[rsa_module_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md)、[attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/hash/attack.md)、[intro.md](上游原文/ctf-wiki/docs/zh/docs/crypto/streamcipher/prng/intro.md)。
- **相关库内材料**：[密码学基础/README.md](../README.md)、[libsodium密码原语与误用边界/README.md](../libsodium密码原语与误用边界/README.md)、[口令攻击与凭据复用](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/README.md)、[JWT安全集成](../../../Web安全/JWT安全集成/README.md)。
- **适用条件与证据状态**：证据状态 **`静态摘录`**；未运行题目脚本、未搭建 padding oracle 服务、未实测检测规则；ATT&CK ID 与日志字段名按目标传感器核对。

## b40 批次新增专题与代码卡（R-DEEP-133）

- [PaddingOracle与CBC翻转.md](PaddingOracle与CBC翻转.md)：RFC 5246 §6.2.3.2 填充与 `bad_record_mac` 规范、Vaudenay 2002 CBC 预言与 Bleichenbacher 1998 RSA PKCS#1 v1.5 预言机制对照、CBC 字节翻转（含上游 `cbc.md` 下标笔误勘误）、OpenSSL 1.1.1w 与 3.6.5 填充/MAC 响应路径对比、`python-paddingoracle` 契约及检测误报边界（R-DEEP-133，补充本文第 1–2 节机制层）。
- [代码卡/PaddingOracle复现与修复.md](代码卡/PaddingOracle复现与修复.md)（[代码卡目录说明](代码卡/README.md)）：仅在本地内存与 `127.0.0.1` 回环运行的 Python 代码卡，对比易受攻击 CBC、Encrypt-then-MAC 与 AES-GCM 的恢复阻断效果。
