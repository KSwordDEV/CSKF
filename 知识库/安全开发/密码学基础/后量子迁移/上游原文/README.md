# 后量子迁移：上游原文清单

本目录同时归档两篇自写主文档的上游依据：

- [算法标准与参数集.md](../算法标准与参数集.md)（R-DEEP-131）：使用 `nist/` 与 `liboqs/`。
- [混合密钥交换与复合证书.md](../混合密钥交换与复合证书.md)（R-DEEP-132）及 [代码卡/混合套件配置.md](../代码卡/混合套件配置.md)：使用 `cert-manager/`、`openssl-3.5/`、`boringssl/` 与 `ietf/`。

文件均按来源项目分目录复制，未修改内容；逐文件 SHA-256 汇总于 [SHA256SUMS.txt](SHA256SUMS.txt)（`<sha256>  <相对上游原文目录路径>` 格式，正斜杠分隔）。取得时间均为 **2026-12-24**。

## 1. NIST 标准与迁移报告（`nist/`）

| 文件 | 原始 URL | 固定版本/日期 | 说明 |
| --- | --- | --- | --- |
| [nist/NIST.FIPS.203.pdf](nist/NIST.FIPS.203.pdf) | `https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.203.pdf` | FIPS 203 final，2024-08-13 | ML-KEM 标准原文（Table 1/2/3 参数、尺寸与失败率） |
| [nist/NIST.FIPS.204.pdf](nist/NIST.FIPS.204.pdf) | `https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf` | FIPS 204 final，2024-08-13 | ML-DSA 标准原文（Table 1/2 参数与尺寸、Hedged/RBG 要求） |
| [nist/NIST.FIPS.205.pdf](nist/NIST.FIPS.205.pdf) | `https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.205.pdf` | FIPS 205 final，2024-08-13 | SLH-DSA 标准原文（Table 2 的 12 组参数与签名尺寸） |
| [nist/NIST.IR.8547.pdf](nist/NIST.IR.8547.pdf) | `https://nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf` | **NIST IR 8547 final，2026-10**，DOI `10.6028/NIST.IR.8547` | 后量子迁移正式版时间线（Table 1–5；2030/2035 废弃与禁用节点、联邦 2030/2031 节点）。不是 2024 年 IPD 草案 |
| [nist/csrc-fips-203.html](nist/csrc-fips-203.html) | `https://csrc.nist.gov/pubs/fips/203/final` | 2026-12-24 抓取 HTML | CSRC 官方落地页，核对发布日期与 PDF 链接 |
| [nist/csrc-fips-204.html](nist/csrc-fips-204.html) | `https://csrc.nist.gov/pubs/fips/204/final` | 2026-12-24 抓取 HTML | CSRC 官方落地页 |
| [nist/csrc-fips-205.html](nist/csrc-fips-205.html) | `https://csrc.nist.gov/pubs/fips/205/final` | 2026-12-24 抓取 HTML | CSRC 官方落地页 |
| [nist/csrc-ir-8547.html](nist/csrc-ir-8547.html) | `https://csrc.nist.gov/pubs/ir/8547/final` | 2026-12-24 抓取 HTML | CSRC 官方落地页（核对最终版 PDF 为 `ir/2026/NIST.IR.8547.pdf`） |

许可：NIST 官方标准与报告为美国政府作品（17 U.S.C. §105 公共领域惯例，自由复制传播并注明来源）；CSRC HTML 含站点模板，按原页条款保留。原件独立归档，不改写并入自写正文。

## 2. liboqs 算法元数据（`liboqs/`）

