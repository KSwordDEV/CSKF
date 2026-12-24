# Padding Oracle 与 CBC 字节翻转：机制、源码核对与靶场边界

## 标题与范围

本文聚焦分组密码 CBC 模式下的两类密文操控问题：**Padding Oracle（填充预言）**与 **CBC 字节翻转（bit flipping）**，并把它们与 **Bleichenbacher 1998 RSA PKCS#1 v1.5 填充预言**做机制对照，核对 RFC 5246 §6.2.3.2 的线上格式要求、OpenSSL 1.1.1w 与 OpenSSL 3.6.5 的填充去除/错误返回源码路径，以及 `python-paddingoracle` 的黑盒交互契约。本文补充 [README.md](README.md) 第 1–2 节的机制层（对应 R-DEEP-133 对 R-CRY-02 的补充），Bleichenbacher 区间收缩细节与 TLS 降级部分交叉引用同目录 [RSA攻击族与TLS降级.md](RSA攻击族与TLS降级.md) §3，不重复展开。

证据状态：**静态摘录**。上游源码、RFC 文本与 CTF Wiki 页面已归档于 [上游原文/](上游原文/README.md) 并逐文件登记 SHA-256（见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)）。Vaudenay 2002 与 Bleichenbacher 1998 原论文受出版方版权保护、无开放重分发授权，未下载或归档 PDF，按书目信息与 RFC/源码交叉核对引用。本文未在真实第三方服务上执行任何探测，相关实验仅在 [代码卡/PaddingOracle复现与修复.md](代码卡/PaddingOracle复现与修复.md) 的回环与本地内存靶场中进行。

适用条件：仅限自建隔离靶场、CTF 本地题目或明确书面授权环境；禁止对公网第三方接口发起密文微调枚举。

## 1. RFC 5246 §6.2.3.2：TLS CBC 填充规则与告警要求

上游原文：[rfc/rfc5246.txt](上游原文/rfc/rfc5246.txt) 第 1223–1280 行（RFC 5246，TLS 1.2，2008-08，正文第 22–23 页）。

`GenericBlockCipher` 结构体定义（第 1235–1242 行）把 `content`、`MAC`、`padding` 与末尾单字节 `padding_length` 一起放入块密码加密区。关键条款逐条核对：

1. **IV 随机且不可预测**（第 1244–1253 行）：`The Initialization Vector (IV) SHOULD be chosen at random, and MUST be unpredictable`。TLS 1.0 及更早版本沿用前一记录的最后密文块（CBC residue）作 IV；TLS 1.1 起改为每条记录携带显式随机 IV，注释明确写明这是为了防止 `[CBCATT]`（即 TLS CBC IV 可预测/BEAST 类攻击，见第 1249–1251 行）。
2. **填充内容固定为长度值本身**（第 1263–1267 行）：`Each uint8 in the padding data vector MUST be filled with the padding length value.` 例如块长 16 字节、补 4 字节时，末尾为 `04 04 04 04`。
3. **接收方必须校验且必须发 `bad_record_mac`**（第 1267–1269 行）：`The receiver MUST check this padding and MUST use the bad_record_mac alert to indicate padding errors.` 这是协议层把「填充错误」与「MAC 错误」收敛到同一告警名的规范依据。
4. **`padding_length` 合法范围是 0..255**（第 1271–1278 行）：`Legal values range from zero to 255, inclusive. This length specifies the length of the padding field exclusive of the padding_length field itself.` 即填充总字节数为 `padding_length + 1`（1..256 字节，只要密文总长为块长整数倍）。**这与 PKCS#7 不同**：PKCS#7 填充长度严格为 `1..block_size`（AES 块为 16 字节时只能补 1..16 字节，填充字节值等于该长度）；CTF 与自写 Web 接口中常见的“PKCS#5 Padding”在 8 字节块与 PKCS#7 等价，搬到 AES（16 字节块）上通常实际指 PKCS#7（见 [padding.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding.md) 第 7–30 行）。SSLv3 只检查最后一个字节作为填充长度、不校验前面填充字节是否相等（OpenSSL 3.6.5 `tls_pad.c` 第 37–77 行的 `ssl3_cbc_remove_padding_and_mac` 对应 SSLv3 分支），这也是 SSL 3.0 填充校验更弱、POODLE 可利用的历史根源之一。

## 2. Vaudenay 2002：CBC Padding Oracle 原理与误差边界

书目引用（未归档 PDF，按公开书目信息核对）：Serge Vaudenay, *Security Flaws Induced by CBC Padding — Applications to SSL, IPSEC, WTLS...*, Advances in Cryptology — EUROCRYPT 2002, LNCS Vol. 2332, pp. 534–545, Springer, 2002。

### 2.1 数学推导与逐字节恢复

