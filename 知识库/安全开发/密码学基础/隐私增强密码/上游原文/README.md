# 隐私增强密码：上游原文清单

本目录主要归档 R-DEEP-137（零知识证明机制）与 R-DEEP-138（MPC 与阈值签名）的公开标准与开源实现片段，取得时间均为 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)（当前目录共 38 项，含并行批次 b42 的同目录归档文件）。所有文件均排除 vendor、二进制与 >5 MB 文件，未修改原始字节，未编译或运行任何上游实现。

## 来源、固定版本与许可（R-DEEP-137 / R-DEEP-138）

| 项目/文档 | 来源 URL | 固定提交/tag | 许可 | 归档文件 |
| --- | --- | --- | --- | --- |
| IETF RFC 9380 | `https://www.rfc-editor.org/rfc/rfc9380.html` | RFC 9380（2024-06） | IETF Trust 文档许可 | [rfc9380.html](rfc/rfc9380.html) |
| IETF RFC 9591 | `https://www.rfc-editor.org/rfc/rfc9591.html` | RFC 9591（2024-09） | IETF Trust 文档许可 | [rfc9591.html](rfc/rfc9591.html) |
| `arkworks-rs/groth16` | `https://github.com/arkworks-rs/groth16.git` | commit `8f0904a7d7a2c8945bf770bdd3c2081e0be1941a` | MIT OR Apache-2.0（[LICENSE-MIT](arkworks-groth16/LICENSE-MIT)、[LICENSE-APACHE](arkworks-groth16/LICENSE-APACHE)） | [README.md](arkworks-groth16/README.md)、[generator.rs](arkworks-groth16/src/generator.rs)、[prover.rs](arkworks-groth16/src/prover.rs)、[verifier.rs](arkworks-groth16/src/verifier.rs) |
| `dalek-cryptography/bulletproofs` | `https://github.com/dalek-cryptography/bulletproofs.git` | commit `be67b6d5f5ad1c1f54d5511b52e6d645a1313d07` | MIT（[LICENSE.txt](dalek-bulletproofs/LICENSE.txt)） | [transcript.rs](dalek-bulletproofs/src/transcript.rs)、[inner_product_proof.rs](dalek-bulletproofs/src/inner_product_proof.rs)、[range-proof-protocol.md](dalek-bulletproofs/docs/range-proof-protocol.md) |
| `zcash/halo2` | `https://github.com/zcash/halo2.git` | commit `c37a62391559cbc746b84460570c99a6ad6ddcaa` | MIT OR Apache-2.0（[LICENSE-MIT](halo2/LICENSE-MIT)、[LICENSE-APACHE](halo2/LICENSE-APACHE)） | [keygen.rs](halo2/halo2_proofs/src/plonk/keygen.rs)、[verifier.rs](halo2/halo2_proofs/src/plonk/verifier.rs) |
| `ZcashFoundation/frost` | `https://github.com/ZcashFoundation/frost.git` | commit `0966bd1529aa062ad3b621af99e277f976b1c0f0` | MIT OR Apache-2.0（[LICENCE](frost/LICENCE)、[LICENCE.MIT](frost/LICENCE.MIT)、[LICENSE.Apache-2.0](frost/LICENSE.Apache-2.0)） | [README.md](frost/README.md)、[keys.rs](frost/frost-core/src/keys.rs)、[round1.rs](frost/frost-core/src/round1.rs)、[round2.rs](frost/frost-core/src/round2.rs)、[signature.rs](frost/frost-core/src/signature.rs) |

以上 MIT/Apache-2.0 与 BSD 风格许可均保留原版权与许可文本，可与自写 MIT 内容并存但须遵守署名与原许可条款；IETF RFC 与 NVD 数据按各自文档许可引用。

## 文件说明

- [rfc9380.html](rfc/rfc9380.html)：hash-to-curve 标准化流程（hash_to_field、map_to_curve、clear_cofactor）与安全考量。
- [arkworks-groth16/src/verifier.rs](arkworks-groth16/src/verifier.rs)：`prepare_verifying_key()`、`prepare_inputs()` 与 `multi_miller_loop` + `final_exponentiation` 配对验证等式。
- [arkworks-groth16/src/prover.rs](arkworks-groth16/src/prover.rs)、[generator.rs](arkworks-groth16/src/generator.rs)：QAP 证明与可信设置参数构造。
- [dalek-bulletproofs/docs/range-proof-protocol.md](dalek-bulletproofs/docs/range-proof-protocol.md)、[transcript.rs](dalek-bulletproofs/src/transcript.rs)、[inner_product_proof.rs](dalek-bulletproofs/src/inner_product_proof.rs)：范围证明协议、Merlin Fiat–Shamir 转录与内积论证。
- [halo2/halo2_proofs/src/plonk/keygen.rs](halo2/halo2_proofs/src/plonk/keygen.rs)、[verifier.rs](halo2/halo2_proofs/src/plonk/verifier.rs)：PLONKish 圆排列参数与验证策略（参考实现，非正式 PLONK 规范）。
- [rfc9591.html](rfc/rfc9591.html)：FROST 阈值 Schnorr 签名两轮协议、绑定因子与附录 C.1 Shamir 秘密共享。
- [frost/frost-core/src/keys.rs](frost/frost-core/src/keys.rs)、[round1.rs](frost/frost-core/src/round1.rs)、[round2.rs](frost/frost-core/src/round2.rs)、[signature.rs](frost/frost-core/src/signature.rs)：密钥份额、随机数/nonce 承诺、拉格朗日插值与签名份额计算/聚合。

