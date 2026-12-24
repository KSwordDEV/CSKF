# 上游原文说明：jwx v4.7.2

本目录归档 `lestrrat-go/jwx` 上游仓库固定标签 `v4.7.2`、提交 `0a1397fdce4e9c960859d246b66fb051bec5a760`（提交日期 `2026-12-05T17:26:48+09:00`）的 90 个文件，归档目录名为 `jwx-v4.7.2`，取得日期为 2026-12-22。上游代码采用 MIT 许可，许可原文见归档中的 `jwx-v4.7.2/LICENSE`；本专题自写文档与上游原文的许可分别适用，上游文件保持原样未改动。

本专题只做公开仓库固定提交的静态阅读、源码文本分析与本地校验，未安装 Go 工具链或任何系统软件，没有编译、启动或执行上游程序，没有运行任何签名、验签、加解密、解析、证书校验或 HTTP 请求，也没有执行任何测试；全部机制结论未执行、未实测。

## 选取与排除范围

入选文件覆盖根模块与说明、JWA 算法表、JWS 签名/验签/密钥提供器/快速路径/底层辅助、JWK 解析/集合/校验/导入导出/PEM 与 X.509/证书链、JWT 解析/校验/序列化/HTTP 提取/日期类型、JWE 加解密/密钥提供器/算法族/压缩/内容密码与辅助、公共 Base64/JSON/密钥转换辅助以及 cert 包。全部文件以固定提交的 Git blob 原始字节写出，未复制工作区副本，未检出完整历史。

未复制的内容包括：未入选的其余仓库路径、示例与测试夹具、构建与生成脚本、代码生成模板、第三方依赖模块、`jwkfetch`、`jwx-go/mldsa`、`jwx-go/mlkem`、`jwx-go/hpkepq`、`jwx-go/es256k`、`jwx-go/ed448`、`jwx-go/compsig`、`jwx-go/asmbase64`、`jwx-go/x448` 等伴生模块，以及全部二进制与生成物。未归档内容的原因、替代说明与已知缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/JWT签发校验与密钥轮换.md)。

## 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、构建与文档 | 13 | 215627 | 5023 |
| JWA 算法注册 | 7 | 49176 | 1366 |
| JWS 签名与验签 | 18 | 215282 | 5987 |
| JWK 密钥与集合 | 17 | 164618 | 5250 |
| JWT 声明与解析 | 11 | 139151 | 4481 |
| JWE 加密与解密 | 15 | 140915 | 4261 |
| 公共内部辅助 | 6 | 38343 | 1408 |
| 证书链辅助 | 3 | 10350 | 364 |
| 合计 | 90 | 973462 | 28140 |

## 90 个归档文件清单