CBC 解密公式为 `P_i = D_k(C_i) ⊕ C_{i-1}`（首块 `C_0 = IV`，本地 [cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) 第 27–33 行）。设块大小为 `B`，固定目标密文块 `C`（即 CTF Wiki 中的 `Y`），攻击者自由构造前置块 `F` 提交 `F || C` 给解密预言机：

- 解密得到 `P' = D_k(C) ⊕ F`；当 `F` 的前 `B-p` 个字节保持特定已算出中间值、末 `p` 个字节满足 `P'[B-p..B] = 0x0p 0x0p ... 0x0p` 时，PKCS#7 去填充成功。
- 对第 `p` 个待恢复字节，枚举 `F'` 第 `B-p` 字节 `x`（0..255），当预言机返回“填充合法”时，由 `D_k(C)[B-p] = F'[B-p] ⊕ p` 得中间状态字节，再与原始前一块 `C_{prev}[B-p]` 异或即得明文 `P[B-p]`（推导过程对照 [padding-oracle-attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md) 第 30–49 行，其中第 40–43 行推导 `i` 与 `0x01` 的关系）。
- 一旦不需要密钥即可恢复 `D_k(C)` 的全部中间字节，攻击者还可**伪造加密**任意新明文块（已知目标块明文反推伪造前置块，见 `python-paddingoracle` 的 `encrypt` 方法，[paddingoracle.py](上游原文/python-paddingoracle/paddingoracle.py) 第 67–108 行）。

### 2.2 假阳性、重试与查询量上界

- **末字节假阳性**：枚举最后一字节（目标填充 `0x01`）时，如果原始密文本身或某个错误 `x` 恰好让最后 `k` 字节组成合法的 `0x0k...` 填充（例如 `0x02 0x02`），预言机也会返回成功。CTF Wiki 第 43 行提示只有满足特定字节关系才不报错、概率很小但非零；`python-paddingoracle` 用 `last_ok` 记录上一次成功候选并在失败后从上次位置继续尝试（[paddingoracle.py](上游原文/python-paddingoracle/paddingoracle.py) 第 183–188、200–208 行），再用 `max_retries`（默认 3，构造函数第 35 行）限制单字节重启次数，超过则抛 `RuntimeError`。
- **平均与最坏查询量**：单字节枚举平均约 128 次、最坏 256 次（`python-paddingoracle` 第 190 行 `for i in reversed(range(r))` 从 255 向下枚举）；16 字节块单块理论最坏约 `256 × 16 = 4096` 次查询，多块明文总查询量随块数线性增长。若每轮出现非 `BadPaddingException` 的其他异常（如超时、连接断开、500 页面结构异常），库在第 231–236 行直接记录日志并向上抛出，**不会把网络故障当作 oracle 信号继续推进**。

### 2.3 黑盒 oracle 的可区分信号（应用层与传输层）

`python-paddingoracle` 通过 `PaddingOracle` 基类（[paddingoracle.py](上游原文/python-paddingoracle/paddingoracle.py) 第 23–65 行）规定契约：子类重写 `oracle(self, data, **kwargs)`，当响应泄露“填充不正确”时**抛出 `BadPaddingException`**（第 15–20、45–58 行），填充正常则直接 `return`。因此“oracle 信号”不一定是显式字符串，可以是：

| 观测层 | “填充错误”信号（抛 `BadPaddingException`） | “填充正常/进入下一步”信号（不抛异常） | 常见误判来源 |
| --- | --- | --- | --- |
| HTTP 状态码 | 400/500 或特定业务错误码（如自定义 `code=1002`） | 200 或业务层“MAC 错误/参数格式错” | 负载均衡器统一把 5xx 改写成 502/503，导致所有失败同码 |
| HTTP 响应体/跳转 | 特定异常模板、固定错误文案、跳转到 `/error` | 正常业务页或统一的“MAC 验证失败”提示 | WAF 拦截页覆盖了真实响应，误判为正常解密 |
| 连接行为 | 立即 RST、提前 EOF、TLS fatal alert 20 | 正常关闭 `close_notify` 或继续读取后续记录 | 中间盒子对超长记录或含特定字节的包做统一丢弃 |
| 响应时延 | 填充错误早退 vs 继续执行 MAC/业务逻辑产生稳定时间差 | 延迟分布与正常路径重叠 | 网络抖动大时需多次采样统计；现代实现已做常量时间对齐 |

库中附带的 [utils.py](上游原文/python-paddingoracle/utils.py) 第 5–27 行展示了 .NET `ScriptResource.axd`/`WebResource.axd` 场景的 URL-safe Base64 解码与 MS10-070 密文块对齐检查——说明早期 ASP.NET 把解密异常映射为特定 HTTP 状态/错误页曾是现实攻击面。CVE-2010-3332（MS10-070）仅作历史机制背景引用，不针对任何现存服务测试。

## 3. Bleichenbacher 1998 与 Vaudenay 2002 的本质区别

