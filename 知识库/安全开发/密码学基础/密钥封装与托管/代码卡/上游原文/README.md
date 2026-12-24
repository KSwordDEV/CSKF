# 密钥封装与托管：上游原文归档说明

取得日期：2026-12-24。本目录保存「密钥封装与托管」代码卡选定的 `age` 源码、许可证与 RFC 9180、RFC 7518 全文，供离线核对。文件按上游相对路径原样保存，未改写；单文件均小于 5 MB。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `age/` | [FiloSottile/age](https://github.com/FiloSottile/age)，标签 `v1.2.1`，提交 `482cf6fc9babd3ab06f6606762aac10447222201` | BSD 3-Clause（`age/LICENSE`） | 1 许可 + 4 源码 |
| `RFC9180/` | [RFC 9180](https://www.rfc-editor.org/rfc/rfc9180.txt)，2022-02，Informational，Hybrid Public Key Encryption (HPKE) | IETF Trust 文档条款（BCP 78） | 1 |
| `RFC7518/` | [RFC 7518](https://www.rfc-editor.org/rfc/rfc7518.txt)，2015-05，Standards Track，JSON Web Algorithms (JWA) | IETF Trust 文档条款（BCP 78） | 1 |

数量不计本说明与 `SHA256SUMS.txt`。独立归档，不并入自写 MIT 内容。

## 文件说明

```text
age/LICENSE
age/age.go
age/primitives.go
age/scrypt.go
age/x25519.go
RFC9180/rfc9180.txt
RFC7518/rfc7518.txt
```

- `age.go`：`Encrypt`/`Decrypt` 主流程、`Recipient`/`Identity` 接口、头部 MAC 与文件密钥包装约定。
- `primitives.go`：一次性密钥 `aeadEncrypt`/`aeadDecrypt`、头部 MAC 与流密钥 HKDF 派生；固定 nonce 的适用前提（每个密钥只用一次）与密文长度检查。
- `scrypt.go`：口令收件人 `ScryptRecipient`/`ScryptIdentity` 的盐、`logN`、标签隔离与封装格式；默认工作因子 18，并要求口令模式不得与其他收件人混用。
- `x25519.go`：X25519 收件人/身份与密钥编码、共享秘密派生与 AEAD 包装。
- `rfc9180.txt`：HPKE 的 KEM/KDF/AEAD 组合、Base/PSK/Auth 模式、`SetupBaseS`/`SetupBaseR`、`Seal`/`Open`、导出接口与测试向量说明。
- `rfc7518.txt`：JWE/JWS/JWK 的算法标识符、`alg`/`enc` 注册表、RSA-OAEP、AES-GCM、PBES2 等算法参数。

## 排除范围与许可差异

- 未复制 age 的 CLI、SSH 插件、armor、测试夹具与依赖模块；未复制 RFC 之外的实现代码。
- `age` 采用 BSD 3-Clause；RFC 9180/7518 为 IETF 文档条款，归档仅保存 RFC Editor 纯文本与版权声明。AWS KMS 与 Go `crypto/hpke` 未归档源码，正文只按公开 API 名称与固定版本语义核对。
- 校验方式：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，逐行比对 7 个文件。
