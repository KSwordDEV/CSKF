# FHE 与匿名凭证（R-DEEP-139）

本专题补隐私计算与可验证凭证方向的机制空白，覆盖两条相邻链路：一是全同态加密（BFV/CKKS/TFHE，重点固定到 Zama TFHE-rs 1.x 的编程自举实现），二是匿名凭证与选择性披露（Idemix/CL 签名、W3C Verifiable Credentials 数据模型、ISO/IEC 18013-5 mdoc）。目的不是讲 API 教程，而是把「密码学假设 → 参数与密钥 → 运算/证明流程 → 可观测的误用与验证失败」拆开，并逐点指向上游固定版本文件与条款。

证据状态：**文档核对**。本文对照固定提交的源码、头文件、常量、许可文本与公开标准页面核对字段、行号与术语；未安装、编译或运行 TFHE-rs、AnonCreds、CL 签名库或任何验证程序，未生成或使用任何真实凭证、密钥与密文，未访问付费标准正文。BFV/CKKS 与 ISO/IEC 18013-5 的实现/标准原文未归档，仅作公开资料轮廓对照。

## 1. 范围与边界

- **同态加密**：BFV、CKKS、TFHE 三种方案的明文/密文结构、噪声增长与自举差异；TFHE-rs `1.9.0`（`tfhe-rs-1.9.0` 标签）的 High-Level API、短整数参数、LWE keyswitch 与编程自举（PBS）。BGV 仅作为对照提及，不归档实现。
- **匿名凭证**：Idemix 与 Camenisch–Lysyanskaya（CL）签名的盲签发、零知识证明与撤销累加器思路；固定到 `anoncreds-clsignatures-rs` 提交 `b8d583d297a38da2aadb95f8277a87d3db997024` 的常量、Issuer/Prover/Verifier 入口。
- **可验证凭证与选择性披露**：W3C Verifiable Credentials Data Model v2.0 的核心数据模型、零知识证明章与隐私章节；ISO/IEC 18013-5 mdoc/mDL 的 CBOR/COSE 选择性披露轮廓（标准原文未取得）。
- **不在范围**：具体业务身份系统的部署、真实驾驶证/证件数据、真实签发密钥；不提供任何绕过验证或伪造凭证的步骤。

## 2. 机制与材料拆解

### 2.1 BFV / CKKS / TFHE 对照

| 方案 | 明文代数结构 | 典型困难问题 | 乘法/深度处理 | 适用场景 | 本文材料 |
| --- | --- | --- | --- | --- | --- |
| BFV | 模多项式环上的整数（模 \(t\)） | RLWE | 噪声随乘法增长，靠 rescale/模切换控制；无自举时深度受限 | 精确整数/定点批量运算 | 公开文献归纳，未归档源码 |
| CKKS | 近似实数/复数（scale） | RLWE | 噪声与近似误差混合，需要 rescale 与 bootstrapping 维持精度 | 近似浮点、统计与机器学习推理 | 公开文献归纳，未归档源码 |
| TFHE | 按位/小整数（Torus 上 LWE） | LWE/RLWE 混合 | 每次布尔门/小整数运算后可由 PBS 刷新噪声，支持任意深度 | 布尔电路、小整数比较与查找表 | 固定到 TFHE-rs 1.9.0 源码 |

三者都可归到「LWE/RLWE + 模切换/自举」家族，但参数维度、密文膨胀与单次运算开销差异巨大；不要把不同方案的性能数字或安全级别直接互换，也不要把玩具参数当作生产安全参数。

### 2.2 TFHE-rs 1.9.0：参数、密钥与编程自举

固定版本：`zama-ai/tfhe-rs` 标签 `tfhe-rs-1.9.0`，解引用提交 `fe726d77f93046365c021f8259f1410cb293ae89`（2026-12-17，提交主题 `feat: add backward compatibility for the oprf (#4389)`）；根 `LICENSE` 为 BSD 3-Clause Clear License（2026 ZAMA）。归档文件见 [上游原文/tfhe-rs-1.9.0/](上游原文/tfhe-rs-1.9.0/LICENSE)。

