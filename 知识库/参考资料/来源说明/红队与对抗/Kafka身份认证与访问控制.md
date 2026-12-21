# Apache Kafka 4.4.0（固定提交归档）

本说明对应专题 [Kafka 身份认证、访问控制与授权审计](../../../数据库/Kafka/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、校验结果、未执行声明与已知缺口。取得日期为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/apache/kafka>（标签 `4.4.0`） | Apache Software Foundation 及贡献者 | 标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`（提交信息 `Bump version to 4.4.0`，提交时间 2026-10-06；由该仓库标签 Atom feed 核对） | Apache-2.0，`LICENSE` 与 `NOTICE` 原文已保留；所选 Java 源文件头与 `docs/` 文件的 ASF 许可声明保持原样 | [上游原文/kafka-4.4.0](../../../数据库/Kafka/上游原文/README.md)（文件位于 `上游原文/kafka-4.4.0/`，说明见上游原文 README） | 共 48 个内容文件、569,885 字节：根目录 `LICENSE`、`NOTICE`、`README.md`；`config/log4j2.yaml`；`docs/configuration/configuration-providers.md`；`docs/security/{security-overview,security-model,listener-configuration,authentication-using-sasl,encryption-and-authentication-using-ssl,authorization-and-acls,incorporating-security-features-in-a-running-cluster}.md`；`clients/src/main/java/org/apache/kafka/common/acl/{AclBinding,AclOperation,AclPermissionType}.java`；`clients/src/main/java/org/apache/kafka/common/config/{SaslConfigs,SslConfigs}.java`；`clients/src/main/java/org/apache/kafka/common/config/internals/BrokerSecurityConfigs.java`；`clients/src/main/java/org/apache/kafka/common/resource/{PatternType,ResourcePattern,ResourceType}.java`；`clients/src/main/java/org/apache/kafka/common/security/auth/{KafkaPrincipal,SecurityProtocol}.java`；`clients/src/main/java/org/apache/kafka/common/security/authenticator/{SaslServerAuthenticator,SaslServerCallbackHandler}.java`；`clients/src/main/java/org/apache/kafka/common/security/plain/internals/PlainSaslServer.java`；`clients/src/main/java/org/apache/kafka/common/security/scram/internals/{ScramCredentialUtils,ScramFormatter,ScramMechanism,ScramMessages,ScramSaslServer,ScramServerCallbackHandler}.java`；`clients/src/main/java/org/apache/kafka/common/security/ssl/{DefaultSslEngineFactory,SslFactory,SslPrincipalMapper}.java`；`clients/src/main/java/org/apache/kafka/server/authorizer/Authorizer.java`；`server/src/main/java/org/apache/kafka/security/authorizer/AclEntry.java`；`metadata/src/main/java/org/apache/kafka/metadata/authorizer/{StandardAuthorizer,StandardAuthorizerData,StandardAcl,AclCache}.java`；`metadata/src/main/java/org/apache/kafka/metadata/{ScramCredentialData,DelegationTokenData}.java`；`metadata/src/main/java/org/apache/kafka/controller/{ScramControlManager,DelegationTokenControlManager}.java`；`server-common/src/main/java/org/apache/kafka/security/DelegationTokenManager.java`；`server-common/src/main/java/org/apache/kafka/server/config/{DelegationTokenManagerConfigs,ServerConfigs}.java` |

说明：

- 选取原则：只取与安全模型与监听器边界、安全协议与 SASL 握手/重认证、PLAIN 与 SCRAM 服务端校验及凭据存储、TLS 引擎工厂/动态重配置/主体映射、`Authorizer` 接口与 `StandardAuthorizer`/ACL 数据模型/判定审计、委托令牌直接相关的 Java 源文件，以及同提交的安全与配置文档、默认 `log4j2.yaml`、许可与仓库说明。未整仓复制，未检出 Git 历史。
- 原文按仓库相对路径原样存放于 `上游原文/kafka-4.4.0/`，字节未做任何修改；本库补写的机制文、五篇逐段注释与检测映射全部另页写在本专题目录中，不改动上游文件。
- 版本选择理由：`4.4.0` 是本次取得时的固定发布标签，包含 `ResourceType.USER` 与 `AclOperation.TWO_PHASE_COMMIT`、`SslConfigs` 的 TLSv1.3 默认上下文与 `TLSv1.2,TLSv1.3` 启用列表、`StandardAuthorizer` 在 KRaft 下的完整 ACL 判定与审计实现、`ScramControlManager`/`DelegationTokenControlManager` 的元数据记录处理，以及默认 `log4j2.yaml` 中 `kafka.authorizer.logger` 的 INFO/非叠加设置。固定该提交后，专题中所有行号与机制描述均以其为准。
- 逐文件行数、字节与分组体量见 [上游原文/README.md](../../../数据库/Kafka/上游原文/README.md)；单文件最大为 `docs/security/authentication-using-sasl.md`（49,688 字节），48 个文件均小于 5 MB。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| Sigma/YARA/Suricata 检测规则 | 无（未取得、未固定） | 检测规则不属于本专题归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../数据库/Kafka/检测映射.md) 第 4 节以“方向”列出字段、判据与规则设计思路，未写成可部署规则，未验证 |
| GSSAPI/Kerberos、OAUTHBEARER 的服务端与客户端实现（`SaslClientAuthenticator`、`OAuthBearer*`、`Kerberos*` 等） | 标签 `4.4.0` 中未选部分 | 与专题主线（连接认证状态机、SCRAM/PLAIN、TLS、ACL、委托令牌）间接相关，体量超出本次选定集合 | 只在已归档安全文档（`authentication-using-sasl.md`、`security-model.md`）与配置常量处提及机制名与行为，不推断其内部实现 |
| SCRAM/PLAIN 客户端侧实现（`ScramSaslClient`、`ScramLoginModule`、`PlainLoginModule`、`ScramExtensions` 等）及 broker 默认 JAAS 回调处理器 | 标签 `4.4.0` 中未选部分 | 专题以服务端校验、凭据存储与主体派生为主；客户端消息格式由已归档 `ScramMessages`/`ScramFormatter` 共享定义覆盖 | 只在已归档 `ScramMessages`、`ScramSaslServer`、`PlainSaslServer` 与文档描述处说明客户端侧行为，不给出客户端代码行号 |
| 网络层与请求分发层（`SocketServer`、`Processor`、`Selector`、`ChannelBuilders`、`KafkaApis`、`RequestChannel`、`ApiKeys` 等） | 标签 `4.4.0` 中未选部分 | 与认证失败日志落点、连接关闭、请求级审计顺序相关，但体量较大且不属于本次主线 | 只在 `SaslServerAuthenticator`、`SslFactory`、`SslConfigs` 的调用点与官方文档范围内提及；认证/网络失败日志的具体文本与落点列为盲区 |
| `DefaultKafkaPrincipalBuilder`、`KafkaPrincipalBuilder`、`KafkaPrincipalSerde`、`CidrUtils`、`SecurityUtils`、`KafkaPrincipal` 之外的请求上下文工具 | 标签 `4.4.0` 中未选部分 | 部分为接口/工具类，专题主线只用到其调用点；`KafkaPrincipal` 已归档，其余未选 | 仅按调用点说明（如 `NoMatchingRule` 由映射器抛出、调用方如何处理未验证；CIDR 判定为 `CidrUtils.isInRange` 调用点） |
| `ClusterMetadataAuthorizer`、`AclMutator`、`AuthorizerServerInfo`、`Action`、`AuthorizableRequestContext`、`AuthorizationResult`、`AclCreateResult`、`AclDeleteResult`、`AccessControlEntry(Filter)`、`ResourcePatternFilter`、`AclBindingFilter`，以及 `CreateAcls`/`DeleteAcls`/`DescribeAcls`/`AlterUserScramCredentials`/委托令牌相关请求处理器 | 标签 `4.4.0` 中未选部分 | 专题聚焦接口契约与判定/参考实现；请求路由、鉴权与 ACL 创建校验逻辑超出本次范围 | 主文与注释 04、05 只描述接口签名、已归档类的调用点与“无操作者审计”的静态事实，不推断变更操作的鉴权与错误码 |
| `DelegationTokenCache`、`TokenInformation`、`DelegationTokenRecord`/`RemoveDelegationTokenRecord`/`UserScramCredentialRecord`/`AccessControlEntryRecord`/`RemoveUserScramCredentialRecord` 的 schema、`DelegationToken`/`DelegationTokenData` 之外的令牌工具 | 标签 `4.4.0` 中未选部分 | 令牌缓存更新与描述权限、记录 schema 对检测映射有参考价值，但未纳入本次 48 文件集合 | 仅按已归档 `DelegationTokenManager`、`DelegationTokenControlManager`、`DelegationTokenData`、`ScramCredentialData`、`StandardAcl` 的调用点描述字段与流程；缓存实现与 schema 列为缺口 |
| 测试、`bin/*.sh` 脚本、构建文件（Gradle 等）、Docker/Helm 打包配置、其余 `docs/` 页面与其他配置文件 | 标签 `4.4.0` 中未选部分 | 与机制主线不直接对应，或仅为构建/部署脚本 | 不归档；文档中的命令示例只作为官方文档引文出现，未执行 |
| RabbitMQ 与 Elasticsearch | 未取得 | BLUE-HANDOFF 的 BL-09 任务行同时列出 Kafka、RabbitMQ、Elasticsearch；本轮只完成 Kafka 专题 | 未覆盖、未归档、未写检测映射，列入已知缺口 |
| 其它公开资料（如 JSSE/Kerberos/SASL 规范、外部博客与漏洞公告） | 未逐一取得 | 不属本专题固定上游；机制结论以已归档 Kafka 源码与同提交官方文档为准 | 不归档；专题中仅以相对链接引用库内已有相邻页面，不引用未核实的外部断言 |

## 三、取得方式与校验

- GitHub 来源按标签 `4.4.0` 的源码压缩包取得：`https://codeload.github.com/apache/kafka/tar.gz/refs/tags/4.4.0`，解压根目录为 `kafka-4.4.0/`；写入前后与解压得到的源文件逐字节比对一致，未克隆全仓、未检出历史。取得日期 2026-12-21。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 48 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `kafka-4.4.0/clients/...`），两空格分隔、UTF-8 无 BOM、LF 换行；不含 `上游原文/README.md` 与校验文件自身。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，48 个文件全部一致，0 个不匹配。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`，或使用 Python 按清单逐项比对。
- 体量：48 个上游内容文件合计 569,885 字节；分组为根目录 3 个/26,778 字节、`docs/security/` 7 个/145,073 字节、`docs/configuration/` 1 个/7,043 字节、`config/` 1 个/5,583 字节、`clients/` 24 个/277,273 字节、`server/` 1 个/4,000 字节、`metadata/` 8 个/78,618 字节、`server-common/` 3 个/25,517 字节。单文件最大 `docs/security/authentication-using-sasl.md`（49,688 字节），均小于 5 MB。
- 临时文件与交付清单位于 `work/20261221-kafka-auth/kafka-auth/`，交付前仅保留 `handoff.md`；该路径被版本库忽略，不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、公开文档核对与 SHA-256 校验。没有安装、编译或启动 Kafka broker、KRaft controller、客户端或任何集群/JVM 进程，没有执行 `kafka-storage.sh`、`kafka-configs.sh`、`kafka-acls.sh`、`kafka-delegation-tokens.sh` 或任何 `kafka-*` 脚本，没有创建或修改任何集群元数据、ACL、SCRAM 凭据或委托令牌，没有建立 TLS/SASL 连接或抓包，没有运行 Sigma/YARA/Suricata 规则或执行 `检测映射.md` 第 6 节的验证步骤；检测映射中的观测点、判据与验证方法是依据固定源码与同提交文档推理的设计，不是实测结果。

## 五、已知缺口

- **任务范围缺口**：BLUE-HANDOFF 的 BL-09 行同时要求 Kafka、RabbitMQ、Elasticsearch；本轮只交付 Kafka 专题，RabbitMQ 与 Elasticsearch 的身份认证/访问控制未归档、未编写机制文与检测映射。
- **未归档代码造成的缺口**：GSSAPI/OAUTHBEARER 服务端与客户端实现、SCRAM/PLAIN 客户端侧、`DefaultKafkaPrincipalBuilder`（含 `NoMatchingRule` 的调用方处理、无证书时 `ANONYMOUS` 的完整路径）、网络层与请求分发层、`CidrUtils`/`SecurityUtils` 实现、`DelegationTokenCache`/`TokenInformation` 及各类请求处理器未归档；主文与注释只在已归档调用点与官方文档明确处描述其行为，不给出其内部实现与行号。因此认证失败/TLS 失败的具体日志文本与落点、委托令牌描述权限的完整判定、ACL/SCRAM 变更请求的鉴权路径均未逐行核对。
- **源码与文档/注释差异（专题保留差异并以源码为准）**：
  - 归档文档 `authorization-and-acls.md` L625-645 的操作列表中未列出 `TWO_PHASE_COMMIT`，而 `AclOperation.java` L120-123 已定义该操作（编码 15），且 `AclEntry.supportedOperations(TRANSACTIONAL_ID)` L58 已包含它。
  - 归档文档 `encryption-and-authentication-using-ssl.md` L273 的 `ssl.enabled.protocols` 示例含 `TLSv1.2,TLSv1.1,TLSv1`，而 `SslConfigs.java` L58 的默认值为 `TLSv1.2,TLSv1.3`；文档 L33 说明 `keytool` 自 Java 9 起默认生成 PKCS12，而代码 `ssl.keystore.type` 默认仍为 `JKS`（L63）。
  - `ScramSaslServer.java` 类注释 L50-52 仍写“Kafka brokers provide callbacks based on a Zookeeper-based password store”，属于历史表述；KRaft 下凭据存放在元数据日志（机制见 `ScramControlManager` 与文档 L288-306）。
  - `ScramCredentialData.java` 类注释 L27-30 写“Represents the ACLs in the metadata image”，为从 ACL 类复制的过期表述，实际字段是 SCRAM 凭据四字段；以字段与调用点为准。
  - `AclEntry.supportedOperations()` L53-63 接受 `ResourceType.USER`，而同一类的 `authorizationError()` L65-74 没有 `USER` 分支，`USER` 会抛 `IllegalArgumentException("Authorization error type not known")`；相关请求的错误码选择取决于未归档的调用方。
  - `DelegationTokenManagerConfigs.tokenAuthEnabled()`（L63）把空字符串密钥视为禁用，而 `DelegationTokenControlManager.isEnabled()`（L152-154）只判 `tokenSecretKeyString != null`；控制管理器构造时传入值由未归档的装配代码决定，专题只记录该静态差异，不推断实际运行结果。
  - `ScramFormatter.normalize()`（L89-95）直接做 UTF-8 编码，未见 SASLprep；与 RFC 5802 的密码规范化建议存在差异，未做客户端互操作验证。
- **运行时行为全部未实测**：初始 ACL 加载与 `early.start.listeners` 放行时序、判定扫描在 ACL 规模较大时的耗时、`authorizeByResourceType()` 默认实现在 `StandardAuthorizer` 上的行为与审计落盘、`allow.everyone.if.no.acl.found` 在“资源存在他人 ACL”时的结果（结论来自源码分支顺序）、`kafka.authorizer.logger` 调至 DEBUG/TRACE 后的实际日志量与格式、日志滚动后的保留与磁盘增长、`ssl.client.auth` 非法值回退 `NONE` 的实际连接结果、动态重配置证书时 DN/SAN 兼容与旧新互验、加密 PEM 在不同 JDK 上的解密、`ssl.principal.mapping.rules` 各类边界规则、委托令牌签发/续期/过期/清理全流程与在途连接存活时间、委托令牌密钥缺失或不一致时的行为、SCRAM 凭据新连接生效与旧连接保留的时序、`AlterUserScramCredentials` 与 `kafka-storage.sh` 的实际报错文本，均未在集群验证。
- **检测映射未验证**：`kafka-authorizer.log`、`server.log`、`controller.log` 在真实部署中的 logger 归属与格式、认证/网络失败的日志落点、指标名称在目标版本监控系统中的暴露形式、Sigma/YARA/Suricata 方向的误报与覆盖范围均未在目标环境核对，未形成可部署规则。
- **元数据日志物理细节**：元数据日志目录、日志段/快照二进制格式、记录批次字段与磁盘/传输加密取决于 KRaft 实现与部署，本专题只归档记录映射类，不对这些物理细节作断言。
