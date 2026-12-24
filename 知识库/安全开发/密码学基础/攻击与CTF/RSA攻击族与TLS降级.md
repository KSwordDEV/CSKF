# RSA 攻击族与 TLS 降级：Coppersmith、Wiener、小指数、Bleichenbacher 与 RFC 8446 防护

## 标题与范围

本文把 RSA 常见数学攻击（Coppersmith 小根、Wiener 小私钥指数、共模与小公钥指数、Bleichenbacher PKCS#1 v1.5 填充预言与签名伪造）与 TLS 1.3 降级防护放在同一核对链路中，说明各自成立前提、上游原文中的具体条款与行号、修复口径、CTF 复现边界及检测观测。供短上下文模型按题型或协议字段查资料并给出出处。

证据状态：**静态摘录**。上游原文与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；未运行任何 CTF 脚本、未搭建 padding oracle、未对真实 TLS 服务发起握手探测。

## 1. Coppersmith 与广播/线性填充/高位已知攻击

上游依据：[CTF Wiki `rsa_coppersmith_attack.md` L1-40](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_coppersmith_attack.md) 及同文件 L41-67、L158-180、L332-380。

- [L5-17](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_coppersmith_attack.md) 摘录："假设模数为 N，N 具有一个因子 b≥N^β, 0<β≤1；多项式 F 的次数为 δ。那么该方法可以在 O(cδ^5 log^9(N)) 的复杂度内找到该多项式所有的根 x0，这里我们要求 |x0|<cN^(β²/δ)。" 构造方法是用 LLL 格基规约把模多项式 `f` 转成系数更小、整数域上同根的 `g`，再用整数域求根（Berlekamp–Zassenhaus）得到原模根；[L38](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_coppersmith_attack.md) 明确限制："由于 Coppersmith 根的约束，在 RSA 中的应用时，往往只适用于 e 较小的情况。"
- **Basic Broadcast Attack（L41-67）**：同一明文 `m`、同一小 `e`（如 `e=3`）向至少 `e` 个互素模数 `N_i` 加密，得 `c_i = m^e mod N_i`；用中国剩余定理合并出 `m^e mod ∏N_i`，若 `m^e < ∏N_i` 则直接整数开 `e` 次方恢复 `m`。
- **Related Message / Linear Padding（L158-180、L332-362）**：相关消息 `m2 = a·m1 + b` 可构造单变量多项式并求小根；`short-pad attack` 需要已知明文高位或低位中足够多的固定填充字节，未知部分长度需满足 `N^(β²/δ)` 界。
- **Known High Bits / Factoring with High Bits Known（L363-380）**：已知 `p` 的高位或 `p+q` 的近似值时，构造 `f(x) = (p_high·2^k + x)` 之类单变量多项式，在 `|x| < N^(1/4)`（β=1/2, δ=1）量级下求小根分解 `N`。
- CTF 复现边界：仅使用题目给出的公钥/密文与自编 SageMath 脚本在隔离环境验算；参数不满足小根上界时格维度会迅速增大，不应把「跑不动」误判为算法无效。

## 2. 小公钥指数、共模与小私钥指数（Wiener）

上游依据：[`rsa_e_attack.md` L1-27](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_e_attack.md)、[`rsa_d_attack.md` L47-61](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_d_attack.md)、[`rsa_extending_wiener.md` L5-52](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_extending_wiener.md)、已有归档 [`rsa_module_attack.md`](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md)。