书目引用（未归档 PDF）：Daniel Bleichenbacher, *Chosen Ciphertext Attacks Against Protocols Based on the RSA Encryption Standard PKCS #1*, Advances in Cryptology — CRYPTO 1998, LNCS Vol. 1462, pp. 1–12, Springer, 1998。

| 对比项 | Vaudenay 2002（CBC Padding Oracle） | Bleichenbacher 1998（RSA PKCS#1 v1.5 Oracle） |
| --- | --- | --- |
| 密码体制与运算 | 对称分组密码 CBC：`P = D_k(C) ⊕ C_prev` | 公钥 RSA 私钥运算：`m' = c'^d mod N` |
| 填充格式 | PKCS#7（或 TLS CBC 填充） | PKCS#1 v1.5 加密块 `0x00 || 0x02 || PS || 0x00 || M`，要求 `PS` 全为非零字节且长度 ≥8 |
| 密文修改代数 | 按位/按字节 XOR 前置块 `F`，直接控制 `P'` 指定字节 | 乘性盲化：选整数因子 `s`，构造 `c' = c · s^e mod N`，使解密结果变为 `m·s mod N`（`e` 为公开公钥指数） |
| 反馈所泄露的信息 | 单块中间状态 `D_k(C_i)` 的末若干字节取值（直接逐字节解出） | 仅泄露 `m·s mod N` 是否落在某个区间集合内（如 `[2B, 3B-1]`，`B=2^(8*(k-2))`），需维护并收缩区间 `M` |
| 输出产物 | 恢复原明文，或构造新明文的加密密文 | 恢复原 RSA 消息（如 48 字节 TLS 预主密钥），或构造有效 PKCS#1 v1.5 密文 |
| 典型历史载体 | TLS 1.0–1.2 CBC 套件、自写 AES-CBC token/cookie、ASP.NET 视图状态 | SSLv3/TLS 1.0–1.2 静态 RSA 密钥交换（ServerKeyExchange 中的 EncryptedPreMasterSecret） |

- **不要混用两类“填充错误”**：把 `python-paddingoracle` 指向一个 RSA PKCS#1 v1.5 解密接口不会按 CBC 逐字节规律解出明文；反过来，对 RSA 密文做逐字节翻转也不会产生 CBC 的链式解密关系。
- **TLS 1.3 根除了静态 RSA 密钥交换**：TLS 1.3（RFC 8446）握手密钥交换只保留 `(EC)DHE`（1.3 中加密扩展与密钥共享见归档 [rfc/rfc8446.html](上游原文/rfc/rfc8446.html)），证书 RSA 密钥仅用于签名（RSA-PSS），因此“被动截获 RSA 加密预主密钥再发盲化密文探测”的链路在纯 TLS 1.3 中不存在。ROBOT（2017/2018，利用 2013–2018 年间未修尽 Bleichenbacher 缓解的 TLS 栈）与区间收缩步骤详见本目录 [RSA攻击族与TLS降级.md](RSA攻击族与TLS降级.md) §3（第 29–37 行）。修复方向一致：**禁用 RSA 密钥传输与 PKCS#1 v1.5 加密填充，改用 ECDHE 前向保密；确需遗留 RSA 加密时改用 RSA-OAEP 并统一解密/填充错误处理（同时考虑 Manger 攻击对 OAEP 长度/首字节差异的约束，遗留系统优先升级协议而非自写补丁）。**

## 4. CBC 字节翻转（Bit Flipping）机制

上游依据：[cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) 第 54–69 行。

- 设已知第 `n+1` 块原明文为 `P_{n+1}`，而解密时 `P'_{n+1} = D_k(C_{n+1}) ⊕ C'_n`。攻击者把前一块密文（或首块对应的 IV）改为 `C'_n = C_n ⊕ P_{n+1} ⊕ A`（`A` 为期望写入的目标块明文，与 `P_{n+1}` 等长），则 `P'_{n+1} = P_{n+1} ⊕ P_{n+1} ⊕ A = A`。
- **上游文字勘误提示**：`cbc.md` 第 69 行公式写的是把 `C_n` 改为 `C_n xor P_{n+1} xor A`，但同一句末尾写“第 `n` 个明文块将会变成 `A`”；按第 60–61、65 行（`P_{n+1} = C_n xor f(C_{n+1})`），正确结果是被修改的下一块 **`P_{n+1}`** 变为 `A`，而**第 `n` 块明文 `P'_n = D_k(C'_n) ⊕ C_{n-1}` 会变成不可预测的乱码**。要改第 1 块明文则直接改 IV（前提是 IV 随密文一起提交且服务端接受外部 IV），且不牺牲前一块明文。
- **与 Padding Oracle 的关键差异**：字节翻转是**离线、零查询**的篡改操作，前提是攻击者已知（或猜出）原块明文（如 CTF 中固定的 `role=guest;...` 结构）且服务端无 MAC/签名校验；Padding Oracle 是**在线、多查询**的密钥无关恢复/伪造，不需要预先知道目标块明文，但必须有可区分的填充合法性反馈。若服务端先验 MAC（Encrypt-then-MAC 或 AEAD），两类攻击在密文被改动的瞬间都会因认证失败而被拒绝（见 [cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) 第 40–47 行错误传播性质与本文 §7）。