- 来源项目：`open-quantum-safe/liboqs`，`https://github.com/open-quantum-safe/liboqs`；固定 commit `3868cd056eb4735cdf7ba5ecaf7176f8a56eb9b7`（默认分支浅克隆）。
- 许可：MIT（[liboqs/LICENSE.txt](liboqs/LICENSE.txt)）；注意 `LICENSE.txt` 开头声明 liboqs 内嵌部分第三方实现适用各自子目录许可，本次只取 `docs/` 下文档与 yml 元数据。**独立归档，不并入自写 MIT 内容**。
- 文件（保留上游 `docs/algorithms/...` 相对路径）：
  - `kem/` 部分：[liboqs/docs/algorithms/kem/ml_kem.yml](liboqs/docs/algorithms/kem/ml_kem.yml)（含 `crypto-assumption`、FIPS 输入长度检查由调用方负责的 `advisories` 说明）、[liboqs/docs/algorithms/kem/ml_kem.md](liboqs/docs/algorithms/kem/ml_kem.md)。
  - `sig/` 部分：[liboqs/docs/algorithms/sig/ml_dsa.yml](liboqs/docs/algorithms/sig/ml_dsa.yml)、[liboqs/docs/algorithms/sig/ml_dsa.md](liboqs/docs/algorithms/sig/ml_dsa.md)、[liboqs/docs/algorithms/sig/slh_dsa.yml](liboqs/docs/algorithms/sig/slh_dsa.yml)、[liboqs/docs/algorithms/sig/slh_dsa.md](liboqs/docs/algorithms/sig/slh_dsa.md)。

## 3. cert-manager v1.22.0（`cert-manager/`）

- 来源项目：`cert-manager/cert-manager`，`https://github.com/cert-manager/cert-manager`；tag `v1.22.0`（`git clone --branch v1.22.0 --depth 1`），peeled commit `33474b711d73750e9b912e0a4f5daf22cb9aff4d`。
- 许可：Apache License 2.0（[cert-manager/LICENSE](cert-manager/LICENSE)）。非 MIT，**独立归档，不并入自写 MIT 内容**。
- 文件（保留上游相对路径）：

| 库内路径 | 上游相对路径 | 引用要点 |
| --- | --- | --- |
| [cert-manager/internal/controller/feature/features.go](cert-manager/internal/controller/feature/features.go) | `internal/controller/feature/features.go` | 控制器侧 `MLDSAPrivateKeys` 特性门定义（第 219 行）与默认关闭 Alpha 设置（第 247 行 `{Default: false, PreRelease: featuregate.Alpha}`） |
| [cert-manager/internal/webhook/feature/features.go](cert-manager/internal/webhook/feature/features.go) | `internal/webhook/feature/features.go` | webhook 侧门控注释明确「This feature gate must be enabled on both the controller and the webhook」 |
| [cert-manager/pkg/apis/certmanager/v1/types_certificate.go](cert-manager/pkg/apis/certmanager/v1/types_certificate.go) | `pkg/apis/certmanager/v1/types_certificate.go` | `MLDSAKeyAlgorithm PrivateKeyAlgorithm = "MLDSA"`（第 93–95 行）、`privateKey.algorithm` 支持 `MLDSA`（第 392 行）、MLDSA 默认尺寸 ML-DSA-44（第 397–398 行）与强制 PKCS#8 编码（第 384 行） |
| [cert-manager/internal/apis/certmanager/validation/certificate.go](cert-manager/internal/apis/certmanager/validation/certificate.go) | `internal/apis/certmanager/validation/certificate.go` | 第 184–193 行：门未开时报 `MLDSA requires the MLDSAPrivateKeys feature gate to be enabled`；`size` 只允许 `0/44/65/87`；已存在 MLDSA 对象在非改算法更新时兼容处理 |
| [cert-manager/pkg/util/pki/generate.go](cert-manager/pkg/util/pki/generate.go) | `pkg/util/pki/generate.go` | `MLDSA44/65/87` 常量（第 72–77 行）、`GenerateMLDSAPrivateKey`（第 179–186 行，调用 `crypto/mldsa`）、`MLDSAParametersForSize`（第 188–202 行，`0` 映射到 ML-DSA-44）与 `EncodePrivateKey`（第 205–225 行，MLDSA 走 `EncodePKCS8PrivateKey`） |

## 4. OpenSSL 3.5 LTS（`openssl-3.5/`）

- 来源项目：`openssl/openssl`，`https://github.com/openssl/openssl`；tag `openssl-3.5.10`（`git clone --branch openssl-3.5.10 --depth 1`），commit `938b2b47eb2a7c2d12fd0f23aa14b560249883ca`。
- 许可：Apache License 2.0（[openssl-3.5/LICENSE.txt](openssl-3.5/LICENSE.txt)）。非 MIT，**独立归档，不并入自写 MIT 内容**。
- 文件：

