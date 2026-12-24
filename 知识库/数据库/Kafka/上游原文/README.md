# 上游原文：Apache Kafka 4.4.0（固定提交）

本目录保存专题 [Kafka 身份认证、访问控制与授权审计](../README.md) 引用的上游文件原件。

## 固定版本与许可

- 上游仓库：<https://github.com/apache/kafka>
- 标签：`4.4.0`
- 提交：`1156b2752aaa28eafc0b4c4d387e63356793268d`（提交信息 `Bump version to 4.4.0`，提交时间 2026-10-06；由 GitHub 的 `apache/kafka` 标签 Atom feed 核对）
- 取得日期：2026-12-21；下载方式：`https://codeload.github.com/apache/kafka/tar.gz/refs/tags/4.4.0` 源码压缩包，解压根目录 `kafka-4.4.0/`
- 许可：Apache License 2.0，`kafka-4.4.0/LICENSE` 与 `kafka-4.4.0/NOTICE` 原文随附；各源文件头的 Apache 许可声明与 `docs/` 文件的 ASF 许可注释保持原样

## 选取范围与存放规则

- 只选取与身份认证、传输层双向认证、主体映射、ACL 数据模型、`StandardAuthorizer` 判定与审计、SCRAM 凭据存储、委托令牌直接相关的 Java 源文件，以及同提交的安全/配置文档、默认 `log4j2.yaml`、根目录 `LICENSE`、`NOTICE`、`README.md`。未复制整仓，也未检出 Git 历史。
- 文件按仓库相对路径原样存放于 `上游原文/kafka-4.4.0/` 下（例如 `clients/src/main/java/org/apache/kafka/common/security/authenticator/SaslServerAuthenticator.java`），字节未做任何修改。
- 本库的中文注释、机制说明与检测映射全部另页写在本专题的 `机制与源码拆解.md`、`拆解注释/*.md` 与 `检测映射.md`，不改动上游文件。
- 已排除：GSSAPI/Kerberos、OAUTHBEARER 的服务端与客户端实现源码（`SaslClientAuthenticator`、`OAuthBearer*`、`Kerberos*` 等）；网络层（`SocketServer`、`Processor`、`Selector`、`ChannelBuilders`）与请求分发层（`KafkaApis`、`RequestChannel`、`ApiKeys`）；`DefaultKafkaPrincipalBuilder`/`KafkaPrincipalBuilder`/`KafkaPrincipalSerde` 接口源文件；`CidrUtils`、`SecurityUtils` 等工具类；`StandardAuthorizer` 的 `ClusterMetadataAuthorizer`/`AclMutator` 接口；`ScramMessages` 之外的消息封装与客户端实现；测试、脚本 `bin/*.sh`、构建文件、其他 `docs/` 页面与配置文件。涉及这些未归档部分的描述只在官方文档或已归档调用点可见的范围内给出，并明确标注未归档。
- 未复制的原因与替代依据：上述排除项与专题主线（认证握手与主体、TLS 与映射、ACL 判定与审计、SCRAM/委托令牌凭据）间接相关或体量超出本次范围；`docs/security/*.md` 与 `authorization-and-acls.md` 已提供官方口径的配置与流程说明，`ServerConfigs.java`、`BrokerSecurityConfigs.java`、`SslConfigs.java`、`SaslConfigs.java` 提供默认值与约束。

## 文件清单与分组体量

共 48 个内容文件、569,885 字节；单文件最大 `docs/security/authentication-using-sasl.md`（49,688 字节），均小于 5 MB。