## 5. OpenSSL 1.1.1w 与 3.6.5 的响应差异与防侧信道源码对比

对比对象（均已按固定 tag 归档源码与 LICENSE，哈希见 `SHA256SUMS.txt`）：
- OpenSSL **1.1.1w**（tag `OpenSSL_1_1_1w`）：[ssl/record/ssl3_record.c](上游原文/openssl-1.1.1w/ssl/record/ssl3_record.c)、[ssl/s3_cbc.c](上游原文/openssl-1.1.1w/ssl/s3_cbc.c)。注意 OpenSSL 1.1.1w 许可证为 **OpenSSL License + SSLeay License 双许可**（非 Apache-2.0、非 MIT）。
- OpenSSL **3.6.5**（tag `openssl-3.6.5`，本卡取 3.6 系列较新补丁版核对，非早期 3.6.0）：[ssl/record/methods/tls_pad.c](上游原文/openssl-3.6.5/ssl/record/methods/tls_pad.c)、[ssl/record/methods/ssl3_meth.c](上游原文/openssl-3.6.5/ssl/record/methods/ssl3_meth.c)，许可 Apache-2.0。

| 对比维度 | OpenSSL 1.1.1w | OpenSSL 3.6.5 | 黑盒观测结论 |
| --- | --- | --- | --- |
| 记录入口与调用 | `ssl3_get_record` 调用 `enc` 并检查 `enc_err`：`ssl3_record.c` 第 529–536 行注释定义 `0` 公开无效、`1` 填充有效、`-1` 填充无效 | `ssl3_cipher`（`ssl3_meth.c` 第 89–94、95–198 行）：返回 `0` 表示公开无效/内部错误，`1` 表示成功或 Mac-then-encrypt 解密失败（MAC 已随机化） | 两者都要求上层统一把解密/填充/MAC 失败转成 TLS fatal `bad_record_mac` |
| 公开长度预检（可非恒定时间） | `tls1_cbc_remove_padding` 在 `ssl3_record.c` 第 1450–1464 行：`overhead + block_size > rec->length` 或 `overhead > rec->length` 时非恒定时间返回 `0`；显式 IV 跳过在同函数 1451–1461 行 | `tls_pad.c` `tls1_cbc_remove_padding_and_mac` 第 110–117 行：`if (overhead > *reclen) return 0;`；`ssl3_meth.c` 第 145–150 行：`l == 0 \|\| l % bs != 0` 公开无效返回 `0` | 记录长度不是块长整数倍或短于 `MAC+1` 属于**公开无效**，早退不泄露密文私有字节；1.1.1w 在 `enc_err==0` 分支报内部码 `SSL_R_BLOCK_CIPHER_PAD_IS_WRONG`（第 562–563 行） |
| 填充内容常量时间校验 | `ssl3_record.c` 第 1475–1506 行：`to_check = 256`（上限为记录长）循环用 `constant_time_ge_8_s` 生成掩码累积 `good`，最后 `constant_time_eq_s(0xff, ...)` 与 `constant_time_select_int_s(good, 1, -1)` | `tls_pad.c` 第 121–156 行：同样固定扫描最多 256 字节（`min(256, *reclen)`），`good` 掩码累积后 `*reclen -= good & (padding_length + 1)` | 不因解密出的 `padding_length` 大小而扫描不同字节数，也不提前 break，堵住填充校验分支时间差 |
| 填充失败后的 MAC 处理（差异最显著处） | `enc_err == -1` 时继续走 MAC 路径（第 591–638 行）：`ssl3_cbc_copy_mac` 常量时间从变化后的长度位置取 MAC（第 616 行），重算 MAC 后 `CRYPTO_memcmp`（第 633–635 行）把 `enc_err` 置 `-1`；`s3_cbc.c` 第 128 行起 `ssl3_cbc_digest_record`、第 402–445 行用 `index_a`/`index_b` 常量时间构造哈希块防 Lucky13 时序侧信道 | `tls_pad.c` 第 93–96 行注释：填充去除失败时**返回的 MAC 是随机数**；第 239–241 行用 `RAND_bytes_ex` 生成 `randmac`，第 288–291 行（宏开启分支）或第 304–306 行用 `constant_time_select_8(good & 0xff, real_mac, randmac[i])` 选择真实或随机 MAC | 3.6.5 填充坏时 MAC 必失败且不依赖记录中原始 MAC 位置；1.1.1w 用 `rec->length` 调整 + 常量时间摘要模拟失败路径，两者目的都是让后续 MAC 比较统一失败 |
| 线上告警与日志/错误码差异 | 线上 alert 统一为 `SSL_AD_BAD_RECORD_MAC`（20）：公开无效在 `ssl3_record.c` 第 562 行（`SSL_R_BLOCK_CIPHER_PAD_IS_WRONG`）；MAC/填充常量时间失败汇聚到第 641、676–677 行报 `SSL_R_DECRYPTION_FAILED_OR_BAD_RECORD_MAC`。第 669–675 行注释明确解释不发 `decryption_failed` 的原因：避免向攻击者泄露差异，“this might become visible to an attacker (e.g. via a logfile)” | `ssl3_meth.c` 第 89–91 行注释明确“`It is the responsibility of the caller to report a bad_record_mac`”：公开无效返回 `0` 由调用者发 `bad_record_mac`；第 180–183 行内部 `EVP_Cipher` 失败直接 `RLAYERfatal(..., SSL_AD_BAD_RECORD_MAC, ...)` | **线上网络包层面**：两个版本对远端攻击者暴露的都是 fatal alert 20（`bad_record_mac`），不应看到协议允许但易区分填充错误的 `decryption_failed`（alert 51）；**服务端本地 error log 层面**：1.1.1w 公开长度非法时本地错误码字符串可能是 `block cipher pad is wrong` 而非 `decryption failed or bad record mac`，说明本地日志可见而线上告警已归一 |
| ETM 与 Provider 分支差异 | `ssl3_record.c` 第 1151–1152 行 `!SSL_READ_ETM(s)` 才先做去填充；ETM 开启时走第 508–523 行先对密文算 MAC、`CRYPTO_memcmp` 不等直接 `bad_record_mac`，再解密 | `ssl3_meth.c` 第 125–135、155–177 行：`provided`（provider 实现的 AES 等）由 `EVP_CipherUpdate` 与 `OSSL_CIPHER_PARAM_TLS_MAC` 参数提取 MAC；非 provider 遗留分支才调用第 187–194 行 `ssl3_cbc_remove_padding_and_mac` | OpenSSL 3.x 默认 AES 走 provider（`provided=1`），大量逻辑下沉到 provider cipher；但对外契约仍是统一 `bad_record_mac`。研究 3.x 行为不能只读 `tls_pad.c` 而忽略 provider 路径 |