| 库内路径 | 上游相对路径 | 引用要点 |
| --- | --- | --- |
| [openssl-3.5/NEWS.md](openssl-3.5/NEWS.md) | `NEWS.md` | 3.5.0 变更说明：默认 TLS keyshares 改为同时提供 `X25519MLKEM768` 和 `X25519`（第 379–380 行）；支持 PQC 算法 `ML-KEM, ML-DSA and SLH-DSA`（第 390 行） |
| [openssl-3.5/ssl/t1_lib.c](openssl-3.5/ssl/t1_lib.c) | `ssl/t1_lib.c` | `TLS_DEFAULT_GROUP_LIST` 默认组字符串（第 202–205 行），含 `?*X25519MLKEM768` 与元组分隔符 `/` |
| [openssl-3.5/include/internal/tlsgroups.h](openssl-3.5/include/internal/tlsgroups.h) | `include/internal/tlsgroups.h` | 组 ID 宏：`mlkem512/768/1024`（`0x0200–0x0202`，第 59–61 行）与混合组 `0x11EB/0x11EC/0x11ED`（第 62–64 行） |
| [openssl-3.5/ssl/ssl_conf.c](openssl-3.5/ssl/ssl_conf.c) | `ssl/ssl_conf.c` | `cmd_Groups`（第 216–225 行，调用 `SSL_CTX_set1_groups_list`/`SSL_set1_groups_list`）与旧名别名 `cmd_Curves`（第 228–231 行）、`cmd_Ciphersuites`（第 269 行起） |
| [openssl-3.5/doc/man5/config.pod](openssl-3.5/doc/man5/config.pod) | `doc/man5/config.pod` | `openssl.cnf` 中 `openssl_conf`、`ssl_conf` 段挂载（第 163–186 行）及 `system_default` 特殊含义与 `MinProtocol` 示例（第 332–356 行） |
| [openssl-3.5/doc/man3/SSL_CTX_set1_curves.pod](openssl-3.5/doc/man3/SSL_CTX_set1_curves.pod) | `doc/man3/SSL_CTX_set1_curves.pod` | 组列表语法：大小写不敏感（第 107 行）、`/` 元组、`/` 与 `*` 预测 keyshare 规则、`?` 忽略未知组、`-` 删除（第 120–190 行）、最多 4 个 keyshare（第 188–190 行）、以及 `DEFAULT` 因 ClientHello 增大引发防火墙问题的规避建议（第 163–173 行） |

补充核对：本次只在 `openssl-3.5` 树中核对了 `crypto/objects/objects.txt`（未复制进目录）第 1124–1126、1139–1141、2050–2052 行，确认 OpenSSL 3.5 原生登记纯 ML-DSA（`sigAlgs` 分支 `.17/.18/.19`）、HashML-DSA（`.32/.33/.34`）与 ML-KEM OID；未发现 RFC 10073 复合签名组合 OID（`MLDSA44-ECDSA...` 等），因此正文如实写明 OpenSSL 3.5 主线支持纯 ML-DSA/ML-KEM 与混合 KEM 组，复合 X.509 签名不是其主线内建 OID。

## 5. BoringSSL（`boringssl/`）

- 来源项目：BoringSSL，`https://boringssl.googlesource.com/boringssl`（Google 官方仓库，`git clone --depth 1`）；固定 commit `9ad24e37bd811266de61a78e96e79b115c74ce1a`。
- 许可：Apache License 2.0（[boringssl/LICENSE](boringssl/LICENSE)）。非 MIT，**独立归档，不并入自写 MIT 内容**。
- 文件（保留上游相对路径）：
  - [boringssl/ssl/ssl_key_share.cc](boringssl/ssl/ssl_key_share.cc)：`X25519MLKEM768KeyShare` 类（第 195 行起，`GroupID` 第 199 行），`Generate` 中先写 ML-KEM 公钥再写 X25519 公钥（第 206–212 行）、服务端密文拼接（第 217–245 行）与 decap 长度检查（第 268–272 行）；命名组表（第 352–353 行）与默认支持组顺序（第 363–370 行，`X25519MLKEM768` 排首位）。
  - [boringssl/include/openssl/ssl.h](boringssl/include/openssl/ssl.h)：`#define SSL_GROUP_X25519_MLKEM768 0x11ec`（第 2728 行）。
  - [boringssl/include/openssl/mlkem.h](boringssl/include/openssl/mlkem.h)：ML-KEM 参数尺寸常量与 `MLKEM768_*` API 声明。
  - [boringssl/include/openssl/mldsa.h](boringssl/include/openssl/mldsa.h)：BoringSSL 原生 ML-DSA（如 `MLDSA65_*`、32 字节 seed）接口头文件，说明 BoringSSL 同样支持纯 ML-DSA 原语；X.509 复合签名是否启用由具体集成决定，不从本头文件外推。