1. **High-Level API 与全局 ServerKey**：[`tfhe/src/high_level_api/mod.rs`](上游原文/tfhe-rs-1.9.0/tfhe/src/high_level_api/mod.rs) 第 45–54 行导出 `FheInt`、`FheUint`、`FheUintId`、`ClientKey`、`ServerKey`、`CompactPublicKey`、`KeySwitchingKey` 与 `generate_keys`；第 73–75 行列出 `FheUint4` 到 `FheUint2048` 的定宽类型。[`global_state.rs`](上游原文/tfhe-rs-1.9.0/tfhe/src/high_level_api/global_state.rs) 第 33–70 行的文档示例给出 `let (client_key, server_key) = generate_keys(config); tfhe::set_server_key(server_key);`，并用线程局部 `INTERNAL_KEYS` 保存服务端密钥；这说明服务端运算依赖全局状态，换密钥或并发线程时要显式设置/隔离，不能把不同密钥上下文的结果混用。
2. **短整数参数语义**：[`tfhe/src/shortint/parameters/mod.rs`](上游原文/tfhe-rs-1.9.0/tfhe/src/shortint/parameters/mod.rs) 第 110–170 行定义 `MessageModulus` 与 `CarryModulus`：消息模数必须为不小于 2 的 2 的幂（第 132–135 行拒绝其他取值），总明文模数为二者乘积；`CiphertextModulus` 在本层复用 `CoreCiphertextModulus<u64>`。[`commons/parameters.rs`](上游原文/tfhe-rs-1.9.0/tfhe/src/core_crypto/commons/parameters.rs) 第 1–120 行则把 `PlaintextCount`、`LweCiphertextCount`、`LweSize`、`GlweCiphertextCount` 等包装成新类型，减少「维度/数量传反」这类误用。
3. **LWE Keyswitch**：[`tfhe/src/core_crypto/algorithms/lwe_keyswitch.rs`](上游原文/tfhe-rs-1.9.0/tfhe/src/core_crypto/algorithms/lwe_keyswitch.rs) 第 1–20 行说明把 LWE 密文从一个 LWE 密钥切换到另一个密钥，按密文模数自动分派到 native-mod 兼容或 other-mod 路径；第 26–45 行示例使用 `input_lwe_dimension = LweDimension(742)`、`output_lwe_dimension = LweDimension(2048)`、`DecompositionBaseLog(3)`、`DecompositionLevelCount(5)`，并明确声明这些是「toy example parameters，不保证安全或正确」。这说明 base log 与 level count 直接决定分解噪声与密钥大小，不能从示例值照搬到生产。
4. **可编程自举（PBS）**：[`lwe_programmable_bootstrapping/mod.rs`](上游原文/tfhe-rs-1.9.0/tfhe/src/core_crypto/algorithms/lwe_programmable_bootstrapping/mod.rs) 第 23–70 行的 `generate_programmable_bootstrap_glwe_lut` 把查找表编码进 GLWE 累加器：`box_size = polynomial_size / message_modulus`（第 42 行），把前半 box 的系数取负以满足 negacyclicity，再按 `rotate_left(half_box_size)` 旋转累加器（第 58、69–70 行）。这条「LUT 编码 → 盲旋转取反/旋转 → 样本抽取 → keyswitch」链就是 TFHE 在每次小整数运算后刷新噪声、支持任意深度布尔/比较运算的核心；具体盲旋转实现按 FFT/NTT/Karatsuba 等后端拆在 `lwe_programmable_bootstrapping/` 其他未归档文件中。
5. **安全边界**：本批只归档高层参数/入口/自举/keyswitch 片段，未归档完整测试向量、FFT/NTT 后端、GPU 后端与噪声估计工具，因此不能据此断言某组参数的安全位、吞吐或正确性；生产选型必须回到上游 `docs` 与标准安全参数表并实测。

### 2.3 匿名凭证：Idemix 与 CL 签名

固定版本：`hyperledger/anoncreds-clsignatures-rs` 提交 `b8d583d297a38da2aadb95f8277a87d3db997024`（2026-10-09，主题 `Bump actions/checkout`），许可 Apache-2.0；归档见 [上游原文/anoncreds-clsignatures-rs-b8d583d/](上游原文/anoncreds-clsignatures-rs-b8d583d/LICENSE)。上游 README 明确该库实现 CL 签名（Camenisch–Lysyanskaya 2001/2003/2004），提供两类协议：签发者与持有者之间的盲签发协议，以及持有者证明「我持有某签名且只披露消息子集」的零知识证明；它是 AnonCreds v1.0 的密码学基础。