| 分组 | 相对路径 | 字节 | 行数 |
| --- | --- | ---: | ---: |
| 根目录、构建与文档 | `Changes-v4.md` | 16989 | 355 |
| 根目录、构建与文档 | `LICENSE` | 1076 | 22 |
| 根目录、构建与文档 | `MIGRATION.md` | 30347 | 633 |
| 根目录、构建与文档 | `README.md` | 13722 | 287 |
| 根目录、构建与文档 | `docs/02-jws.md` | 43671 | 1099 |
| 根目录、构建与文档 | `docs/03-jwe.md` | 35603 | 1014 |
| 根目录、构建与文档 | `docs/04-jwk.md` | 47799 | 1103 |
| 根目录、构建与文档 | `docs/13-input-size.md` | 4776 | 122 |
| 根目录、构建与文档 | `docs/design/v4-jwkfetch-extraction.md` | 10395 | 81 |
| 根目录、构建与文档 | `format.go` | 2990 | 104 |
| 根目录、构建与文档 | `go.mod` | 390 | 18 |
| 根目录、构建与文档 | `jwx.go` | 5105 | 114 |
| 根目录、构建与文档 | `options.go` | 2764 | 71 |
| JWA 算法注册 | `jwa/content_encryption_gen.go` | 6671 | 166 |
| JWA 算法注册 | `jwa/elliptic_gen.go` | 6956 | 203 |
| JWA 算法注册 | `jwa/jwa.go` | 8486 | 244 |
| JWA 算法注册 | `jwa/key_encryption_gen.go` | 12275 | 289 |
| JWA 算法注册 | `jwa/key_type_gen.go` | 5157 | 197 |
| JWA 算法注册 | `jwa/signature_gen.go` | 8263 | 228 |
| JWA 算法注册 | `jwa/signature_go127_gen.go` | 1368 | 39 |
| JWS 签名与验签 | `jws/errors.go` | 9336 | 250 |
| JWS 签名与验签 | `jws/headers_gen.go` | 21396 | 828 |
| JWS 签名与验签 | `jws/internal/jwsbb/ecdsacurve.go` | 3503 | 116 |
| JWS 签名与验签 | `jws/internal/jwsbb/header.go` | 9353 | 275 |
| JWS 签名与验签 | `jws/internal/keyalg/keyalg.go` | 12935 | 317 |
| JWS 签名与验签 | `jws/jws.go` | 46116 | 1065 |
| JWS 签名与验签 | `jws/jwsbb/ecdsa.go` | 7688 | 198 |
| JWS 签名与验签 | `jws/jwsbb/format.go` | 7189 | 188 |
| JWS 签名与验签 | `jws/jwsbb/sign.go` | 5858 | 144 |
| JWS 签名与验签 | `jws/jwsbb/verify.go` | 5232 | 137 |
| JWS 签名与验签 | `jws/key_provider.go` | 13389 | 386 |
| JWS 签名与验签 | `jws/message.go` | 15723 | 546 |
| JWS 签名与验签 | `jws/options.go` | 16734 | 399 |
| JWS 签名与验签 | `jws/sign_context.go` | 5169 | 167 |
| JWS 签名与验签 | `jws/signature_builder.go` | 9280 | 264 |
| JWS 签名与验签 | `jws/signer.go` | 3765 | 109 |
| JWS 签名与验签 | `jws/verifier.go` | 2989 | 83 |
| JWS 签名与验签 | `jws/verify_context.go` | 19627 | 515 |
| JWK 密钥与集合 | `jwk/convert.go` | 20746 | 595 |
| JWK 密钥与集合 | `jwk/ecdsa.go` | 17835 | 575 |
| JWK 密钥与集合 | `jwk/ecdsa/ecdsa.go` | 6113 | 182 |
| JWK 密钥与集合 | `jwk/fetcher.go` | 605 | 16 |
| JWK 密钥与集合 | `jwk/interface.go` | 7508 | 191 |
| JWK 密钥与集合 | `jwk/jwk.go` | 32171 | 979 |
| JWK 密钥与集合 | `jwk/jwkbb/x509_registry.go` | 15305 | 382 |
| JWK 密钥与集合 | `jwk/jwkunsafe/jwkunsafe.go` | 2204 | 55 |
| JWK 密钥与集合 | `jwk/key_ops.go` | 1293 | 58 |
| JWK 密钥与集合 | `jwk/okp.go` | 14204 | 511 |
| JWK 密钥与集合 | `jwk/options.go` | 1473 | 38 |
| JWK 密钥与集合 | `jwk/parser.go` | 10625 | 359 |
| JWK 密钥与集合 | `jwk/rsa.go` | 11898 | 465 |
| JWK 密钥与集合 | `jwk/set.go` | 10227 | 425 |
| JWK 密钥与集合 | `jwk/unsupported.go` | 8954 | 300 |
| JWK 密钥与集合 | `jwk/usage.go` | 2726 | 92 |
| JWK 密钥与集合 | `jwk/x509.go` | 731 | 27 |
| JWT 声明与解析 | `jwt/errors.go` | 11658 | 411 |
| JWT 声明与解析 | `jwt/fastpath.go` | 2869 | 87 |
| JWT 声明与解析 | `jwt/http.go` | 9579 | 329 |
| JWT 声明与解析 | `jwt/internal/types/date.go` | 8647 | 303 |
| JWT 声明与解析 | `jwt/jwt.go` | 26401 | 745 |
| JWT 声明与解析 | `jwt/options.go` | 13212 | 330 |
| JWT 声明与解析 | `jwt/options_gen.go` | 19103 | 582 |
| JWT 声明与解析 | `jwt/parse_fast.go` | 4423 | 145 |
| JWT 声明与解析 | `jwt/serialize.go` | 7301 | 274 |
| JWT 声明与解析 | `jwt/token_gen.go` | 18132 | 689 |
| JWT 声明与解析 | `jwt/validate.go` | 17826 | 586 |
| JWE 加密与解密 | `jwe/compress.go` | 1469 | 61 |
| JWE 加密与解密 | `jwe/decrypt.go` | 11635 | 313 |
| JWE 加密与解密 | `jwe/encrypt.go` | 7149 | 200 |
| JWE 加密与解密 | `jwe/internal/aescbc/aescbc.go` | 9454 | 319 |
| JWE 加密与解密 | `jwe/internal/cipher/cipher.go` | 4904 | 180 |
| JWE 加密与解密 | `jwe/internal/content_crypt/content_crypt.go` | 1217 | 54 |
| JWE 加密与解密 | `jwe/jwe.go` | 50374 | 1430 |
| JWE 加密与解密 | `jwe/jwebb/ecdh_es_ext.go` | 9056 | 261 |
| JWE 加密与解密 | `jwe/jwebb/key_decrypt_symmetric.go` | 2651 | 96 |
| JWE 加密与解密 | `jwe/jwebb/key_encrypt_symmetric.go` | 3632 | 127 |
| JWE 加密与解密 | `jwe/jwebb/key_encryption.go` | 2715 | 98 |
| JWE 加密与解密 | `jwe/jwebb/keywrap.go` | 3190 | 102 |
| JWE 加密与解密 | `jwe/key_provider.go` | 6686 | 209 |
| JWE 加密与解密 | `jwe/message.go` | 15380 | 546 |
| JWE 加密与解密 | `jwe/options.go` | 11403 | 265 |
| 公共内部辅助 | `internal/base64/base64.go` | 5673 | 215 |
| 公共内部辅助 | `internal/jose/jose.go` | 7074 | 282 |
| 公共内部辅助 | `internal/json/json.go` | 6160 | 233 |
| 公共内部辅助 | `internal/json/probe.go` | 6856 | 290 |
| 公共内部辅助 | `internal/keyconv/keyconv.go` | 9733 | 309 |
| 公共内部辅助 | `internal/okp/okp.go` | 2847 | 79 |
| 证书链辅助 | `cert/cert.go` | 2862 | 112 |
| 证书链辅助 | `cert/chain.go` | 5236 | 169 |
| 证书链辅助 | `cert/settings.go` | 2252 | 83 |

