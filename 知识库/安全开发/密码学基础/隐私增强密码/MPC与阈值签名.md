# MPC 与阈值签名：Shamir 门限、GG18/GG20、RFC 9591 FROST 与阈值 ECDSA

## 标题与范围

本文按「秘密分发 → 分布式签名 → 份额聚合与验证」链路拆解 Shamir 门限秘密共享、Feldman 可验证秘密共享（VSS）、阈值 ECDSA 的 GG18/GG20 路线与 RFC 9591 FROST 阈值 Schnorr 签名，给出机制前提、上游原文行号、证明者/签名者/协调者边界与检测核对清单。与同目录 [零知识证明机制.md](零知识证明机制.md) 互补，也与 [代码卡/FROST示例.md](代码卡/FROST示例.md) 的自有测试密钥示例直接对应。

证据状态：**静态摘录**。上游原文与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；未运行 FROST 参考实现，未做真实多方联调或网络延迟测试。

## 1. Shamir 门限与 Feldman VSS

上游依据：[RFC 9591 Appendix C.1](上游原文/rfc/rfc9591.html)、[C.2](上游原文/rfc/rfc9591.html)、[`frost-core/src/keys.rs`](上游原文/frost/frost-core/src/keys.rs)。

- [Appendix C.1](上游原文/rfc/rfc9591.html) 原文："a dealer distributes a secret Scalar s to n participants in such a way that any cooperating subset of at least MIN_PARTICIPANTS participants can recover the secret." 份额生成算法 `secret_share_shard(s, coefficients, MAX_PARTICIPANTS)` 把秘密 `s` 作为常数项，加入 `MIN_PARTICIPANTS - 1` 个随机系数构成 `t-1` 次多项式 `f`，对每个 `x_i = 1..n` 输出 `(x_i, f(x_i))`。任取 `t` 个点用拉格朗日插值恢复 `f(0) = s`；少于 `t` 个份额在均匀随机系数下不泄露关于 `s` 的信息。域为素数阶群 `G` 的标量域。
- [Appendix C.2](上游原文/rfc/rfc9591.html) 的 Feldman VSS 在 Shamir 之上增加多项式承诺：`vss_commit(coeffs)` 对每个系数输出群元素 `C_j = coeff_j·G`，各参与者用 `f(i)·G == Σ C_j·i^j` 验证自己收到的份额在同一多项式上，防止恶意 dealer 发放不一致份额。**Feldman VSS 是公开可验证但非零知识**：承诺泄露关于 `s` 的 `s·G`，因此只适合密钥本身可公开的场合；FROST  distributes key generation 阶段采用可验证秘密共享变体并强调份额保密。
- 份额恢复等式：给定 `t` 个不同点 `(x_i, y_i)`，`s = f(0) = Σ_{i∈S} y_i · λ_i`，其中 `λ_i = Π_{j∈S, j≠i} x_j/(x_j - x_i) mod n`。[`frost-core/src/keys.rs`](上游原文/frost/frost-core/src/keys.rs) 与 [round2.rs L162-163](上游原文/frost/frost-core/src/round2.rs) 的 `derive_interpolating_value()` 正是对该系数的实现。
- Feldman 校验等式：`VSS` 承诺 `C_j = a_j·G`（`j = 0..t-1`），参与者 `i` 校验 `y_i·G == Σ_{j=0}^{t-1} C_j·i^j`；此处 `C_0 = s·G` 公开，因此 Feldman VSS 不适合需要隐藏 `s·G` 的场景，若要零知识验证份额一致性需改用 Pedersen VSS（本仓库未归档对应实现）。
- 工程边界：可信 dealer 模式存在单点密钥托管风险；生产应采用分布式密钥生成（DKG），且份额须加密存储、按身份绑定 `x_i`，禁止复用同一 `x_i` 与多项式。

## 2. FROST（RFC 9591）：两轮阈值 Schnorr

上游依据：[RFC 9591 §5.1/§5.2](上游原文/rfc/rfc9591.html)、[`frost-core/src/round1.rs`](上游原文/frost/frost-core/src/round1.rs)、[`round2.rs`](上游原文/frost/frost-core/src/round2.rs)、[`signature.rs`](上游原文/frost/frost-core/src/signature.rs)、[`keys.rs`](上游原文/frost/frost-core/src/keys.rs)。