## 并行批次同目录文件说明

同目录另有并行批次 b42（R-DEEP-139）归档的 `tfhe-rs-1.9.0/`、`anoncreds-clsignatures-rs-b8d583d/`、`W3C/`，其来源、固定版本与许可由该批次主文档说明；本清单仅将当前目录全部非 README 文件统一列入 [SHA256SUMS.txt](SHA256SUMS.txt) 以便核对，不替该批次作机制判断。

证据状态：`静态摘录`。

## R-DEEP-139 归档文件说明（b42 补入）

本节补入并行批次 b42 的 R-DEEP-139 `FHE与匿名凭证.md` 上游文件；与上文同目录文件共同列入 [SHA256SUMS.txt](SHA256SUMS.txt)（当前共 38 项）。取得时间均为 2026-12-24，未修改原始字节，未编译或运行任何上游实现。

| 项目/文档 | 来源 URL | 固定提交/tag | 许可 | 归档文件 |
| --- | --- | --- | --- | --- |
| `zama-ai/tfhe-rs` | `https://github.com/zama-ai/tfhe-rs.git` | tag `tfhe-rs-1.9.0`，解引用提交 `fe726d77f93046365c021f8259f1410cb293ae89`（2026-12-17） | BSD 3-Clause Clear License（[LICENSE](tfhe-rs-1.9.0/LICENSE)） | [high_level_api/mod.rs](tfhe-rs-1.9.0/tfhe/src/high_level_api/mod.rs)、[global_state.rs](tfhe-rs-1.9.0/tfhe/src/high_level_api/global_state.rs)、[shortint/parameters/mod.rs](tfhe-rs-1.9.0/tfhe/src/shortint/parameters/mod.rs)、[lwe_programmable_bootstrapping/mod.rs](tfhe-rs-1.9.0/tfhe/src/core_crypto/algorithms/lwe_programmable_bootstrapping/mod.rs)、[lwe_keyswitch.rs](tfhe-rs-1.9.0/tfhe/src/core_crypto/algorithms/lwe_keyswitch.rs)、[commons/parameters.rs](tfhe-rs-1.9.0/tfhe/src/core_crypto/commons/parameters.rs) |
| `hyperledger/anoncreds-clsignatures-rs` | `https://github.com/hyperledger/anoncreds-clsignatures-rs.git` | commit `b8d583d297a38da2aadb95f8277a87d3db997024`（2026-10-09） | Apache License 2.0（[LICENSE](anoncreds-clsignatures-rs-b8d583d/LICENSE)） | [constants.rs](anoncreds-clsignatures-rs-b8d583d/src/constants.rs)、[issuer.rs](anoncreds-clsignatures-rs-b8d583d/src/issuer.rs)、[prover.rs](anoncreds-clsignatures-rs-b8d583d/src/prover.rs)、[verifier.rs](anoncreds-clsignatures-rs-b8d583d/src/verifier.rs)、[amcl.rs](anoncreds-clsignatures-rs-b8d583d/src/amcl.rs) |
| W3C Verifiable Credentials Data Model v2.0 | `https://www.w3.org/TR/vc-data-model-2.0/` | W3C Recommendation 页面（无 Git commit；页面标题 `Verifiable Credentials Data Model v2.0`） | W3C Document License / 版权声明以页面内为准 | [vc-data-model-2.0.html](W3C/vc-data-model-2.0.html)（1,023,167 字节） |

文件说明：

- `tfhe-rs-1.9.0/`：High-Level API 导出与全局 ServerKey 示例、短整数 `MessageModulus`/`CarryModulus` 约束、LWE keyswitch 分解参数与示例、PBS GLWE LUT 生成（negacyclic 旋转）与密文参数新类型。
- `anoncreds-clsignatures-rs-b8d583d/`：CL 签名的 BN254 配对封装、位宽常量（link secret/素数/随机化签名/`*tilde` 掩码）、Issuer 签发与撤销累加器入口、Prover 盲签发/证明构建/最终化入口、Verifier 验证入口。
- `W3C/vc-data-model-2.0.html`：W3C VC 数据模型 2.0 页面全文（HTML）；本文仅作条款与章节标题核对，不重分发为标准摘录。
- 上述三组材料**独立归档，不并入自写 MIT 内容**，原许可、版权与署名声明继续适用；BFV/CKKS 实现、IBM Idemix 源码与 ISO/IEC 18013-5 标准全文未取得/未归档。