| 分组 | 文件数 | 字节 | 内容 |
| --- | --- | --- | --- |
| 根目录 | 3 | 26,778 | `LICENSE`、`NOTICE`、`README.md` |
| `docs/security/` | 7 | 145,073 | 安全总览、安全模型、监听器、SASL、SSL、ACL、运行中集群滚动启用安全特性 |
| `docs/configuration/` | 1 | 7,043 | 配置提供者（`DirectoryConfigProvider`/`EnvVarConfigProvider`/`FileConfigProvider`） |
| `config/` | 1 | 5,583 | 默认 `log4j2.yaml`（`AuthorizerAppender`、`RequestAppender` 与各 logger 级别） |
| `clients/` | 24 | 277,273 | 安全协议/主体/配置定义、ACL 资源枚举、`Authorizer` 接口、SASL 服务端与 SCRAM/PLAIN、SSL 引擎工厂与主体映射 |
| `server/` | 1 | 4,000 | `AclEntry`（按资源类型的操作集合与错误码） |
| `metadata/` | 8 | 78,618 | `StandardAuthorizer` 及数据/缓存/ACL 记录、`ScramControlManager`、`DelegationTokenControlManager`、`ScramCredentialData`、`DelegationTokenData` |
| `server-common/` | 3 | 25,517 | `DelegationTokenManager`、`DelegationTokenManagerConfigs`、`ServerConfigs`（`authorizer.class.name` 默认值等） |

逐文件清单（路径相对 `kafka-4.4.0/`，行数为 Python 按行统计）：

| 文件 | 行数 | 字节 |
| --- | --- | --- |
| `LICENSE` | 202 | 11,358 |
| `NOTICE` | 15 | 707 |
| `README.md` | 362 | 14,713 |
| `config/log4j2.yaml` | 162 | 5,583 |
| `docs/configuration/configuration-providers.md` | 169 | 7,043 |
| `docs/security/authentication-using-sasl.md` | 882 | 49,688 |
| `docs/security/authorization-and-acls.md` | 2,757 | 41,405 |
| `docs/security/encryption-and-authentication-using-ssl.md` | 345 | 24,921 |
| `docs/security/incorporating-security-features-in-a-running-cluster.md` | 98 | 4,142 |
| `docs/security/listener-configuration.md` | 102 | 7,306 |
| `docs/security/security-model.md` | 169 | 15,499 |
| `docs/security/security-overview.md` | 43 | 2,112 |
| `clients/src/main/java/org/apache/kafka/common/acl/AclBinding.java` | 90 | 2,782 |
| `clients/src/main/java/org/apache/kafka/common/acl/AclOperation.java` | 181 | 4,445 |
| `clients/src/main/java/org/apache/kafka/common/acl/AclPermissionType.java` | 104 | 2,899 |
| `clients/src/main/java/org/apache/kafka/common/config/SaslConfigs.java` | 436 | 42,697 |
| `clients/src/main/java/org/apache/kafka/common/config/SslConfigs.java` | 173 | 14,268 |
| `clients/src/main/java/org/apache/kafka/common/config/internals/BrokerSecurityConfigs.java` | 225 | 23,992 |
| `clients/src/main/java/org/apache/kafka/common/resource/PatternType.java` | 124 | 4,141 |
| `clients/src/main/java/org/apache/kafka/common/resource/ResourcePattern.java` | 117 | 3,891 |
| `clients/src/main/java/org/apache/kafka/common/resource/ResourceType.java` | 124 | 3,137 |
| `clients/src/main/java/org/apache/kafka/common/security/auth/KafkaPrincipal.java` | 102 | 4,242 |
| `clients/src/main/java/org/apache/kafka/common/security/auth/SecurityProtocol.java` | 79 | 2,835 |
| `clients/src/main/java/org/apache/kafka/common/security/authenticator/SaslServerAuthenticator.java` | 728 | 38,593 |
| `clients/src/main/java/org/apache/kafka/common/security/authenticator/SaslServerCallbackHandler.java` | 79 | 3,277 |
| `clients/src/main/java/org/apache/kafka/common/security/plain/internals/PlainSaslServer.java` | 200 | 7,996 |
| `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramCredentialUtils.java` | 86 | 3,762 |
| `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramFormatter.java` | 193 | 8,335 |
| `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramMechanism.java` | 105 | 3,239 |
| `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramMessages.java` | 288 | 11,062 |
| `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramSaslServer.java` | 268 | 13,147 |
| `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramServerCallbackHandler.java` | 76 | 3,565 |
| `clients/src/main/java/org/apache/kafka/common/security/ssl/DefaultSslEngineFactory.java` | 589 | 25,664 |
| `clients/src/main/java/org/apache/kafka/common/security/ssl/SslFactory.java` | 536 | 25,717 |
| `clients/src/main/java/org/apache/kafka/common/security/ssl/SslPrincipalMapper.java` | 215 | 8,225 |
| `clients/src/main/java/org/apache/kafka/server/authorizer/Authorizer.java` | 299 | 15,362 |
| `server/src/main/java/org/apache/kafka/security/authorizer/AclEntry.java` | 75 | 4,000 |
| `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizer.java` | 256 | 10,096 |
| `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizerData.java` | 601 | 23,635 |
| `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAcl.java` | 100 | 4,370 |
| `metadata/src/main/java/org/apache/kafka/metadata/authorizer/AclCache.java` | 107 | 3,739 |
| `metadata/src/main/java/org/apache/kafka/metadata/ScramCredentialData.java` | 90 | 2,985 |
| `metadata/src/main/java/org/apache/kafka/metadata/DelegationTokenData.java` | 71 | 2,882 |
| `metadata/src/main/java/org/apache/kafka/controller/ScramControlManager.java` | 350 | 14,955 |
| `metadata/src/main/java/org/apache/kafka/controller/DelegationTokenControlManager.java` | 367 | 15,956 |
| `server-common/src/main/java/org/apache/kafka/security/DelegationTokenManager.java` | 129 | 5,392 |
| `server-common/src/main/java/org/apache/kafka/server/config/DelegationTokenManagerConfigs.java` | 88 | 5,416 |
| `server-common/src/main/java/org/apache/kafka/server/config/ServerConfigs.java` | 171 | 14,709 |

