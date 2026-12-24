# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得，未部署、未运行 cert-manager 或 trust-manager、未执行任何载荷或检测规则。代码块保留上游原文（节选），`//` 后中文为本库补写注释；行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `cert-manager/cert-manager`，标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d`，许可 Apache-2.0；
- `cert-manager/trust-manager`，标签 `v0.26.0`，提交 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf`，许可 Apache-2.0。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单与 SHA-256 见 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围 | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-Certificate API与续期密钥字段注释.md](01-Certificate%20API与续期密钥字段注释.md) | `pkg/apis/certmanager/v1/types_certificate.go` | L170-219、L252-303、L359-438、L440-480、L519-670、L672-742、L861-909（节选） | `CertificateSpec` 的 `duration`/`renewBefore`/`renewBeforePercentage`/`renewal`；Secret 与签发目标；输出格式常量；`CertificatePrivateKey` 默认值、`rotationPolicy` 默认值变化与 P-384；JKS/PKCS12 口令字段与 profile；续期策略与时间窗；`CertificateStatus`（`renewalTime`、`Issuing`、`nextPrivateKeySecretName`、失败计数）与 ARI 状态 |
| 02 | [02-续期时刻与触发策略注释.md](02-续期时刻与触发策略注释.md) | `pkg/util/pki/renewaltime.go`、`internal/controller/certificates/policies/policies.go`、`internal/controller/certificates/policies/checks.go`、`internal/controller/certificates/policies/gatherer.go` | renewaltime L51-158、L166-221；policies L28-85；checks L259-349；gatherer L326-355（节选） | `RenewalTime` 的“错误不丢时刻”契约、ARI 优先与随机取点、提前量优先级与百分比防溢出、时间窗裁剪与回退；策略链顺序与短路；`CurrentCertificateNearingExpiry` 的 ARI 门限与 `WindowError`；`ARIRenewalInfo` 的 CertID 注入条件 |
| 03 | [03-触发控制与密钥轮换注释.md](03-触发控制与密钥轮换注释.md) | `pkg/controller/certificates/trigger/trigger_controller.go`、`pkg/controller/certificates/keymanager/keymanager_controller.go` | trigger L171-282、L304-413；keymanager L141-313（节选） | Trigger 的 `Issuing` 跳过、同 Secret 归属判定、失败指数退避（默认 1h–32h）、`status.renewalTime` 重排、`WindowError` 降级、ML-DSA 门控与写 `Issuing=True`；Keymanager 的运行时默认、`next-private-key` 临时 Secret 生命周期、`Never` 的复用与 `CannotRegenerateKey`/`ReusedLegacyKey` 告警、`Always` 生成新密钥 |
| 04 | [04-Secret写入与ARI轮询注释.md](04-Secret写入与ARI轮询注释.md) | `pkg/controller/certificates/issuing/internal/secret.go`、`pkg/controller/certificates/readiness/readiness_controller.go` | secret L41-67、L95-143、L153-246、L248-388；readiness L241-315、L348-521（节选） | 默认密钥库口令常量与 ownerReference 开关、服务端 Apply（`Force: true`）、`tls.key`/`tls.crt`/`ca.crt` 与模板/注解写入顺序、已有 Secret 类型保留、JKS/PKCS12 口令来源与文件、附加输出格式；readiness 的 `status.renewalTime`、ARI 抓取/轮询间隔与抖动、CertID 陈旧判定、窗口持久化与 `lastError` |
| 05 | [05-trust-manager信任束与迁移注释.md](05-trust-manager信任束与迁移注释.md) | `pkg/bundle/internal/source/source.go`、`pkg/bundle/internal/target/target.go`、`pkg/bundle/bundle.go`、`pkg/bundle/controller/bundle_controller.go`、`pkg/apis/trustmanager/v1alpha2/types_cluster_bundle.go` | source L42-280；target L62-298、L389-464；bundle L86-208、L265-352；bundle_controller L52-168；types_cluster_bundle L64-142、L211-290（节选） | 四类信任源与证书池、ConfigMap/Secret 源与 `includeAllKeys` 限制；目标清理/Apply/`needsUpdate`、`TrustBundleHash` 输入、JKS/PKCS#12 二进制格式；命名空间选择器默认值与 `TargetNamespaces`；v1alpha1 `Bundle` 弃用与 v1alpha2 `ClusterBundle` 迁移/接管；与官网信任根迁移建议的对照 |

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（对象模型）、第 3.1～3.3 节（续期计算与时间窗）：对应 01、02。
- 第 2.1～2.3 节（触发、密钥准备、Issuing）：对应 02、03。
- 第 2.6 节（Secret 写入）、第 3.4 节（ARI 轮询与使用）：对应 04。
- 第 4 章（密钥归属、分权与密钥库口令）：对应 01、03、04。
- 第 5、6 章（备份/恢复/销毁、应用重载）：对应 03、04 及官方文档引文。
- 第 7 章（trust-manager 信任根分发与迁移）：对应 05。

## 复验方法

1. 在仓库根用固定提交与上游路径比对：`git -C <上游克隆> show 33474b711d73750e9b912e0a4f5daf22cb9aff4d:<路径>`（cert-manager）或 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf:<路径>`（trust-manager）与 `上游原文/...` 下同名文件比对；或直接按 `上游原文/SHA256SUMS.txt` 校验原文未被改动。
2. 本目录代码块是节选，含省略号与少量排版调整；逐行核对以 `上游原文/` 文件为准。注释中提到的行号均可在对应原文的该行附近找到对应语句。
3. 注释中的行为判断仅来自静态代码阅读；涉及实际时序、事件触发次数、ACME 服务器交互、Kubernetes 准入校验与告警效果的内容均未实测，已在主文第 11 章统一标注。

<!-- kb-navigation:start -->

- [01-Certificate API与续期密钥字段注释.md](01-Certificate%20API与续期密钥字段注释.md)
- [02-续期时刻与触发策略注释.md](02-续期时刻与触发策略注释.md)
- [03-触发控制与密钥轮换注释.md](03-触发控制与密钥轮换注释.md)
- [04-Secret写入与ARI轮询注释.md](04-Secret写入与ARI轮询注释.md)
- [05-trust-manager信任束与迁移注释.md](05-trust-manager信任束与迁移注释.md)

<!-- kb-navigation:end -->
