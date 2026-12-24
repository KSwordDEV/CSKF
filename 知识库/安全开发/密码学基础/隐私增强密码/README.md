# 隐私增强密码

本目录收录零知识证明、MPC/阈值签名与隐私计算相关机制文档，按 RED-HANDOFF R-DEEP-137、R-DEEP-138 与 R-DEEP-139 组织；同目录 [上游原文/](上游原文/README.md) 汇总各条目归档的 RFC 与开源实现片段及 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

| 文件 | 内容 | 证据状态 |
| --- | --- | --- |
| [零知识证明机制.md](零知识证明机制.md) | Schnorr/Fiat–Shamir、Groth16、PLONK、Bulletproofs、RFC 9380 hash-to-curve 与证明者/验证者边界（R-DEEP-137） | `静态摘录` |
| [MPC与阈值签名.md](MPC与阈值签名.md) | Shamir 门限、GG18/GG20、RFC 9591 FROST、阈值 ECDSA 机制与边界（R-DEEP-138） | `静态摘录` |
| [代码卡/FROST示例.md](代码卡/FROST示例.md) | 自有测试密钥的 FROST(Ed25519, SHA-512) 两轮签名最小 Python 实现（R-DEEP-138） | `文档核对` |
| [FHE与匿名凭证.md](FHE与匿名凭证.md) | BFV/CKKS/TFHE 对照、Zama TFHE-rs 1.9.0 的 PBS/keyswitch、Idemix/CL 签名与 AnonCreds、W3C VC 2.0 与 ISO/IEC 18013-5 mdoc 选择性披露（R-DEEP-139） | `文档核对` |

并行批次 b42 的 R-DEEP-139 `FHE与匿名凭证.md` 及其 `tfhe-rs-1.9.0/`、`anoncreds-clsignatures-rs-b8d583d/`、`W3C/` 归档已写入本目录与 [上游原文/README.md](上游原文/README.md) 的 R-DEEP-139 小节；归档材料各自保留原许可与署名（BSD-3-Clause Clear、Apache-2.0、W3C 文档许可），均标注「独立归档，不并入自写 MIT 内容」。