**对“OpenSSL 1.1.1/3.6 vs python-paddingoracle 响应差异”的正确理解**：
- `python-paddingoracle` 是**客户端/攻击侧框架**，`BadPaddingException` 不是 TLS 协议字段，而是测试者在自己的 `oracle()` 回调里根据 HTTP 状态码、页面内容或异常主动 `raise` 的语义标记（[paddingoracle.py](上游原文/python-paddingoracle/paddingoracle.py) 第 15–20、45–58 行）。库默认不内置针对 OpenSSL 套接字的 TLS 解析器；它的 `README.rst`（[上游 README](上游原文/python-paddingoracle/README.rst)）示例也是包装一个自定义黑盒函数。因此“响应差异”发生在**如何把服务端响应映射为 `BadPaddingException`**：若把 OpenSSL 服务返回的所有 TLS alert 20 都抛 `BadPaddingException`，能正确对应填充/MAC 失败；但若服务端开了 ETM（OpenSSL 1.1.1w 第 1151 行 `!SSL_READ_ETM(s)`）或已迁移到 TLS 1.3/AEAD，则密文微调几乎都直接触发 MAC/tag 失败且时延一致，padding oracle 模型不成立。
- **本地 Python 用例 vs 线上 OpenSSL 的差异**：本批代码卡中的“易受攻击服务”为了演示逐字节恢复，使用 PKCS#7（长度 1..16，末字节值必须等于填充字节数）并返回 HTTP 400（填充错）与 200（填充对/业务错分开）；OpenSSL TLS CBC 则允许 `padding_length = 0`（即 1 字节填充 `0x00`，合法情况更宽）且线上统一回 `bad_record_mac`（即使填充或 MAC 坏，远端只看到 alert 20）。若在 Python 实验里把 PKCS#7 检查写成“只要末字节 `1 <= n <= 16` 且末 `n` 字节相等”并额外区分“MAC 错（403）”，就人为保留了 Vaudenay 攻击依赖的填充信息差——这正是许多教学靶场和自写加密接口的真实漏洞形态。

## 6. 靶场复现边界与代码卡使用说明

配套代码卡：[代码卡/PaddingOracle复现与修复.md](代码卡/PaddingOracle复现与修复.md)。