- **角色与前提**：`MAX_PARTICIPANTS = n`、`MIN_PARTICIPANTS = t`；协调者（Coordinator）收集承诺并分发待签消息，签名者各持 `sk_i` 与两枚随机数（hiding nonce、binding nonce）。协调者不持有任何私钥份额，但必须诚实地按标识符升序分发同一份 `commitment_list`；[§5.2](上游原文/rfc/rfc9591.html) 规定每个签名者 MUST 在 `commitment_list` 中反序列化全部群元素、确认自身标识符与承诺存在，失败则中止。
- **Round 1（承诺）**：[round1.rs L40-56](上游原文/frost/frost-core/src/round1.rs) 的 `Nonce::new()` 注释对应 "An implementation of nonce_generate(secret) from the spec"，用新鲜随机字节与份额派生两枚 nonce；每个签名者公布 `(hiding_nonce_commitment_i, binding_nonce_commitment_i)`。同一 `(nonce, message)` 绝不可复用，否则可像普通 Schnorr 一样由两份签名解出 `sk_i`。
- **Round 2（签名份额）**：[§5.2](上游原文/rfc/rfc9591.html) 给出签名份额计算：
  - `binding_factor_list = compute_binding_factors(group_public_key, commitment_list, msg)`；以公钥、全部承诺与消息绑定每个签名者的绑定因子，抵抗选取消息/承诺的协作攻击。
  - `group_commitment = compute_group_commitment(commitment_list, binding_factor_list)`，`challenge = compute_challenge(group_commitment, group_public_key, msg)`。
  - `lambda_i = derive_interpolating_value(participant_list, identifier)`（拉格朗日系数）。
  - `sig_share = hiding_nonce + binding_nonce * binding_factor + lambda_i * sk_i * challenge`。[round2.rs L99-108](上游原文/frost/frost-core/src/round2.rs) 的 `compute_signature_share()` 与 [L150-165](上游原文/frost/frost-core/src/round2.rs) 的调用链逐项对应；[round2.rs L59-74](上游原文/frost/frost-core/src/round2.rs) 给出用 `verifying_share` 验证单份签名份额的等式 `z_i·G == R_i + (verifying_share * challenge * lambda_i)`。
- **聚合与验证**：[signature.rs](上游原文/frost/frost-core/src/signature.rs) 将至少 `t` 份有效签名份额相加得 `(R, z)`，按标准 Schnorr 等式 `z·G == R + challenge·Y` 验证（FROST(Ed25519, SHA-512) 等套件使用 RFC 8032 编码与对应哈希）。协调者应逐份验份额以定位恶意签名者，再聚合；失败时中止而不泄露份额。

### 2.1 两轮消息流与失败分支

| 阶段 | 发起方 → 接收方 | 数据 | 失败分支 |
| --- | --- | --- | --- |
| Round 1 | 签名者 → 协调者 | `(i, D_i, E_i)` 两组群元素承诺 | 承诺反序列化失败、单位元、标识符重复 → 中止 |
| Round 2 分发 | 协调者 → 签名者 | `msg` 与按标识符升序的 `commitment_list` | 缺少自身承诺/标识符、反序列化失败 → 签名者 MUST 中止（RFC 9591 §5.2） |
| Round 2 响应 | 签名者 → 协调者 | `z_i` 签名份额（绝不发送 `d_i`、`e_i`、`sk_i`） | 份额验证 `z_i·G != D_i + rho_i·E_i + lambda_i·V_i·c` → 定位并排除该参与者 |
| 聚合 | 协调者 → 验证方 | `(R, z)` 与公开 `Y`、`msg` | `z·G != R + c·Y` 或挑战重算不一致 → 拒绝签名 |

协调者只做编排，不持有份额；若协调者恶意篡改 `commitment_list` 顺序或替换某参与者承诺，绑定因子 `rho_i` 与挑战 `c` 会改变，逐份份额验证或最终聚合验签将失败。

## 3. GG18 / GG20 与阈值 ECDSA

- 目标与难点：ECDSA 签名方程 `s = k^{-1}(z + r·d)` 中 `k` 与 `d` 都以乘积形式出现，无法像 Schnorr 那样线性拆分。GG18（Gennaro & Goldfeder，2018）与 GG20（2020）通过多方乘法（MtA，Multiplicative-to-Additive）把 `k·d` 拆为各方加法份额，配合 Paillier 同态加密、Range Proof 与零知识证明保证各方份额一致且不泄露 `d` 或 `k`。
- 轮次与识别：GG18 为多轮交互协议并需预处理（生成 Paillier 密钥与乘法三元组）；GG20 在可识别中止（identifiable abort）与门限结构上改进，能在协议失败时定位作恶方。相较 FROST 的两轮（加预处理承诺），阈值 ECDSA 通信与计算开销更高、实现面更大，历史上多处漏洞来自 MtA 范围证明或 Paillier 参数校验不足。
- 边界：本仓库未归档 GG18/GG20 论文原文或参考实现源码；上述机制按公开协议描述作**文档核对**性说明，写卡实现前须以论文与经审计库版本逐条核对，不得据本文自行拼装生产阈值 ECDSA。
- **选型对照**：需要兼容现有 ECDSA 地址/证书时选阈值 ECDSA（GG18/GG20 类）；可自建 Schnorr/Ed25519 验证器时优先 RFC 9591 FROST（规范明确、两轮、份额验证简单）。两者都要求份额保密、nonce 唯一性与身份绑定。