- **小 `e` 无填充加密**（[rsa_e_attack.md L5-25](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_e_attack.md)）：上游给出条件 "e 特别小，比如 e 为 3"，原理为 `m^3 = c + k·N`，从小到大枚举 `k` 并开三次根直到得整数。若 `m^e` 未超过 `N`，甚至可直接开整数次根。存在 OAEP 等随机填充时该推导不成立。
- **共模与模不互素**（[rsa_module_attack.md L487-565](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md)）：同一 `N` 下 `gcd(e1,e2)=1` 且加密同一未填充明文 `m`，用扩展欧几里得 `r·e1 + s·e2 = 1` 得 `m = c1^r · c2^s mod N`；两把不同公钥若 `gcd(N1,N2)=g>1`，`g` 即为公共素因子。根因是密钥生成随机源差或复用模数。
- **Wiener 攻击**（[rsa_d_attack.md L47-57](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_d_attack.md)）：上游条件为 "在 d 比较小（d<1/3·N^(1/4)）时，攻击者可以使用 Wiener's Attack 来获得私钥"，利用 `e·d - k·φ(N) = 1` 对 `e/N` 的连分数展开逼近恢复 `d`。[rsa_extending_wiener.md L5-52](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_extending_wiener.md) 讨论维纳方法局限与郭氏扩展，覆盖稍大 `d` 或多小解密指数的情形。
- **Wiener 连分数推导要点**：由 `e·d - k·φ(N) = 1` 与 `φ(N) = N - p - q + 1` 可得 `|e/N - k/d| ≈ |k(p+q-1)|/(N·d) < 1/(2d²)`（当 `d < N^(1/4)/3` 时成立），因此 `k/d` 是 `e/N` 连分数展开的一个渐近分数。逐项检查渐近分数 `(k, d)`：若 `φ(N) = (e·d - 1)/k` 为整数且由 `x² - (N - φ(N) + 1)x + N = 0` 能解出整数 `p, q`，即恢复私钥。扩展 Wiener 方法通过检查更多连分数候选或多元格覆盖略大的 `d`。
- 修复：`e` 选 65537 并使用 OAEP（加密）/PSS（签名）；私钥 `d` 不小、CRT 参数与私钥用 CSPRNG 生成；禁止同模多用户、批量生成时做共享素因子检测；不要把裸 RSA（textbook RSA）用于真实数据。

## 3. Bleichenbacher、PKCS#1 v1.5 与 RSA-PSS

上游依据：[`rsa_pkcs_attack.md`](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_pkcs_attack.md)、[`rsa_complex.md` L78-98](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_complex.md)。

- [rsa_pkcs_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_pkcs_attack.md) 全文仅 7 行，列出 "PKCS 1.5 标准中可以伪造 RSA 签名" 并标注「待补充」，**上游未提供 Bleichenbacher 完整推导**，本文不作越界摘抄。[rsa_complex.md L78-98](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_complex.md) 的 RSA parity oracle 则给出另一类选择密文侧信道：服务端泄露 `c·2^e mod N` 解密后的奇偶性，可对半收缩明文区间。
- **Bleichenbacher '98（解密预言）**：TLS RSA key exchange 中服务端对预主密钥的 PKCS#1 v1.5 填充 `0x00 0x02 || PS(≥8 非零字节) || 0x00` 校验若返回可区分错误，攻击者用盲化因子 `s` 构造 `c' = c·s^e mod N` 逐轮缩小明文所在区间，最终恢复预主密钥。前提：可提交大量变体密文、服务端对填充合法/非法有可区分响应、使用 PKCS#1 v1.5 加密且为静态 RSA 密钥交换。
- **Bleichenbacher 签名伪造（'06 变体）**：当验签实现对 ASN.1 DigestInfo 前缀与填充尾部检查不严（如允许尾随垃圾字节、未校验 `0x00 0x01 || 0xFF... || 0x00` 长度），可对 `e=3` 构造立方根形式的伪造签名。前提是验证侧实现有缺陷，而非 PKCS#1 v1.5 标准本身可无条件伪造。
- **RSA-PSS**：基于随机盐与 MGF1 的 probabilistic 签名，带严格盐长与尾字节 `0xbc` 检查，消除确定性填充带来的伪造面；握手侧改用 ECDHE/DHE 前向保密后，静态 RSA 密钥交换的 Bleichenbacher 土壤随之消失。
- **Bleichenbacher 区间收缩步骤（机制核对）**：设已知密文 `c = m^e mod N`，初始区间 `M = [0, N)`。对每个盲化因子 `s`，构造 `c' = c·s^e mod N` 提交给填充预言；若返回「填充合法」，则 `m·s mod N` 落在 `B = [2^(8(k-2)), 2^(8(k-1)))` 区间内，交集 `M ∩ [B/s, (2B)/s)` 使候选区间收缩；若非法则排除对应区间。反复调整 `s` 直到区间长度为 1，即得明文 `m`。若服务端把填充错误与 MAC 错误统一为同一告警且响应无时序差异，预言消失。
- **RSA-PSS 参数核对**：PSS 编码在消息摘要前拼接固定长度随机盐，经 MGF1 生成掩码后输出 `EM = maskedDB || H || 0xbc`；验签须固定盐长（`sLen`，可为哈希长度）与 MGF1 哈希算法，并严格检查末字节 `0xbc`、掩码重算与盐长一致。允许 `sLen = 0` 或忽略尾字节的实现会重新引入确定性填充的伪造面；写卡时以 RFC 8017 §8.1/§9.1.1 核对具体参数。
- 复现边界：只在自建回环服务上用自有 2048-bit 测试密钥模拟统一/区分错误；不对任何真实 TLS 端点做预言探测。