- **群与配对**：[`src/amcl.rs`](上游原文/anoncreds-clsignatures-rs-b8d583d/src/amcl.rs) 第 1–8 行基于 AMCL 的 BN254（`bn254::big/ecp/ecp2/pair::{ate, ate2, fexp, g1mul, g2mul, gtpow}`），说明 CL 证明依赖双线性配对与群阶运算，而不是简单哈希签名。
- **位宽常量**：[`src/constants.rs`](上游原文/anoncreds-clsignatures-rs-b8d583d/src/constants.rs) 第 5–18 行给出 `LARGE_LINK_SECRET = 256`、`LARGE_E_START = 596`、`LARGE_E_END_RANGE = 119`、`LARGE_PRIME = 1024`、`LARGE_VPRIME = 2128`、`LARGE_VPRIME_PRIME = 2724`、`LARGE_MVECT = 592`、`LARGE_ETILDE = 456`、`LARGE_VTILDE = 3060`、`LARGE_UTILDE = 592`、`LARGE_MTILDE = 593`、`LARGE_M2TILDE = 2432`、`LARGE_VPRIME_TILDE = 673`、`LARGE_RTILDE = 672`。这些量级对应 CL 中随机化签名、消息映射与零知识响应（`*tilde`）的掩码范围；改动属性数量或声明位宽会改变证明大小与统计零知识参数，不能随意裁剪。
- **签发/撤销接口**：[`src/issuer.rs`](上游原文/anoncreds-clsignatures-rs-b8d583d/src/issuer.rs) 提供 `sign_credential`（第 263 行）、`sign_credential_with_revoc`（第 401 行）、`revoke_credential`（第 542 行）、`unrevoke_credential`（第 642 行）、`update_revocation_registry`（第 745 行）等；撤销采用累加器与 tails 文件（`revocation_tails_generator` 第 173 行），撤销状态更新与 witness 同步是验证失败的高发点。
- **持有者盲签发与证明**：[`src/prover.rs`](上游原文/anoncreds-clsignatures-rs-b8d583d/src/prover.rs) 提供 `new_link_secret`（第 25 行）、`blind_credential_secrets`（第 68 行）、`process_credential_signature`（第 205 行）、`new_proof_builder`（第 288 行）、`add_sub_proof_request`（第 903 行）、`finalize`（第 1063 行）；`link_secret` 把同一持有者的多次出示关联起来，出示证明时只披露被请求的属性与谓词。
- **验证器**：[`src/verifier.rs`](上游原文/anoncreds-clsignatures-rs-b8d583d/src/verifier.rs) 提供 `new_proof_verifier`（第 47 行）、`add_common_attribute`（第 72 行）、`add_sub_proof_request`（第 117 行）、`verify`（第 231 行）；验证需要校验 nonce、 issuer 公钥、schema/credential definition、出示的属性子集与撤销证明。
- **Idemix 对照**：Idemix 同样建立在 CL 类盲签名与零知识证明之上，强调多伪名（pseudonym）不可关联与凭证出示；本批未归档 IBM Idemix 源码，本文只按公开论文描述其与 CL/AnonCreds 的共同点与区别（Idemix 的伪名派生、发行者公钥结构由具体实现定义），写卡或实现前需另找固定版本源码核对。

### 2.4 W3C VC 选择性与 ISO/IEC 18013-5 mdoc

- **W3C VC Data Model v2.0**：来自 <https://www.w3.org/TR/vc-data-model-2.0/>（2026-12-24 取得，归档 [上游原文/W3C/vc-data-model-2.0.html](上游原文/W3C/vc-data-model-2.0.html)）。目录第 3 章定义 Claims/Credentials/Presentations，第 4.8 节定义 `credentialSubject`，第 4.13 节定义 `verifiable presentation`，第 5.7 节为 Zero-Knowledge Proofs，第 8.9 节为数据最小化原则（The Principle of Data Minimization）。VC 数据模型本身定义声明结构与验证语义，选择性披露的具体密码学机制由独立的安全机制规范给出（页面引用了 `vc-di-bbs` 等）；不要把「VC 支持选择性披露」理解为数据模型自带某种匿名签名。
- **ISO/IEC 18013-5 mdoc**：标准规定 mDL（移动驾驶证）等 mdoc 的 CBOR 编码、`IssuerSigned`/`DeviceSigned`、COSE 签名、设备与读卡器通过 QR/NFC/BLE 的 device engagement 与 `mdl-presentation` 选择性披露数据元素（`issuerSignedItem` 加盐哈希后可单独披露）。本批未取得标准全文（付费标准），以上仅为公开资料轮廓，不复述具体条款号、对象字段名或测试向量；引用条款前必须另行核对标准原文。
- **共同误用边界**：选择性披露不自动等于不可关联；签发 batch、link secret、设备标识、呈现 nonce 与传输元数据都可能成为关联点；撤销检查要防止「旧状态列表回放」与「未同步 witness」。

## 3. 检测观测与核对清单

以下条目是写检测规则/评估清单时的观测方向，未本机运行，ATT&CK 技术 ID 在写卡时核对。