| 维度 | FROST（RFC 9591） | GG18 / GG20（阈值 ECDSA） |
| --- | --- | --- |
| 底层签名 | Schnorr（Ed25519、ristretto255、P-256 等套件） | ECDSA（secp256k1、P-256 等） |
| 交互结构 | 两轮 + 承诺分发，无 Paillier | 多轮 + 预处理（Paillier 密钥与 MtA 三元组） |
| 正确性检查 | 份额级验证等式简单，易定位恶意参与者 | 依赖范围证明、MtA 与 ZK 校验，实现面大 |
| 兼容性与风险 | 需验证侧支持 Schnorr；规范与测试向量明确 | 兼容既有 ECDSA 地址/证书；历史实现漏洞多，需经审计库 |
| 本仓库证据 | 已归档 RFC 9591 与 `ZcashFoundation/frost` 源码 | 论文与实现未归档，仅公开协议描述核对 |

## 4. 检测观测与核对清单

| 环节 | 信号 | 日志/事件字段（按目标系统核对） | 误报边界 |
| --- | --- | --- | --- |
| 密钥份额 | 同一 `key_id` 下出现相同参与者标识符 `x_i`、份额数量异常或 DKG 承诺校验失败 | KMS/HSM 审计 `key_id`、`participant_id`、`vss_check`、`dkg_round` | 测试重建与密钥轮换期间重复 ID 需按环境区分 |
| Round 1 承诺 | 同一 `(participant_id, signing_session)` 重复发布承诺或 nonce 复用 | 签名协调服务 `session_id`、`commitment_digest`、`nonce_reuse` | 网络重传同一承诺属于幂等重试，需比对字节与时间戳 |
| Round 2 份额 | 单份 `signature_share` 校验失败、聚合后 Schnorr 等式不成立 | 协调服务 `share_verify_result`、`abort_reason`、`participant_id` | 某节点离线导致的超时与恶意份额需分别记录，不能一概视为攻击 |
| 政策与权限 | 实际参与签名人数低于 `t`、或签名请求未绑定待签消息哈希 | 审批日志 `threshold`、`quorum`、`message_hash`、`policy_id` | 应急恢复流程须单独留痕，不得绕过门限 |

- 实现边界：示例只用自有测试密钥与文档网段/回环；生产应对份额存储、HSM/TEE 边界与审批策略做独立审计。
- ATT&CK ID：写卡时核对（阈值签名实现弱点不对应固定 ATT&CK technique；若涉及密钥材料窃取可按具体行为核对 T1552/T1555 等条目）。

核对清单：
- [ ] 已确认 `t`/`n` 门限、参与者标识符唯一性与 DKG/VSS 承诺校验。
- [ ] 已确认每轮签名使用新鲜 hiding/binding nonce，且协调者校验 `commitment_list` 完整性。
- [ ] 已确认聚合前逐份验证 `signature_share`，失败时中止并记录作恶标识符。
- [ ] 已确认待签消息与域分隔被纳入绑定因子与挑战哈希，防止跨会话重放。
- [ ] 已区分 FROST 与阈值 ECDSA 的兼容性与审计要求，未将 GG18/GG20 细节当作已归档原文引用。

## 5. 来源与许可

- **上游标准**：RFC 9591（Connolly et al.，2024-09，`https://www.rfc-editor.org/rfc/rfc9591.html`），取得时间 2026-12-24，库内 [rfc9591.html](上游原文/rfc/rfc9591.html)；IETF Trust 文档许可，仅 §5.2 与 Appendix C.1/C.2 短句与伪代码定位。
- **上游源码**：`ZcashFoundation/frost`，commit `0966bd1529aa062ad3b621af99e277f976b1c0f0`，取得时间 2026-12-24，许可 MIT OR Apache-2.0（见 [LICENCE](上游原文/frost/LICENCE)、[LICENCE.MIT](上游原文/frost/LICENCE.MIT)、[LICENSE.Apache-2.0](上游原文/frost/LICENSE.Apache-2.0)），库内 [frost/](上游原文/frost/)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **适用条件与证据状态**：证据状态 **`静态摘录`**；本文中文机制说明、对照表与核对清单为本项目补写（MIT）。GG18/GG20 论文与实现未归档，相关段落为公开协议文档的核对性说明（写卡时须以论文原文复核），未执行任何多方协议或密码运算。
- **相关库内材料**：[零知识证明机制.md](零知识证明机制.md)、[代码卡/FROST示例.md](代码卡/FROST示例.md)、[密码学基础/README.md](../README.md)、[libsodium 机制与源码拆解](../libsodium密码原语与误用边界/机制与源码拆解.md)。