- **网络隔离硬边界**：代码卡中的 HTTP 靶场服务端只允许绑定 `127.0.0.1`（代码内写死校验 `host == "127.0.0.1"`，即使传 `<LISTEN_HOST>` 占位值也拒绝非回环地址），默认端口示例使用高位私有测试端口 `<LOCAL_PORT>`（如 `18443`，明文 HTTP 用于演示应用层 oracle 响应差异，不冒充 TLS 记录层）。客户端只允许连接 `127.0.0.1`。
- **双模式自证**：
  - 离线内存模式（默认）：不创建任何 socket，直接在本进程内用 `cryptography`（本机核对版本 `46.0.7`，Python 3.12）做 AES-256-CBC + PKCS#7 加解密回调，测量恢复一段固定测试串所需的 oracle 调用次数；同时验证 Encrypt-then-MAC 与 AES-GCM 靶场拒绝全部篡改。
  - 回环 HTTP 模式（显式 `--serve` 或 `--http-test` 开启）：仅在 `127.0.0.1:<LOCAL_PORT>` 起线程内临时 HTTP 服务，展示“HTTP 400 填充错误 vs HTTP 200 解密成功”映射成 `BadPaddingException` 的完整链路，测完自动关闭监听器。
- **严禁事项**：不把代码卡客户端指向域名或公网/办公网 IP；不抓真实用户 cookie 去枚举；不把本地测试私钥或口令写进代码或日志。实验结束后删除临时进程与导出抓包文件，无需也不应修改系统 OpenSSL 配置或证书库。

## 7. 修复主张与工程核对

1. **首选迁移到 AEAD**：
   - TLS 场景：禁用 TLS 1.0/1.1 与 TLS 1.2 CBC 密码套件，仅启用 TLS 1.3 或 TLS 1.2 `ECDHE-ECDSA-AES128-GCM-SHA256` / `ECDHE-RSA-AES128-GCM-SHA256` / `TLS_CHACHA20_POLY1305_SHA256` 等 AEAD 套件（对照 OpenSSL 配置语法可参 [代码卡/混合套件配置.md](../后量子迁移/代码卡/混合套件配置.md)，但本主题只需标准 AEAD 套件名，无需后量子组）。TLS 1.3 本身只定义 AEAD（见归档 [rfc/rfc8446.html](上游原文/rfc/rfc8446.html)）。
   - 自写应用加密：改用 AES-GCM 或 ChaCha20-Poly1305（RFC 5116 AEAD 接口约束见本目录归档 [rfc/rfc5116.html](上游原文/rfc/rfc5116.html)，ChaCha20-Poly1305 见 [rfc/rfc8439.html](上游原文/rfc/rfc8439.html)），96 位随机 nonce 每次唯一、绝不复用密钥+nonce（nonce 重用后果见 [nonce重用与ECDSA偏差.md](nonce重用与ECDSA偏差.md)），并传入绑定上下文/用户 ID 的 `associated_data`（AAD）防止把 A 用户的密文搬到 B 用户会话重放。
2. **若因兼容遗留数据必须使用 CBC：Encrypt-then-MAC + 先验 MAC 后解密**：
   - 加密键 `K_enc` 与 MAC 键 `K_mac` 从主密钥经 HKDF（或独立随机生成）分离，严禁同一把密钥既做 AES 又做 HMAC。
   - MAC 覆盖 `版本 || 密文 || 上下文`（包含 IV），解密前先算 HMAC-SHA-256 并用 `hmac.compare_digest`（常量时间比较）比对，**验证失败立即返回统一错误，绝不去填充、绝不记录“填充错还是 MAC 错”**。若做“先解密后验 MAC”（MAC-then-Encrypt）而不做 OpenSSL 那种常量时间填充与哈希处理，即使返回码相同也会留下时序 oracle（Lucky13）。
3. **统一外部错误面（包括状态码、响应体长度、重定向、时延与日志对客户端可见部分）**：
   - 填充格式错误、MAC 错误、密文非块长整数倍、密钥未找到必须走**同一个失败出口**（例如统一 HTTP 400 固定 JSON `{"error":"invalid_token"}` 或固定长度错误页），不要一个返回 400、另一个返回 500 或 403。对照 RFC 5246 第 1267–1269 行 `bad_record_mac` 归一要求及 OpenSSL 1.1.1w `ssl3_record.c` 第 669–675 行“日志也可能泄露给攻击者”的注释。
   - **“隐藏错误码但仍保留时序差”不算修复完成**：应在修复后用统计方式抽查两类失败耗时分布（授权靶场中做粗粒度核对即可，证明无毫秒级以上明显差异；工程根因仍是先验 MAC/AEAD，而不是依赖 sleep 延迟掩盖）。
