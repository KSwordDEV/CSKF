# 证书身份与运维

本专题拆解 Kubernetes 集群中证书的自动化生命周期与信任根运维：cert-manager 如何判定续期、准备与轮换私钥、等待并写入目标 Secret、通过 ACME 订单与挑战完成签发、按 ARI 调整续期建议，以及 trust-manager 如何汇总多个 CA 源、构建并分发信任束，处理 `Bundle` 向 `ClusterBundle` 的迁移。内容固定到 `cert-manager/cert-manager` 标签 `v1.22.0`（提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d`，Apache-2.0）、`cert-manager/trust-manager` 标签 `v0.26.0`（提交 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf`，Apache-2.0），官方文档取自 `cert-manager/website` 提交 `d9778b28e5664d7203f98407ed540e17db7d5b1d`（Apache-2.0），协议依据为归档的 RFC 8555、RFC 9773、RFC 8659、RFC 5280、RFC 8737、RFC 8738。所有行号均指上述固定提交的原文件。文档、源码摘录与中文注释分开保存；未在本机部署 Kubernetes 集群，未安装或运行 cert-manager、trust-manager、ACME 服务器，未执行 `kubectl`、`cmctl` 或运行检测规则。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：对象模型、签发到续期的调用链、续期时间与 ARI、密钥归属与分权、备份恢复销毁、应用重载、trust-manager 信任根迁移、失败条件、版本差异与常见误解 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文对应表、行号范围与复验方法 |
| [拆解注释/01-Certificate API与续期密钥字段注释.md](拆解注释/01-Certificate%20API与续期密钥字段注释.md) | `types_certificate.go`：`CertificateSpec` 的期限、续期、私钥轮换与密钥库字段，`CertificateStatus` 与 ARI 状态 |
| [拆解注释/02-续期时刻与触发策略注释.md](拆解注释/02-续期时刻与触发策略注释.md) | `renewaltime.go`、`policies.go`、`checks.go`、`gatherer.go`：续期时刻计算、时间窗裁剪、策略链与 ARI 输入 |
| [拆解注释/03-触发控制与密钥轮换注释.md](拆解注释/03-触发控制与密钥轮换注释.md) | `trigger_controller.go`、`keymanager_controller.go`：触发判定、失败退避与 `next-private-key` 临时 Secret 生命周期 |
| [拆解注释/04-Secret写入与ARI轮询注释.md](拆解注释/04-Secret写入与ARI轮询注释.md) | `issuing/internal/secret.go`、`readiness_controller.go`：目标 Secret 数据键、模板、密钥库与 ARI 轮询、`status.renewalTime` 维护 |
| [拆解注释/05-trust-manager信任束与迁移注释.md](拆解注释/05-trust-manager信任束与迁移注释.md) | `source.go`、`target.go`、`bundle.go`、`bundle_controller.go`、`types_cluster_bundle.go`：信任源、目标写入与 `Bundle`→`ClusterBundle` 迁移 |
| [检测映射.md](检测映射.md) | Kubernetes 审计、Event、状态快照、Secret 哈希、控制器日志、网络与离线扫描等观测点，判据组合，Sigma/YARA/Suricata 方向，盲区与隔离环境验证设计 |
| [上游原文/README.md](上游原文/README.md) | 固定提交、许可、选取与排除范围、校验方式与版本差异 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 45 个上游文件的 SHA-256 清单 |
| [来源说明](../../参考资料/来源说明/红队与对抗/证书身份与运维.md) | 已归档来源、许可依据、未复制来源、校验结果、未执行声明与已知缺口 |
| [PKI异常检测映射.md](PKI异常检测映射.md) | PKI 证书名称约束、CRL/OCSP 吊销、AD CS 模板与证书滥用及 CT 偏差检测映射（证据状态：文档核对） |
| [密评合规/README.md](密评合规/README.md) | 密评合规要求对照与算法/密钥核查卡目录（含密评核查项与合规要求两卡） |
| [后量子迁移/README.md](后量子迁移/README.md) | 后量子迁移 HNDL 检测映射与迁移盘点基线卡目录 |
| [密钥治理/README.md](密钥治理/README.md) | NIST SP 800-57/131A 与 Vault 1.19、PKCS#11 的密钥生命周期与仪式检测映射及只读基线卡目录（B-DEEP-091） |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 节，建立 `Certificate`、`CertificateRequest`、`Issuer`、`Order`、`Challenge`、目标 Secret 与临时 Secret 的关系，以及一次签发到续期的控制器流转。
2. 按 [拆解注释/README.md](拆解注释/README.md) 的对应表读第 01、02、03 篇，对照 `Certificate` API 字段、`RenewalTime` 计算、策略链顺序与 Trigger/Keymanager 的行为。
3. 读第 04 篇和主文第 2.6、3.4、5、6 节，核对写入 Secret 的键、模板与密钥库口令、ARI 轮询与 `status.renewalTime` 的维护，以及备份、恢复、销毁和应用重载的边界。
4. 读第 05 篇和主文第 7 节，确认 trust-manager 四类信任源、目标对象更新与 `Bundle` 迁移到 `ClusterBundle` 的路径。
5. 读 [检测映射.md](检测映射.md)，把 Kubernetes 审计、Event、状态字段、Secret 哈希与网络/离线扫描对应起来；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、官方文档与 RFC 均按固定版本取得并保留原始字节，SHA-256 清单已核对。所有函数、分支、字段与行号描述来自静态阅读。
- **未执行**：未部署 Kubernetes 集群，未安装、编译或启动 cert-manager、trust-manager、ACME 服务器或本地 CA，未创建或修改任何 Kubernetes 资源，未执行 `kubectl`、`cmctl`、`openssl` 命令，未运行 Sigma、YARA、Suricata 规则，也未执行检测映射中的验证步骤。
- **未实测**：检测映射中的审计字段、事件留存时间、网络可见性与规则命中效果需在隔离环境核对；文中标注“方向”的规则片段不是已发布规则。续期时序、ARI 轮询在网络抖动下的表现与信任束传播延迟均未在集群验证。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [cert-manager/cert-manager](https://github.com/cert-manager/cert-manager) | 标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d` | Apache-2.0（`LICENSE` 随附） | [上游原文/cert-manager](上游原文/cert-manager/LICENSE) 下 19 个源码、文档与许可文件 |
| [cert-manager/trust-manager](https://github.com/cert-manager/trust-manager) | 标签 `v0.26.0`，提交 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf` | Apache-2.0（`LICENSE` 随附） | [上游原文/trust-manager](上游原文/trust-manager/LICENSE) 下 11 个源码、文档与许可文件 |
| [cert-manager/website](https://github.com/cert-manager/website) | `master` 分支提交 `d9778b28e5664d7203f98407ed540e17db7d5b1d` | Apache-2.0（`LICENSE` 随附） | [上游原文/cert-manager-website](上游原文/cert-manager-website/LICENSE) 下 9 个主线文档与许可文件 |
| RFC 8555、9773、8659、5280、8737、8738 | RFC Editor 纯文本（编号即版本，无 Git 提交；见上游原文说明） | IETF Trust 文档条款（BCP 78）；代码组件许可：RFC 8555/8659/8737/8738 为 Simplified BSD，RFC 9773 为 Revised BSD，RFC 5280 为 2008 年版权声明 | [上游原文/RFC8555](上游原文/RFC8555/rfc8555.txt) 等 6 个目录各 1 个文件 |
| 本库补写的机制文、注释与检测映射 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头保留原样，包括 `cert-manager` 与 `trust-manager` 各源文件头部及 `LICENSE` 中的版权声明。取得日期均为 2026-12-21（固定提交原文与 RFC 文本）。

## 相邻目录

- 上级：[身份权限](../README.md)
- 相关专题：[ADCS 与 PKI 攻击](../凭据获取与身份攻击/ADCS与PKI攻击/README.md)、[Kubernetes 攻击面](../../云与容器/容器与云原生/Kubernetes攻击面/README.md)、[Kubernetes 安全工程](../../云与容器/Kubernetes安全工程/README.md)、[Secret 安全配置](../../云与容器/Kubernetes安全工程/官方安全文档/Secret安全配置/README.md)
- 来源登记：[证书身份与运维](../../参考资料/来源说明/红队与对抗/证书身份与运维.md)
- 检测规则与日志：[Sigma 规则](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../检测响应/Suricata流量检测/README.md)、[审计日志](../../检测响应/审计日志/README.md)、[日志分析](../../检测响应/日志分析/README.md)

## 出处

- 上游仓库：<https://github.com/cert-manager/cert-manager>，标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d`；<https://github.com/cert-manager/trust-manager>，标签 `v0.26.0`，提交 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf`；<https://github.com/cert-manager/website>，提交 `d9778b28e5664d7203f98407ed540e17db7d5b1d`。取得日期 2026-12-21，许可均为 Apache-2.0。
- RFC 文本：<https://www.rfc-editor.org/rfc/rfc8555.txt>、<https://www.rfc-editor.org/rfc/rfc9773.txt>、<https://www.rfc-editor.org/rfc/rfc8659.txt>、<https://www.rfc-editor.org/rfc/rfc5280.txt>、<https://www.rfc-editor.org/rfc/rfc8737.txt>、<https://www.rfc-editor.org/rfc/rfc8738.txt>，取得日期 2026-12-21。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