## 4. TLS 1.3 降级防护：RFC 8446 §4.1.3 与 §4.2.1

上游依据：[RFC 8446 §4.1.3](上游原文/rfc/rfc8446.html)、[RFC 8446 §4.2.1](上游原文/rfc/rfc8446.html)。

- §4.1.3 原文："TLS 1.3 servers which negotiate TLS 1.2 or below in response to a ClientHello MUST set the last 8 bytes of their Random value specially in their ServerHello." 具体哨兵值：协商 TLS 1.2 时为 `44 4F 57 4E 47 52 44 01`（ASCII `DOWNGRD\x01`）；协商 TLS 1.1 或以下时为 `44 4F 57 4E 47 52 44 00`。客户端收到指示 TLS 1.2 或以下的 ServerHello 时 MUST 检查末 8 字节不等于这两个值，命中则必须以 `illegal_parameter` 告警中止握手。
- 防护范围限制（§4.1.3）："It does not provide downgrade protection when static RSA is used." 因为 TLS 1.2 的 ServerKeyExchange 对两个 random 值签名可提供绑定，而静态 RSA 密钥交换没有该签名消息，主动攻击者可篡改 random；这解释了为何现代配置必须同时禁用静态 RSA 套件、启用 (EC)DHE。
- §4.2.1 规定 `supported_versions` 扩展：ClientHello 中 MUST 携带所有愿意协商的 TLS 版本（本规范至少 `0x0304`）；ServerHello 中携带 `selected_version`。存在该扩展时，服务端 MUST NOT 使用 `ClientHello.legacy_version` 做版本决策，只能从扩展列表选择；若扩展缺失，兼容 TLS 1.2 的服务端按 RFC 5246 协商 TLS 1.2 或以下，也可直接中止。客户端与服务端双向检查 `supported_versions` + Finished 交换 + 降级哨兵构成三层防护。
- 握手字段核对顺序：① ClientHello 的 `supported_versions` 是否包含 `0x0304` 与允许的旧版本；② ServerHello 的 `supported_versions.selected_version` 是否与 `legacy_version` 一致（TLS 1.3 中 `legacy_version` 固定 `0x0303`）；③ 若协商低于 TLS 1.3，检查 ServerHello.random 末 8 字节是否命中 `DOWNGRD` 哨兵；④ 密钥交换是否使用 (EC)DHE 而非静态 RSA，使 ServerKeyExchange 对 random 的签名提供绑定；⑤ Finished 消息的 transcript 哈希是否覆盖上述全部字段。

## 5. 检测观测与核对清单

| 信号 | 日志/事件字段（按目标系统核对） | 误报边界 |
| --- | --- | --- |
| 同一 `pubkey_id` 下大量 RSA 解密/填充错误伴随微调密文 | TLS 握手日志 `cipher_suite`、`alert`、`key_exchange`；应用 `decrypt_error` 计数 | 证书轮换窗口、客户端旧库不兼容、负载均衡密钥不一致 |
| 证书/公钥资产中出现同模或共享素因子 | 资产清点导出的 `modulus`、`e`、主体与签发者 | 测试自签证书复用同一密钥属于预期，需确认跨主体 |
| `ServerHello.random` 末 8 字节命中 `DOWNGRD` 哨兵且协商低于 TLS 1.3 | 被动 TLS 元数据日志的 `server_random`、`negotiated_version`、`sni`（仅作诊断字段） | 中间盒/老化客户端主动要求降级且两端均支持旧版，仍属策略风险而非必然入侵 |
| ClientHello 缺失 `supported_versions` 或出现 TLS 1.0/1.1/静态 RSA 套件 | 握手采集 `client_versions`、`cipher_suites`、`server_selected` | 内部遗留设备白名单需单独登记 |