- **客户端/服务端主机观测**：TFHE-rs 的 `ClientKey`/`ServerKey` 序列化文件创建与读取、`set_server_key` 并发上下文、PBS 运算的高 CPU/内存占用与长耗时；日志字段可记录进程、密钥文件路径哈希、任务 ID、并发线程数，不记录密钥与明文。
- **AnonCreds/CL 验证观测**：`verify` 失败（ProofRejected、CredentialRevoked、InvalidUserRevocId、Schema/ credential definition 不匹配）、presentation nonce 复用或过期、同一 link secret 在可关联出示中的活动、撤销状态列表时间戳倒退。日志字段可记 `issuer_id`、`schema_id`、`cred_def_id`、`nonce_hash`、`revocation_epoch`、`proof_type`；误报边界包括合法批量验证重试、时钟偏差导致的撤销状态过期、同一持有者授权的多次出示。
- **W3C VC/mdoc 验证观测**：`credentialSubject` 披露字段最小化检查、签名/cose 验证失败、`validUntil`/`validFrom` 越界、状态列表（BitstringStatusList/CRL 类）陈旧或不可达、presentation 绑定 nonce/域缺失。日志只记凭证类型、issuer、验证结果与披露字段名，不落明文个人信息。
- **核对清单**：
  1. 固定版本是否与归档提交/标签一致，`上游原文/SHA256SUMS.txt` 是否通过校验。
  2. 是否把玩具参数/TFHE-rs 示例值误当生产安全参数。
  3. `MessageModulus` 是否为 2 的幂，`CarryModulus` 与消息位宽是否匹配。
  4. ServerKey 是否在同线程/同上下文使用，是否存在跨密钥混用。
  5. CL 证明是否校验 nonce、属性子集、撤销状态与 issuer 公钥；link secret 是否按隐私策略使用。
  6. VC 选择性披露是否只包含必要字段，是否核对安全机制规范而非仅信数据模型字段。
  7. mdoc 标准原文是否可取得并核对条款后再落地实现或规则。
  8. 所有检测数据是否脱敏，未把凭证/密钥/属性值写入日志或仓库。

### 3.1 术语与缩写在本文中的含义

- **LWE / RLWE**：Learning With Errors 及其环上版本，是 BFV/CKKS/TFHE 共用的困难假设。
- **PBS（Programmable Bootstrapping）**：TFHE 在盲旋转过程中同时对查找表求值并刷新噪声的自举方式；本文特指 TFHE-rs 的 `lwe_programmable_bootstrapping` 路径。
- **GLWE / GGSW / LWE**：TFHE 的三类密文/密钥容器；`commons/parameters.rs` 用新类型区分密文数量与维度。
- **CL 签名**：Camenisch–Lysyanskaya 签名，支持盲签发与零知识持有证明；AnonCreds/Idemix 类匿名凭证的核心构件。
- **Link Secret**：持有者持有的秘密，用于把同一人的多次凭证出示关联起来；`prover.rs` 的 `new_link_secret`/`link_secret` 对应此概念。
- **mdoc / mDL**：ISO/IEC 18013-5 的移动文档与移动驾驶证格式，基于 CBOR/COSE 做选择性披露。
- **选择性披露**：只向验证方揭示所需声明/数据元素，同时证明其余部分仍由签发者签名；安全保证取决于底层密码学机制与防关联设计。

## 4. 来源与许可

- 上游 1：<https://github.com/zama-ai/tfhe-rs>，标签 `tfhe-rs-1.9.0`（解引用提交 `fe726d77f93046365c021f8259f1410cb293ae89`，提交时间 2026-12-17），取得 2026-12-24；许可 BSD 3-Clause Clear License（保留根 `LICENSE`）；**独立归档，不并入自写 MIT 内容**。
- 上游 2：<https://github.com/hyperledger/anoncreds-clsignatures-rs>，提交 `b8d583d297a38da2aadb95f8277a87d3db997024`（2026-10-09），取得 2026-12-24；许可 Apache License 2.0（保留 `LICENSE`）；**独立归档，不并入自写 MIT 内容**。
- 上游 3：W3C Verifiable Credentials Data Model v2.0，<https://www.w3.org/TR/vc-data-model-2.0/>，取得 2026-12-24，保存页面 HTML；W3C 文档版权与文档许可（保留页面内版权/许可声明）；**独立归档，不并入自写 MIT 内容**。
- 未归档/未取得：BFV/CKKS 实现（如 Microsoft SEAL、OpenFHE、Palisade）、IBM Idemix 源码、ISO/IEC 18013-5 标准全文（付费标准）、AnonCreds 主库的其余文件与撤销 tails 样例；相关结论仅作公开资料概述，需另行核对。
- 文件校验：见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本文自写部分按仓库根 `LICENSE` 的 MIT 约定分发；证据状态：**文档核对**；仅用于授权学习、评估与防御验证。