4. **CBC 字节翻转的独立防线**：即便不考虑 oracle，任何把解密后的 CBC 明文字段直接用于鉴权（`role`、`uid`、金额、有效期）的设计都必须先通过 AEAD/MAC 认证，并在应用侧按会话身份二次校验权限；客户端提交的明文长度与结构白名单校验只能作为辅助，不能替代 MAC。
5. **公钥加密侧（Bleichenbacher 面）**：停用 RSA PKCS#1 v1.5 加密与 TLS 静态 RSA 密钥交换，迁移至 TLS 1.3 ECDHE 或 RSA-OAEP（并防止 Manger 类首字节差异侧信道）；保留旧 RSA 解密接口做向后兼容时，必须与主握手/业务解密路径隔离并统一错误与计时。

## 8. 检测观测与核对清单

### 8.1 观测信号与日志字段

| 层面 | 信号特征 | 关键字段/命令（字段名随版本与产品而变，落地前核对） |
| --- | --- | --- |
| Web 访问日志（自写 CBC token 接口） | 同一来源 IP/会话在秒级到分钟级内提交大量等长请求，密文大部分前缀块完全相同、仅前置块 `F` 的末尾若干字节逐次递增变化（典型步长 `+1` 扫描 `0..255`） | `client_ip`、`uri`、`http_status`（大量 400 穿插少量 200，或特定比例 400/500）、`request_body` 或 query 中 token 参数的 Base64 长度恒定且相邻请求 Hamming 距离集中在 1–2 字节、`user_agent`、响应字节数 |
| TLS 服务端记录层 | 同一对端短时间大量连接握手后立即发送应用数据记录并收到 fatal alert 20；或服务端 error log 连续出现记录 MAC/解密失败 | `SSL_ERROR_SSL`、`SSL_get_error`、OpenSSL 错误栈中的 `bad_record_mac` / `SSL_R_DECRYPTION_FAILED_OR_BAD_RECORD_MAC`（十六进制原因码，与文本随版本变化）、源 IP/目标 SNI（自有服务器日志）；抓包侧可见 TLS Alert Level=2 (fatal)、Description=20 (`bad_record_mac`) |
| 应用审计日志 | 解密失败计数异常激增，但普通业务 5xx/超时比例并未同比例上升；或用户会话权限字段突变且伴随相邻字段乱码（字节翻转特征） | 自定义审计字段 `event_type=decrypt_fail`、`reason_class`（建议内部审计细分但对外响应统一）、`uid`/`session_id`、参数解密后 schema 校验失败原因 |
| 速率与自动化 | 单块恢复理论需数百至数千次查询，正常用户浏览器点击/正常 API 客户端远低于此速率；出现严格的单字节递增序列 | 网关/WAF 每分钟单 IP+URI 请求数、`p95` 请求间隔方差、相同密文后缀块重复出现率 |

### 8.2 误报边界（排查时优先排除的非攻击原因）

1. **密钥或 MAC 键轮换 / 多后端配置不一致**：负载均衡后部分节点仍是旧 `K_enc`/`K_mac`，导致合法客户端 token 间歇解密失败——特征是受影响 token 不变（重发同一密文结果随命中节点波动），而 Padding Oracle 攻击中攻击者持续改变密文且成功结果与特定字节候选相关。
2. **客户端编码/序列化缺陷**：URL 编码中 `+` 被改成空格、Base64 补 `=` 被截断、UTF-8 替换字符 U+FFFD 破坏原始密文字节、客户端升级改了 IV 拼接长度——会产生解密失败但**密文变化是整体或固定后缀损坏**，不是单字节递增微调。
3. **WAF / 反向代理统一拦截**：代理拦截异常字节后统一回 403/502，此时应用日志看不到失败而代理层计数暴增；需区分“到后端后的解密失败”与“边界拦截”。
4. **网络 MTU/分片与 TLS 记录截断**：在自建抓包中若只看到少量 `decode_error`（alert 50，对应长度不足公开无效）或连接超时，不等同于 `bad_record_mac` 枚举扫描。
5. **良性 CTF/安全测试与内部巡检**：授权渗透测试或安全团队使用 `python-paddingoracle` 会在很短时间内触发典型模式——用 CMDB/工单或授权测试源 IP 白名单标注（不写死白名单绕过告警，只做上下文富化）。

### 8.3 核对清单

