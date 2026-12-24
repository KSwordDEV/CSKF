# 密钥封装与托管

本目录收录密钥封装（HPKE）、信封加密、口令/收件人文件加密（age）、门限托管恢复与云 KMS 封装配置的机制说明和代码卡。

- [代码卡/HPKE与信封加密.md](代码卡/HPKE与信封加密.md)：Go 1.27 `crypto/hpke`（RFC 9180）实现 DEK 封装与 AES-256-GCM 信封，附 age 1.2 与 AWS KMS `Encrypt`/`Decrypt` 的对照和核对清单。
- [代码卡/上游原文/README.md](代码卡/上游原文/README.md)：age `v1.2.1`、RFC 9180、RFC 7518 归档与 SHA-256 清单。

相关入口：[密码学基础](../README.md)、[写作规范](../../../../项目文档/写作规范.md)。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)

<!-- kb-navigation:end -->