- 修复核对顺序：禁用静态 RSA 与 TLS < 1.2；优先 TLS 1.3；RSASignature 使用 PSS，RSA 加密使用 OAEP；密钥生成检查 `gcd(N1,N2)=1` 与足够大的 `d`。
- 与既有检查卡联动：先用 [密码学误用检测检查卡](../检查卡/密码学误用检测.md) 离线检查实现层误用，再用 [命令卡/OpenSSL非对称.md](../命令卡/OpenSSL非对称.md) 核对公钥参数（模数长度、`e`、共享素因子），最后用 [命令卡/TLS配置检查.md](../命令卡/TLS配置检查.md) 核对协商版本与套件；三处均只读，不向第三方发起主动探测。
- ATT&CK ID：写卡时核对（RSA 数学弱点与 TLS 降级属协议/实现缺陷，具体 technique 依检测场景核对）。

核对清单：
- [ ] 已确认所有 RSA 加密使用 OAEP、签名使用 PSS，无裸 RSA 与 PKCS#1 v1.5 解密预言。
- [ ] 已确认 TLS 配置禁用静态 RSA 密钥交换与旧版本，客户端检查 `DOWNGRD` 哨兵。
- [ ] 已确认密钥生成使用 CSPRNG 且对全部公钥做共享模数/公因子巡检。
- [ ] CTF 复现仅用题目参数与自有测试密钥，未对第三方端点发起探测。
- [ ] 已核对客户端在协商低于 TLS 1.3 时检查 `DOWNGRD` 哨兵并以 `illegal_parameter` 中止。
- [ ] 已核对 RSA 密钥生成未出现共享素因子，且私钥 `d` 不满足 Wiener 小指数条件。

## 6. 来源与许可

- **上游项目**：`ctf-wiki/ctf-wiki`，commit `197f49fafc7fc5b22b332f1bd1ce8e2dd27d4027`，取得时间 2026-12-24，库内 [上游原文/ctf-wiki/](上游原文/ctf-wiki/)；许可 CC BY-NC-SA 4.0（[LICENSE](上游原文/ctf-wiki/LICENSE)），**独立归档，不并入自写 MIT 内容**。引用 [rsa_coppersmith_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_coppersmith_attack.md)、[rsa_e_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_e_attack.md)、[rsa_d_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_d_attack.md)、[rsa_extending_wiener.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/d_attacks/rsa_extending_wiener.md)、[rsa_pkcs_attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_pkcs_attack.md)、[rsa_complex.md](上游原文/ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_complex.md)。
- **上游标准**：RFC 8446（Rescorla，2018-08，`https://www.rfc-editor.org/rfc/rfc8446.html`），取得时间 2026-12-24，库内 [rfc8446.html](上游原文/rfc/rfc8446.html)；IETF Trust 文档许可，仅 §4.1.3/§4.2.1 短句摘录与条款定位。
- **适用条件与证据状态**：证据状态 **`静态摘录`**；本文中文机制说明、检测表与核对清单为本项目补写（MIT）。上游 CTF Wiki 的 Bleichenbacher 条目为「待补充」缺口，相关机制按公开标准与来源报告说明，写卡时须以 RFC 8017 与论文原文核对。
- **相关库内材料**：[nonce重用与ECDSA偏差.md](nonce重用与ECDSA偏差.md)、[长度扩展.md](长度扩展.md)、[命令卡/OpenSSL非对称.md](../命令卡/OpenSSL非对称.md)、[命令卡/TLS配置检查.md](../命令卡/TLS配置检查.md)。