- [ ] 所有自写加密接口已改用 AES-GCM/ChaCha20-Poly1305（nonce 唯一、AAD 绑定上下文）或经审计的 CBC Encrypt-then-MAC，且 MAC 在解密前用 `compare_digest` 验证。
- [ ] 加密密钥与 MAC 密钥分离；IV 来自 CSPRNG（CBC）或 96 位随机计数安全 nonce（GCM）。
- [ ] 填充失败、MAC 失败、长度非法对客户端返回完全相同的 HTTP 状态、body 字节模板与重定向目标，无多余自定义 header（如 `X-Error: pad`）。
- [ ] 服务器本地 error log 未把可区分的内部原因直接拼进 HTTP 响应体；内部审计日志与对外响应分离。
- [ ] TLS 配置已禁用 SSLv3/TLS 1.0/1.1，生产优先仅 TLS 1.3；TLS 1.2 仅保留 ECDHE+AEAD 套件，RSA PKCS#1 v1.5 密钥传输关闭。
- [ ] 检测规则按“同一来源 + 同一密文后缀块 + 前置块单字节递增序列 + 高请求速率”组合建模，不把单次解密失败直接判为攻击。
- [ ] 靶场复现绑定地址硬编码为 `127.0.0.1`，未对外部主机发起 oracle 查询；ATT&CK 映射写卡时核对（针对对外应用的利用场景通常先核对 `T1190` *Exploit Public-Facing Application*，密码侧信道本身不宜机械套用单一技术号）。

## 来源与许可

- **IETF RFC 5246 / RFC 8446 / RFC 5116 / RFC 8439**：`https://www.rfc-editor.org/rfc/rfc5246.txt` 等，归档位置 [上游原文/rfc/](上游原文/rfc/)；RFC 文档许可为 IETF Trust / RFC Editor 文档使用条款（引用时注明出处与版权段）；取得时间 `2026-12-24`。许可独立于本项目 MIT，按各自条款引用。
- **OpenSSL 1.1.1w**：`https://github.com/openssl/openssl`，tag `OpenSSL_1_1_1w`（注释标签对象 `529ba79d5b9cc7e7139c32819e995cb123ab6f93`），固定 commit `e04bd3433fd84e1861bf258ea37928d9845e6a86`，取得时间 `2026-12-24`，许可 **OpenSSL License + SSLeay License（双许可，非 MIT）**，LICENSE 见 [上游原文/openssl-1.1.1w/LICENSE](上游原文/openssl-1.1.1w/LICENSE)，**独立归档，不并入自写 MIT 内容**。
- **OpenSSL 3.6.5**：`https://github.com/openssl/openssl`，tag `openssl-3.6.5`（注释标签对象 `f93be98fe7c796e92fc999dd1a21a5212d4e4f8e`），固定 commit `c8bd5a57108599ac650bbae77fcabe3109dab2e8`，取得时间 `2026-12-24`，许可 Apache-2.0（[上游原文/openssl-3.6.5/LICENSE.txt](上游原文/openssl-3.6.5/LICENSE.txt)），**独立归档，不并入自写 MIT 内容**。注：本机 CLI 冒烟环境为 OpenSSL `3.6.3`，3.6.5 源码行为以归档静态源码为准，未把本机二进制行为冒充为 3.6.5 二进制实测。
- **python-paddingoracle**：GitHub `https://github.com/mwielgoszewski/python-paddingoracle`（PyPI 包名为 `paddingoracle`，归档对应仓库 HEAD，PyPI 发布版 `0.2.2`），固定 commit `0b6c100515c60e0236fa4c0fcc79ba47748cf857`，取得时间 `2026-12-24`，许可 **BSD 3-Clause**（`Copyright (c) 2015, Marcin Wielgoszewski`，见 [上游原文/python-paddingoracle/LICENSE](上游原文/python-paddingoracle/LICENSE)），**独立归档，不并入自写 MIT 内容**；本批未执行该第三方库代码。
- **CTF Wiki**：`https://github.com/ctf-wiki/ctf-wiki`，commit `197f49fafc7fc5b22b332f1bd1ce8e2dd27d4027`，取得时间 `2026-12-24`，CC BY-NC-SA 4.0（[LICENSE](上游原文/ctf-wiki/LICENSE)），**独立归档，不并入自写 MIT 内容**。引用文件：[padding-oracle-attack.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md)、[cbc.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md)、[padding.md](上游原文/ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding.md)。
- **论文引用（未归档原文 PDF）**：Serge Vaudenay, *Security Flaws Induced by CBC Padding — Applications to SSL, IPSEC, WTLS...*, EUROCRYPT 2002, LNCS 2332, pp. 534–545；Daniel Bleichenbacher, *Chosen Ciphertext Attacks Against Protocols Based on the RSA Encryption Standard PKCS #1*, CRYPTO 1998, LNCS 1462, pp. 1–12。未获取开放许可电子版，未伪造原文摘录，正文机制以 RFC 5246、OpenSSL 源码及 CTF Wiki 交叉核对。
- **自写内容与证据状态**：本文中文分析、对比表与检测清单由本项目补写，采用 **MIT** 许可；证据状态 **`静态摘录`**。实验代码的运行边界与本地离线核对结果详见配套代码卡第 4 节「来源与许可」。相关链接：[README.md](README.md)、[RSA攻击族与TLS降级.md](RSA攻击族与TLS降级.md)、[nonce重用与ECDSA偏差.md](nonce重用与ECDSA偏差.md)、[上游原文/README.md](上游原文/README.md)。
