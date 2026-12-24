# 拆解注释索引：PKI 路径与信任锚（R-DEEP-119）

本目录的逐段中文注释对应 [上游原文](../上游原文/README.md) 的固定版本，行号均指原文件。注释为项目补写（MIT），原文保持原样。

| 注释文件 | 上游原文件与行范围 | 主题 |
| --- | --- | --- |
| [01-rustls信任锚与验证入口注释.md](01-rustls信任锚与验证入口注释.md) | `rustls-0.23.49/rustls/src/webpki/anchors.rs` 第 14–77 行；`verify.rs` 第 14–54、245–266 行 | `RootCertStore` 载入策略、`verify_for_usage` 参数与吊销边界 |
| [02-mbedTLS父证书与路径长度注释.md](02-mbedTLS父证书与路径长度注释.md) | `mbedtls-4.3.0/library/x509_crt.c` 第 492–567、1944–1967、2168–2197、2284–2288、2629–2641 行 | BasicConstraints DER 解析、CA 位/KeyUsage 父证书条件与 `pathLenConstraint` |

复核方式：对照 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节后按行号读取原文；未执行任何编译或握手测试，证据状态为**静态摘录**。