## 6. IETF 混合密钥交换与复合签名/KEM 文本（`ietf/`）

| 文件 | 原始 URL | 固定版本 | 说明 |
| --- | --- | --- | --- |
| [ietf/rfc9954.txt](ietf/rfc9954.txt) | `https://www.rfc-editor.org/rfc/rfc9954.txt` | RFC 9954（2026-07，Informational） | 正式版 *Hybrid Key Exchange in TLS 1.3*；取代草案 `draft-ietf-tls-hybrid-design`（datatracker 重定向确认） |
| [ietf/draft-ietf-tls-hybrid-design-16.txt](ietf/draft-ietf-tls-hybrid-design-16.txt) | `https://www.ietf.org/archive/id/draft-ietf-tls-hybrid-design-16.txt` | 草案最终 `rev=16`（datatracker API 2026-12-24 核对） | 任务清单点名的 `draft-ietf-tls-hybrid-design` 草案原文，与 RFC 9954 并列保留 |
| [ietf/rfc10024.txt](ietf/rfc10024.txt) | `https://www.rfc-editor.org/rfc/rfc10024.txt` | RFC 10024（2026-08，Standards Track） | 正式 *Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3*；定义 `X25519MLKEM768`（值 4588 / `0x11EC`）等组 |
| [ietf/draft-ietf-tls-ecdhe-mlkem-05.txt](ietf/draft-ietf-tls-ecdhe-mlkem-05.txt) | `https://www.ietf.org/archive/id/draft-ietf-tls-ecdhe-mlkem-05.txt` | 草案 `rev=05` | `draft-ietf-tls-ecdhe-mlkem` 草案文本（datatracker 显示已出版为 RFC 10024），一并归档供追溯 |
| [ietf/rfc10073.txt](ietf/rfc10073.txt) | `https://www.rfc-editor.org/rfc/rfc10073.txt` | RFC 10073（2026-11，Standards Track） | 正式 *Composite ML-DSA for Use in X.509 PKI*：复合 ML-DSA 签名方案、`Prefix`/`Label`/`ctx` 预哈希消息代表与组件序列化 |
| [ietf/draft-ietf-lamps-pq-composite-sigs-19.txt](ietf/draft-ietf-lamps-pq-composite-sigs-19.txt) | `https://www.ietf.org/archive/id/draft-ietf-lamps-pq-composite-sigs-19.txt` | 草案最终 `rev=19`（datatracker API 核对） | `draft-ietf-lamps-pq-composite-sigs` 最终草案文本，与 RFC 10073 并列保留 |
| [ietf/draft-ietf-lamps-pq-composite-kem-24.txt](ietf/draft-ietf-lamps-pq-composite-kem-24.txt) | `https://www.ietf.org/archive/id/draft-ietf-lamps-pq-composite-kem-24.txt` | **仍为 Internet-Draft，`draft-ietf-lamps-pq-composite-kem-24`**（2026-12 文本，标注 2027-06-07 过期） | 复合 ML-KEM（X.509 用）**尚未出版为 RFC**；任务清单所写「RFC 9880 复合 ML-KEM」经核实有误（RFC 9880 实际是 2026-01 的 SDF 规范），正文已如实纠偏 |

许可：所有 RFC 与 Internet-Draft 版权归 IETF Trust 及文件标注作者所有，适用 BCP 78 和 IETF Trust Legal Provisions（各文本 Copyright Notice 节）。非 MIT，**独立归档，不并入自写 MIT 内容**。

## 排除范围与证据状态

- 未复制各仓库完整历史、二进制、测试大文件或构建产物；所有归档单文件均小于 5 MB。
- 未在目标卡中提交 NIST PDF 的阅读转换稿冒充原文：PDF 原样保留，自写表格在正文中单独注明 PDF 页码与印刷页码。
- 证据状态：`静态摘录`（上游原文件归档并登记 SHA-256）与 `文档核对`（RFC/草案出版关系与 NIST CSRC 落地页版本经在线核对，核对日期 2026-12-24）。
