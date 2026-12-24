# 后量子迁移代码卡

本目录收录后量子迁移配置代码卡，与上级机制长文 [后量子迁移/README.md](../README.md) 配套。配置卡只用于自有或授权隔离测试环境，未在真实生产集群写入。

| 代码卡 | 主题 | 证据状态 |
| --- | --- | --- |
| [混合套件配置.md](混合套件配置.md) | OpenSSL 3.5 `openssl.cnf` 混合组列表、`pq_hrr_only`/`classical_only` 命名档与 cert-manager v1.22 `MLDSAPrivateKeys` 双门控 + ML-DSA Certificate | 静态摘录 |

核对要点：

- `openssl.cnf` 第 1、2 段正式代码块按序拼合后可直接做 CONF 解析测试；YAML 片段合并进集群前先用 `kubectl diff` / `--dry-run=server` 核对未误删原 Deployment 字段。
- cert-manager `MLDSAPrivateKeys` 必须同时配置在 controller 与 webhook；`Certificate` 的 `MLDSA` 生成纯 ML-DSA 密钥（PKCS#8），不是 RFC 10073 复合证书。
- 上游原件与 SHA-256 清单见 [../上游原文/README.md](../上游原文/README.md)。

<!-- kb-navigation:start -->

- [混合套件配置.md](混合套件配置.md)

<!-- kb-navigation:end -->