## 校验方式

- `SHA256SUMS.txt` 列出 48 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `kafka-4.4.0/clients/...`），两空格分隔、UTF-8 无 BOM、LF 换行；不包含本文件与校验文件自身。
- 生成后用 Python `hashlib.sha256` 逐项复算，48 个文件全部一致，0 个不匹配；写入前后与解压得到的源文件逐字节比对一致。
- 复验：在 `上游原文/` 目录下逐行比对清单，或 `sha256sum -c SHA256SUMS.txt`（路径按相对 `上游原文/` 解析）。上游原文未改动时任何哈希差异都说明文件被修改。

## 版本说明与限制

- 本目录只代表 `4.4.0` 标签的一个子集，不能当作 Kafka 全仓镜像；`README.md` 为仓库总览，不代表安全配置手册。
- 上游 `docs/security/*.md` 的正文与同提交代码在个别默认值展示上存在差异：例如 SSL 文档的“值得考虑的配置项”示例写 `ssl.enabled.protocols=TLSv1.2,TLSv1.1,TLSv1`（`encryption-and-authentication-using-ssl.md` L273），而 `SslConfigs.java` 的默认值为 `TLSv1.2,TLSv1.3`（L58）；`ssl.keystore.type` 的代码默认值为 `JKS`（L63），SSL 文档正文说明 `keytool` 自 Java 9 起默认生成 PKCS12 格式并建议命令显式指定（L33）。专题在相关处保留差异并以源码为准。
- 未归档的类（例如 `DefaultKafkaPrincipalBuilder`、`SaslClientAuthenticator`、`SocketServer`、`KafkaApis`）在正文中只按官方文档或已归档调用点描述，不给出其内部实现与行号。

<!-- kb-navigation:start -->

- [kafka-4.4.0/](kafka-4.4.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
