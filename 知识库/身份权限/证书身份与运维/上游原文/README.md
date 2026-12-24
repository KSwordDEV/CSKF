# 证书生命周期与信任根运维：上游原文归档说明

取得日期：2026-12-21。本目录保存「证书生命周期与信任根运维」专题选定的 cert-manager、trust-manager 固定提交源码与官方文档、六份 RFC 全文，以及三份许可证原文，供离线核对。所有 GitHub 文件均从对应固定提交的仓库压缩包导出，按上游相对路径原样保存，未改写内容；单文件均小于 5 MB。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `cert-manager/` | [cert-manager/cert-manager](https://github.com/cert-manager/cert-manager)，标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d` | Apache-2.0（`LICENSE`） | 19 |
| `trust-manager/` | [cert-manager/trust-manager](https://github.com/cert-manager/trust-manager)，标签 `v0.26.0`，提交 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf` | Apache-2.0（`LICENSE`） | 11 |
| `cert-manager-website/` | [cert-manager/website](https://github.com/cert-manager/website)，`master` 分支提交 `d9778b28e5664d7203f98407ed540e17db7d5b1d` | Apache-2.0（`LICENSE`） | 9 |
| `RFC8555/` | [RFC 8555](https://www.rfc-editor.org/rfc/rfc8555.txt)，2019-03，Standards Track，ACME | IETF Trust 文档条款（BCP 78）；代码组件 Simplified BSD License | 1 |
| `RFC9773/` | [RFC 9773](https://www.rfc-editor.org/rfc/rfc9773.txt)，2025-06，Standards Track，ACME ARI 扩展 | IETF Trust 文档条款（BCP 78）；代码组件 Revised BSD License | 1 |
| `RFC8659/` | [RFC 8659](https://www.rfc-editor.org/rfc/rfc8659.txt)，2019-11，Standards Track，DNS CAA（废止 RFC 6844） | IETF Trust 文档条款（BCP 78）；代码组件 Simplified BSD License | 1 |
| `RFC5280/` | [RFC 5280](https://www.rfc-editor.org/rfc/rfc5280.txt)，2008-05，Standards Track，X.509 PKIX 证书与 CRL 配置文件 | IETF Trust 文档条款（BCP 78，2008 年版权声明；全文未单列代码组件许可） | 1 |
| `RFC8737/` | [RFC 8737](https://www.rfc-editor.org/rfc/rfc8737.txt)，2020-02，Standards Track，ACME TLS-ALPN-01 挑战 | IETF Trust 文档条款（BCP 78）；代码组件 Simplified BSD License | 1 |
| `RFC8738/` | [RFC 8738](https://www.rfc-editor.org/rfc/rfc8738.txt)，2020-02，Standards Track，ACME IP 标识符验证 | IETF Trust 文档条款（BCP 78）；代码组件 Simplified BSD License | 1 |

合计 45 个内容文件、1,299,880 字节，最大单文件 352,580 字节（`RFC5280/rfc5280.txt`）。上表数量只计原文、源码、文档、许可与 README，不计本说明和 `SHA256SUMS.txt`。

## 选取范围

### cert-manager v1.22.0（19 个文件）

```text
cert-manager/LICENSE
cert-manager/README.md
cert-manager/pkg/apis/certmanager/v1/types_certificate.go
cert-manager/pkg/apis/certmanager/v1/types_certificaterequest.go
cert-manager/pkg/apis/acme/v1/types_order.go
cert-manager/pkg/apis/acme/v1/types_challenge.go
cert-manager/pkg/apis/acme/v1/types_issuer.go
cert-manager/internal/controller/certificates/policies/policies.go
cert-manager/internal/controller/certificates/policies/checks.go
cert-manager/internal/controller/certificates/policies/gatherer.go
cert-manager/pkg/util/pki/renewaltime.go
cert-manager/pkg/controller/certificates/trigger/trigger_controller.go
cert-manager/pkg/controller/certificates/keymanager/keymanager_controller.go
cert-manager/pkg/controller/certificates/issuing/internal/secret.go
cert-manager/pkg/controller/certificates/issuing/issuing_controller.go
cert-manager/pkg/controller/certificates/readiness/readiness_controller.go
cert-manager/pkg/controller/acmeorders/sync.go
cert-manager/pkg/controller/acmechallenges/sync.go
cert-manager/pkg/acme/util.go
```

- `types_certificate.go`：`Certificate` API、`CertificateSpec` 的 `duration`、`renewBefore`、`renewBeforePercentage`、`renewal`（含 `windows`）、`privateKey.rotationPolicy`、密钥编码、算法与大小默认值、密钥库格式、`additionalOutputFormats`、`status.renewalTime` 与 ARI 状态结构。
- `types_certificaterequest.go`：`CertificateRequest` 规格与状态，对应 CSR 与签发请求两阶段。
- `types_order.go`、`types_challenge.go`、`types_issuer.go`：ACME 订单（含 ARI `replaces` 字段）、授权与挑战、Issuer 级 `renewalInfoSource` 等配置。
- `policies.go`、`checks.go`、`gatherer.go`：续期触发策略链、各项检查函数、触发判定所需输入（含 ARI 续期信息）的收集。
- `renewaltime.go`：默认续期时间、固定提前量、百分比续期、续期窗口与 ARI 随机窗口计算。
- `trigger_controller.go`：Trigger 控制器的续期判定、失败退避、RenewalTime 重排与写回 `Issuing` 条件。
- `keymanager_controller.go`：`next-private-key` 临时 Secret 的生命周期、`Never`/`Always` 轮换策略下的密钥复用、替换与不匹配告警。
- `secret.go`、`issuing_controller.go`：签发完成后写入目标 Secret 的数据键、`SecretTemplate`、密钥库输出、默认密钥库口令、服务端 Apply 方式，以及 Issuing 控制器流程。
- `readiness_controller.go`：Ready 条件与 `status.renewalTime` 等状态字段的维护。
- `acmeorders/sync.go`、`acmechallenges/sync.go`：ACME 订单状态机、挑战求解与重试、证书链选择、ARI 相关错误处理。
- `util.go`：按 Issuer 配置判断是否启用 ARI 的小型辅助函数。

未复制的其余控制器、cainjector、webhook、CLI、测试、图表与构建文件不在本专题源码引用范围内。

### trust-manager v0.26.0（11 个文件）

```text
trust-manager/LICENSE
trust-manager/README.md
trust-manager/pkg/apis/trustmanager/v1alpha2/types_cluster_bundle.go
trust-manager/pkg/apis/trust/v1alpha1/types_bundle.go
trust-manager/pkg/bundle/controller.go
trust-manager/pkg/bundle/internal/source/source.go
trust-manager/pkg/bundle/internal/target/target.go
trust-manager/pkg/bundle/bundle.go
trust-manager/pkg/bundle/controller/bundle_controller.go
trust-manager/pkg/util/cert_pool.go
trust-manager/pkg/webhook/validation.go
```

- `types_cluster_bundle.go`、`types_bundle.go`：`ClusterBundle`（v1alpha2）与 `Bundle`（v1alpha1）API，包含 `sources`、`useDefaultCAs`、`target`（ConfigMap/Secret、PKCS12）、格式与元数据字段。
- `source.go`：内联、默认 CA、ConfigMap、Secret 四类信任源的读取与证书池构建。
- `target.go`：目标 ConfigMap/Secret 的哈希判定、差异检测与服务端 Apply 补丁。
- `bundle.go`、`controller.go`、`bundle_controller.go`：`Bundle` 调和循环、命名空间选择、`Bundle` 到 `ClusterBundle` 的转换与条件回写。
- `cert_pool.go`、`validation.go`：证书池拼接与 API 校验。
- `README.md`：默认 CA 包基于 Debian `ca-certificates` 的说明与示例 Bundle。

上游 `pkg/bundle` 与 `cmd` 的其余文件、测试、镜像与部署清单未复制。

### cert-manager 官网文档快照（9 个文件）

```text
cert-manager-website/LICENSE
cert-manager-website/content/docs/usage/certificate.md
cert-manager-website/content/docs/concepts/acme-orders-challenges.md
cert-manager-website/content/docs/devops-tips/backup.md
cert-manager-website/content/docs/devops-tips/threat-modelling.md
cert-manager-website/content/docs/installation/best-practice.md
cert-manager-website/content/docs/trust/trust-manager/README.md
cert-manager-website/content/docs/releases/release-notes/release-notes-1.22.md
cert-manager-website/content/docs/releases/upgrading/upgrading-1.21-1.22.md
```

覆盖 `Certificate` 的签发触发、续期策略与续期窗口、临时证书、私钥轮换与 Secret 清理；ACME 订单与挑战概念；备份与恢复建议；安全威胁建模；安装最佳实践；trust-manager 使用说明；v1.22 发布说明与 v1.21→v1.22 升级说明。

固定提交的官网仓库同时包含 `content/v1.0-docs` 至 `content/v1.21-docs` 的历史版本目录，本次只取 `content/docs` 主线文档，未复制版本目录、旧发布说明、图片、前端组件与站点配置。

### RFC 全文（6 个文件）

```text
RFC8555/rfc8555.txt
RFC9773/rfc9773.txt
RFC8659/rfc8659.txt
RFC5280/rfc5280.txt
RFC8737/rfc8737.txt
RFC8738/rfc8738.txt
```

- RFC 8555：ACME 协议本体，账户、订单、授权、挑战、证书下载与错误结构。
- RFC 9773：ACME Renewal Information（ARI）扩展，续期信息端点、建议窗口、订单 `replaces` 字段与 CertID 形式。
- RFC 8659：DNS CAA，签发者授权记录与树遍历判定。
- RFC 5280：X.509 证书与 CRL 配置文件，基本约束、扩展、名称约束与路径验证。
- RFC 8737：ACME TLS-ALPN-01 挑战扩展（对照 cert-manager 支持范围）。
- RFC 8738：ACME IP 标识符验证扩展。

## 排除范围

- 未复制 `.git`、测试夹具、镜像、二进制、构建产物、图表与缓存；未整仓复制任何来源。
- 未复制任何私钥、真实证书、真实账户凭据或部署环境配置；文档中的域名、路径、标签与密码字符串均为上游公开示例或默认值。
- `RFC5280/rfc5280.txt` 为 2008 年格式文本，末尾版权声明只引用 BCP 78 与 AS IS 声明，未给出现行“代码组件”双许可段落；归档保持原文，不补写。
- 未把未归档的 Sigma/YARA/Suricata 规则保存为本目录文件，检测映射中只作方向说明。

## 校验方式与结果

在 `上游原文/` 目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

`SHA256SUMS.txt` 为除本说明与自身外的 45 个归档文件记录 SHA-256（相对路径、两空格分隔、UTF-8 无 BOM），逐行复算 45/45 一致。

GitHub 来源的三个仓库均按固定提交的 tarball 导出，解压根目录名与提交哈希一致；写入前后逐文件字节比对一致。RFC 文本直接取自 RFC Editor 对应编号的 `.txt` 文件，无上游 Git 提交可固定，以本目录校验和标识保存版本。

## 版本与许可差异

- cert-manager v1.22.0 起，ECDSA 默认曲线由 P-256 改为 P-384、ECDSA/Ed25519 默认不再请求 `key encipherment`，`privateKey.rotationPolicy` 的默认值历史上由 `Never` 改为 `Always`（v1.18.0 起）；源码注释与升级文档保留这些变化，本专题按“固定版本事实”分别记录，不把旧默认值当作当前默认。
- 官网固定提交的 `content/docs` 是主线文档树，仓库内版本化快照目录最高为 `v1.21-docs`；README 与升级说明中的版本行为以 v1.22.0 源码为准，官网文档只作官方说明的固定快照。
- cert-manager、trust-manager 与官网仓库的 `LICENSE` 正文均为 Apache-2.0；三份 `LICENSE` 随各自目录保存，未合并或改写。
- 六份 RFC 的正文版权与代码组件许可为不同层：RFC 8555、8659、8737、8738 的代码组件为 Simplified BSD License，RFC 9773 为 Revised BSD License，RFC 5280 为 BCP 78 下的 2008 年版权声明；归档仅保存 RFC Editor 纯文本全文。

<!-- kb-navigation:start -->

- [RFC5280/](RFC5280/)
- [RFC8555/](RFC8555/)
- [RFC8659/](RFC8659/)
- [RFC8737/](RFC8737/)
- [RFC8738/](RFC8738/)
- [RFC9773/](RFC9773/)
- [cert-manager/](cert-manager/README.md)
- [cert-manager-website/](cert-manager-website/)
- [trust-manager/](trust-manager/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
