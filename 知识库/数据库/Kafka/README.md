# Kafka 身份认证、访问控制与授权审计

本专题拆解 Apache Kafka 4.4.0 在传输层与协议层的身份认证、授权判定与授权审计：监听器与安全协议如何划分信任边界，`KafkaPrincipal` 如何从 TLS 证书或 SASL 交换中派生，SASL 握手与重认证状态机如何推进，PLAIN 与 SCRAM 服务端如何校验口令或挑战响应，TLS 双向认证与 `ssl.principal.mapping.rules` 如何映射主体，`Authorizer` 接口与 `StandardAuthorizer` 如何在元数据日志上维护 ACL，`StandardAuthorizerData` 如何按资源名反序索引完成判定并把结果写入 `kafka.authorizer.logger`，以及委托令牌如何以 HMAC-SHA512 共享密钥和 SCRAM 凭据的形式签发、续期、过期与轮换。内容固定到 `apache/kafka` 标签 `4.4.0`（提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，Apache-2.0），官方安全文档、示例配置与 `log4j2.yaml` 均取自同一提交。所有行号均指上述固定提交的原文件。文档、源码摘录与中文注释分开保存；未在本机编译、安装或启动 Kafka、KRaft 控制器、客户端或任何集群，未执行 `kafka-*` 脚本、检测规则或任何载荷。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：安全模型与监听器边界、主体模型与映射、SASL 握手与重认证、PLAIN/SCRAM 校验与凭据存储、TLS 双向认证与动态重配置、Authorizer 接口与 StandardAuthorizer、ACL 判定算法与审计日志、委托令牌、配置与密钥管理、版本差异与常见误解、失败条件与排查 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件对照表、覆盖行范围与复验方法 |
| [拆解注释/01-SASL握手与连接认证注释.md](拆解注释/01-SASL握手与连接认证注释.md) | `SaslServerAuthenticator.java`、`SecurityProtocol.java`、`BrokerSecurityConfigs.java`：安全协议枚举、SASL 状态机、握手与 `SASL_AUTHENTICATE`、失败消息处理、重认证约束、主体缓存与相关默认值 |
| [拆解注释/02-SCRAM凭据与服务端校验注释.md](拆解注释/02-SCRAM凭据与服务端校验注释.md) | `ScramSaslServer.java`、`ScramServerCallbackHandler.java`、`ScramMechanism.java`、`ScramFormatter.java`、`ScramCredentialUtils.java`、`ScramCredentialData.java`、`ScramControlManager.java`、`PlainSaslServer.java`：SCRAM 挑战响应、凭据派生与持久化、迭代次数校验、增删改凭据的控制器路径，以及 PLAIN 对照 |
| [拆解注释/03-TLS双向认证与主体映射注释.md](拆解注释/03-TLS双向认证与主体映射注释.md) | `DefaultSslEngineFactory.java`、`SslFactory.java`、`SslPrincipalMapper.java`、`SslConfigs.java`：密钥库/信任库加载、PEM 约束、`ssl.client.auth` 三态、端点识别、动态重配置兼容性校验与 DN→主体映射规则 |
| [拆解注释/04-Authorizer接口与StandardAuthorizer注释.md](拆解注释/04-Authorizer接口与StandardAuthorizer注释.md) | `Authorizer.java`、`StandardAuthorizer.java`、`StandardAcl.java`、`AclCache.java`、`AclEntry.java`、`AclBinding.java`、`ResourcePattern.java`、`ResourceType.java`、`PatternType.java`、`AclOperation.java`、`AclPermissionType.java`：插件接口契约、启动就绪、不可变 ACL 缓存、排序与资源/操作枚举、按资源类型的操作集合 |
| [拆解注释/05-ACL判定与授权审计注释.md](拆解注释/05-ACL判定与授权审计注释.md) | `StandardAuthorizerData.java`、`DelegationTokenManager.java`、`DelegationTokenControlManager.java`、`DelegationTokenManagerConfigs.java`、`DelegationTokenData.java`、`log4j2.yaml`：判定顺序、反序索引扫描、隐含权限、结果合成、审计消息格式与级别、指标，以及委托令牌的签发/续期/过期与 HMAC→SCRAM 凭据派生 |
| [检测映射.md](检测映射.md) | 授权日志、请求日志、broker/controller 日志、指标、配置基线、元数据日志与网络/TLS 层观测点，判据组合，Sigma/YARA/Suricata 方向，盲区与隔离环境验证设计 |
| [上游原文/README.md](上游原文/README.md) | 固定提交、许可、选取与排除范围、分组体量、校验方式与版本差异 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 48 个上游文件的 SHA-256 清单 |
| [来源说明](../../参考资料/来源说明/红队与对抗/Kafka身份认证与访问控制.md) | 已归档来源、许可依据、未复制来源、校验结果、未执行声明与已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1 节，建立默认关闭的安全姿态、四类安全协议、客户端/跨 broker/控制器监听器的信任边界，以及 KRaft 下 `Envelope` 转发与主体序列化的约束。
2. 读第 2、3 节并对照 [拆解注释/01-SASL握手与连接认证注释.md](拆解注释/01-SASL握手与连接认证注释.md)，确认 `KafkaPrincipal` 的字段与派生规则、SASL 状态机从 `INITIAL_REQUEST` 到 `COMPLETE`/`FAILED` 的路径、`SaslAuthenticate` 版本开关、错误消息脱敏与重认证不可换主体/换机制的限制。
3. 读第 4 节并对照 [拆解注释/02-SCRAM凭据与服务端校验注释.md](拆解注释/02-SCRAM凭据与服务端校验注释.md)，核对 SCRAM 的盐、迭代次数、`StoredKey`/`ServerKey` 派生、服务端 nonce 与 proof 校验、凭据在元数据日志中的字段与 `kafka-configs.sh` 写入路径，并对照 PLAIN 的差异。
4. 读第 5 节并对照 [拆解注释/03-TLS双向认证与主体映射注释.md](拆解注释/03-TLS双向认证与主体映射注释.md)，核对 `ssl.client.auth` 三态对 `SSLEngine` 的影响、PEM 与 JKS/PKCS12 的约束、信任库口令缺省时的行为、动态重配置边界与 `SslPrincipalMapper` 的“首条命中即停”规则。
5. 读第 6～8 节并对照 [拆解注释/04-Authorizer接口与StandardAuthorizer注释.md](拆解注释/04-Authorizer接口与StandardAuthorizer注释.md)、[拆解注释/05-ACL判定与授权审计注释.md](拆解注释/05-ACL判定与授权审计注释.md)，核对判定顺序（super users → 加载未完成 → ACL 查找）、反序资源名扫描与通配符处理、隐含 `DESCRIBE`/`DESCRIBE_CONFIGS` 的适用范围、`allow.everyone.if.no.acl.found` 的真实作用域，以及审计日志的字段、级别条件与 `logIfAllowed`/`logIfDenied` 的含义。
6. 读第 9 节与 [检测映射.md](检测映射.md)，把审计日志、请求日志、指标、配置基线与元数据层的变化对应起来；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、官方文档与示例配置均按固定版本取得并保留原始字节，SHA-256 清单已逐项复算。所有类、方法、分支、字段、默认值与行号描述来自静态阅读。
- **未执行**：未安装、编译或启动 Kafka broker、KRaft controller、客户端或任何脚本；未执行 `kafka-storage.sh`、`kafka-configs.sh`、`kafka-acls.sh`、`kafka-delegation-tokens.sh`；未运行 Sigma、YARA、Suricata 规则，也未执行检测映射中的验证步骤。
- **未实测**：授权判定在不同 ACL 规模下的耗时、反序索引扫描的真实成本、审计日志吞吐、认证失败的日志落点与留存、动态重配置在滚动升级中的实际行为、委托令牌轮换期间在途连接的存活时间、网络层对 SASL/TLS 的可见性均未在集群验证。文中标注“方向”的规则片段不是已发布规则。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [apache/kafka](https://github.com/apache/kafka) | 标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d` | Apache-2.0（`LICENSE` 与 `NOTICE` 随附） | [上游原文/kafka-4.4.0](上游原文/kafka-4.4.0/LICENSE) 下 48 个源码、文档、配置与许可文件 |
| 本库补写的机制文、注释与检测映射 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头保留原样，包括各 Java 源文件的 Apache 许可头、`docs/` 文件的 ASF 许可注释与 `LICENSE`/`NOTICE`。取得日期为 2026-12-21。

## 相邻目录

- 上级：[数据库](../README.md)
- 同板块产品：[PostgreSQL](../PostgreSQL/README.md)、[Redis](../Redis/README.md)、[MongoDB](../MongoDB/README.md)、[SQLite](../SQLite/README.md)
- 相关专题：[授权策略](../../身份权限/授权策略/README.md)、[最小权限](../../身份权限/最小权限/README.md)、[证书身份与运维](../../身份权限/证书身份与运维/README.md)、[Kubernetes 权限](../../云与容器/Kubernetes权限/README.md)、[Kubernetes 安全工程](../../云与容器/Kubernetes安全工程/README.md)
- 来源登记：[Kafka 身份认证与访问控制](../../参考资料/来源说明/红队与对抗/Kafka身份认证与访问控制.md)
- 检测规则与日志：[Sigma 规则](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../检测响应/Suricata流量检测/README.md)、[审计日志](../../检测响应/审计日志/README.md)、[日志分析](../../检测响应/日志分析/README.md)、[日志安全](../../检测响应/日志安全/README.md)

## 出处

- 上游仓库：<https://github.com/apache/kafka>，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，取得日期 2026-12-21，许可 Apache-2.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