## 校验与限制

[SHA256SUMS.txt](SHA256SUMS.txt) 恰有 90 行，每行格式为 64 位小写 SHA-256、两个空格、`jwx-v4.7.2/` 前缀与相对路径，按路径字典序排列，UTF-8 无 BOM、LF 换行；清单不包含本 README 与清单自身。逐项复算结果与归档文件字节一致。归档合计 90 个文件、973462 字节、28140 行，单文件最大为 `jwe/jwe.go`（50374 字节、1430 行），全部小于 5 MB。`SHA256SUMS.txt` 自身为 8617 字节、90 行，SHA-256 为 `87c84fe4e99082ac224d881a74253fa4c256aac242e164271f123ba5747a87f5`。

文件行号均为归档文件内从 1 开始的物理行号；每行以 LF 分隔并计入行数时忽略文件末尾换行产生的空尾项。归档仅能证明固定提交中选定文件的字节一致性，不能证明这些文件在所有平台、编译器、依赖版本或运行期配置下的行为；具体限制见[机制与源码拆解.md](../机制与源码拆解.md)与[来源说明](../../../../参考资料/来源说明/红队与对抗/JWT签发校验与密钥轮换.md)。

返回专题 [README](../README.md)，逐段注释见[拆解注释索引](../拆解注释/README.md)，检测观测面见[检测映射](../检测映射.md)。

<!-- kb-navigation:start -->

- [jwx-v4.7.2/](jwx-v4.7.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
