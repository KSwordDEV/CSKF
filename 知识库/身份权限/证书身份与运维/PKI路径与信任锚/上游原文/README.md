# 上游原文说明：PKI 路径与信任锚（R-DEEP-119）

本目录保存 [机制与源码拆解](../机制与源码拆解.md) 与 [拆解注释](../拆解注释/README.md) 所引用的固定版本原文，用于行号核对。所有内容为静态阅读与本地 SHA-256 完整性校验，未编译、未运行任何上游实现。

## 固定版本、来源与许可

| 来源 | URL | 固定 commit/tag | 取得时间 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 5280（IETF） | https://www.rfc-editor.org/rfc/rfc5280.txt | 编号即版本（2008-05） | 2026-12-24（从库内既有归档复制） | IETF Trust 法律条款 BCP 78 |
| rustls/rustls | https://github.com/rustls/rustls | 标签 `v/0.23.49`，提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190` | 2026-12-24 | Apache-2.0 OR ISC OR MIT（根目录 `LICENSE`） |
| Mbed-TLS/mbedtls | https://github.com/Mbed-TLS/mbedtls | 标签 `mbedtls-4.3.0`，提交 `eafb4a72592addfd5ba1326caad2f3e9adef49ad` | 2026-12-24 | Apache-2.0（`LICENSE`） |

非 MIT 上游独立归档，不并入自写 MIT 内容；原文件版权头与许可文本保持原样。

## 文件说明

- `RFC5280/rfc5280.txt`：§4.2.1.9～§4.2.1.14、§5、§6.1～6.2 的路径校验规范原文。
- `rustls-0.23.49/LICENSE`、`rustls/src/webpki/{verify,anchors,client_verifier,server_verifier}.rs`：信任锚容器、WebPKI 调用入口与吊销策略默认值；实际路径算法在独立 `rustls-webpki` crate，未归档。
- `mbedtls-4.3.0/LICENSE`、`library/x509_crt.c`、`include/mbedtls/x509_crt.h`：父证书选择、BasicConstraints 解析、路径长度与 KeyUsage 检查实现。

排除 vendor、二进制、测试夹具及大于 5 MB 的文件。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，格式为 `<hash>  <相对本目录的路径>`，不含本说明与清单自身。
