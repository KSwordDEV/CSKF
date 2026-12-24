# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得，未部署、未启动 Kafka broker、KRaft controller 或客户端，未执行任何 `kafka-*` 脚本、载荷或检测规则。代码块保留上游原文（节选），`//` 后中文为本库补写注释；行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `apache/kafka`，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，许可 Apache-2.0，取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单与 SHA-256 见 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围 | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-SASL握手与连接认证注释.md](01-SASL握手与连接认证注释.md) | `clients/src/main/java/org/apache/kafka/common/security/auth/SecurityProtocol.java`；`clients/src/main/java/org/apache/kafka/common/config/internals/BrokerSecurityConfigs.java`；`clients/src/main/java/org/apache/kafka/common/security/authenticator/SaslServerAuthenticator.java`；`metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizer.java`（仅对照 `early.start.listeners` 就绪语义） | SecurityProtocol L29-38、L43-53、L66-77；BrokerSecurityConfigs L51-152、L176-180；SaslServerAuthenticator L93-365、L386-409、L429-594、L626-727；StandardAuthorizer L124-137 | 四种安全协议枚举；主体构建器、`ssl.client.auth`、SASL 机制、重认证、DN/SAN 变更等默认值；`SaslServerAuthenticator` 状态机、构造校验、`createSaslServer()`、`authenticate()` 分派、握手与 `ApiVersions` 前置、`SaslAuthenticate` 令牌交换、失败消息脱敏、重认证不可换机制/主体与会话寿命、主体缓存；`early.start.listeners` 对应关系 |
| 02 | [02-SCRAM凭据与服务端校验注释.md](02-SCRAM凭据与服务端校验注释.md) | `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramMechanism.java`；`.../scram/internals/ScramFormatter.java`；`.../scram/internals/ScramMessages.java`；`.../scram/internals/ScramSaslServer.java`；`.../scram/internals/ScramServerCallbackHandler.java`；`.../scram/internals/ScramCredentialUtils.java`；`metadata/src/main/java/org/apache/kafka/metadata/ScramCredentialData.java`；`metadata/src/main/java/org/apache/kafka/controller/ScramControlManager.java`；`clients/src/main/java/org/apache/kafka/common/security/plain/internals/PlainSaslServer.java` | ScramMechanism L24-33、L51-64、L86-104；ScramFormatter L42-192；ScramMessages L36-57、L59-127、L129-180、L181-235、L236-287；ScramSaslServer L49-84、L96-243、L245-267；ScramServerCallbackHandler L37-45、L52-71；ScramCredentialUtils L43-85；ScramCredentialData L27-89；ScramControlManager L58、L175-348；PlainSaslServer L50-58、L60-134、L160-199 | 两种 SCRAM 机制与 4096/16384 边界；`Hi`/`SaltedPassword`/`ClientKey`/`StoredKey`/`ServerKey` 派生、用户名转义、随机盐；四条 SCRAM 消息的格式与限制；服务端两步交换、`tokenauth` 委托令牌分支、`authzid` 与最小迭代校验、nonce 与 proof 常量时间比较、失败清理、协商属性；回调处理器、元数据记录与字符串持久化格式；控制器增删改的重复检测、`saltedPassword→StoredKey/ServerKey` 转换与 replay 日志；PLAIN 三段报文、`authzid` 校验与 `POLICY_NOPLAINTEXT` 工厂过滤 |
| 03 | [03-TLS双向认证与主体映射注释.md](03-TLS双向认证与主体映射注释.md) | `clients/src/main/java/org/apache/kafka/common/config/SslConfigs.java`；`clients/src/main/java/org/apache/kafka/common/security/ssl/DefaultSslEngineFactory.java`；`clients/src/main/java/org/apache/kafka/common/security/ssl/SslFactory.java`；`clients/src/main/java/org/apache/kafka/common/security/ssl/SslPrincipalMapper.java` | SslConfigs L34-126、L150-172；DefaultSslEngineFactory L95-330、L339-588；SslFactory L87-133、L150-255、L296-495；SslPrincipalMapper L30-214 | 协议/套件/启用协议/密钥库/信任库/端点识别默认值与 PEM 约束；10 项可重配置与 10 项不可重配置集合；`shouldBeRebuilt()` 与 `security.providers`；`ssl.client.auth` 三态及非法值告警回退 `NONE`；客户端端点识别；密钥库/信任库分支校验、JKS/PKCS12/PEM 加载、信任库缺口令时完整性检查禁用、`PemStore`/`PemParser` 与加密私钥解密路径；`SslFactory` 启动自检、动态重配置合并与“不能加/删密钥库、不能加信任库、DN/SAN 兼容、旧新互验”检查；`SslPrincipalMapper` 规则解析、首条命中、`NoMatchingRule`、`L`/`U` 与无效反向引用按字面量处理 |
| 04 | [04-Authorizer接口与StandardAuthorizer注释.md](04-Authorizer接口与StandardAuthorizer注释.md) | `clients/src/main/java/org/apache/kafka/server/authorizer/Authorizer.java`；`metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizer.java`；`metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAcl.java`；`metadata/src/main/java/org/apache/kafka/metadata/authorizer/AclCache.java`；`server/src/main/java/org/apache/kafka/security/authorizer/AclEntry.java`；`clients/src/main/java/org/apache/kafka/common/acl/AclBinding.java`；`clients/src/main/java/org/apache/kafka/common/resource/ResourcePattern.java`；`clients/src/main/java/org/apache/kafka/common/resource/ResourceType.java`；`clients/src/main/java/org/apache/kafka/common/resource/PatternType.java`；`clients/src/main/java/org/apache/kafka/common/acl/AclOperation.java`；`clients/src/main/java/org/apache/kafka/common/acl/AclPermissionType.java` | Authorizer L45-297；StandardAuthorizer L54-255；StandardAcl L31-99；AclCache L29-106；AclEntry L43-74；AclBinding L29-90；ResourcePattern L29-116；ResourceType L29-123；PatternType L32-124；AclOperation L25-126、L143-160；AclPermissionType L29-83 | 插件启动顺序、可选 `Reconfigurable`/`Monitorable` 与指标三标签、线程模型、同步与异步接口契约、`aclCount()` 默认 -1、`authorizeByResourceType()` 默认实现及其三条自述缺点与算法；`StandardAuthorizer` 的 `initialLoadFuture`、`setAclMutator`/`NotControllerException`、`start()` 按 `early.start.listeners` 放行、`authorize()` 逐 Action 计数、`configure()` 解析分号分隔 super users 与默认结果、三项速率指标与 `acls-total-count`；`StandardAcl` 七字段与逆序排序、`AclCache` 双索引与去重规则；资源/模式/操作/权限编码、`PatternType.MATCH` 语义、隐含权限 javadoc、`AclEntry` 按资源类型的操作集合与错误码映射（记录 `USER` 在 `authorizationError()` 中缺分支的事实） |
| 05 | [05-ACL判定与授权审计注释.md](05-ACL判定与授权审计注释.md) | `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizerData.java`；`server-common/src/main/java/org/apache/kafka/security/DelegationTokenManager.java`；`server-common/src/main/java/org/apache/kafka/server/config/DelegationTokenManagerConfigs.java`；`metadata/src/main/java/org/apache/kafka/controller/DelegationTokenControlManager.java`；`metadata/src/main/java/org/apache/kafka/metadata/DelegationTokenData.java`；`config/log4j2.yaml` | StandardAuthorizerData L58-309、L311-432、L434-524、L526-600；DelegationTokenManagerConfigs L30-67；DelegationTokenManager L42-128；DelegationTokenControlManager L63、L131-366；DelegationTokenData L28-70；log4j2.yaml L16-162 | `StandardAuthorizerData` 后台日志器与 `kafka.authorizer.logger`、写时复制与初始加载日志；`authorize()` 判定顺序（仅接受 `LITERAL` Action → super user 优先于加载检查 → `AuthorizerNotReadyException` → ACL 查找）、审计消息字段顺序、`logIfAllowed`/`logIfDenied` 与 DEBUG/INFO/TRACE 级别条件；`findAclRule()` 逆序扫描与前缀回退、`hasResourceAcls` 置位时机、`findResult()` 主体/主机/CIDR/操作匹配、`ALLOW` 隐含 `DESCRIBE`/`DESCRIBE_CONFIGS` 而 `DENY` 不隐含、`MatchingRule` 四类规则文本与结果合成；委托令牌配置项与默认值、`HmacSHA512`、HMAC Base64 作为 SCRAM 口令生成凭据、`filterToken()`、签发（允许覆盖 owner、续期者须为 User、请求只能缩短时长）/续期/过期（负值立即删除）/批量清理日志/记录字段不含 HMAC；`log4j2.yaml` 六个 appender、小时滚动、无内置保留删除、`kafka.authorizer.logger` INFO 且 `additivity=false`、`kafka.request.logger` 默认 WARN |

说明：

- 上游路径中 `.../` 是省略的公共前缀：注释 02 的 SCRAM 类位于 `clients/src/main/java/org/apache/kafka/common/security/scram/internals/`。
- 每篇注释的“覆盖行范围”列出该篇实际引用并解释的原文行段，可能不连续；未列出的行段（如导入、getter、测试辅助）未逐行注释。代码块是节选，含省略号与少量排版调整，逐行核对以 [`../上游原文/`](../上游原文/README.md) 下同名文件为准。
- `log4j2.yaml` 为发行版 `config/log4j2.yaml`；`StandardAuthorizer.java` 在注释 01 中只用于说明 `start()` 对 `early.start.listeners` 的处理，详细注释在 04。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（安全模型与监听器边界）：对应 01、03 及已归档官方文档（`security-model.md`、`listener-configuration.md`、`authorization-and-acls.md`）。
- 第 2 章（主体模型：`KafkaPrincipal` 与身份映射）：对应 01 第 2 节、03 第 4 节。
- 第 3 章（SASL 握手与连接认证）：对应 01 全篇。
- 第 4 章（SASL 机制：PLAIN 与 SCRAM）：对应 02 全篇。
- 第 5 章（TLS 双向认证、PEM 与动态重配置）：对应 03 全篇。
- 第 6 章（Authorizer 接口、`StandardAuthorizer` 与 ACL 数据模型）：对应 04 全篇。
- 第 7 章（ACL 判定算法、结果合成与授权审计）：对应 05 第 1～5、7、8 节与 04 第 3、4 节。
- 第 8 章（委托令牌：共享密钥、SCRAM 凭据与生命周期）：对应 05 第 6 节与 02 第 5.1、6.1 节。
- 第 9 章（配置、凭据与密钥管理）：对应 01 第 2 节、02 第 6 节、03 第 1 节、05 第 6、7 节及已归档配置文档。
- 第 10、11 章（版本差异与常见误解、失败条件与排查对照）：对应 01～05 各篇引用的源码分支与文档差异记录。
- 第 12 章（证据边界与未验证项）：对应各篇末尾的“未覆盖范围/未执行”说明。

## 复验方法

1. 在仓库根按 `../上游原文/SHA256SUMS.txt` 重新计算 SHA-256，或在 `../上游原文/` 目录下用 `sha256sum -c SHA256SUMS.txt`（Windows 可用 Python `hashlib.sha256` 逐项比对），确认原文未被改动；如需与上游仓库比对，使用 `git -C <上游克隆> show 1156b2752aaa28eafc0b4c4d387e63356793268d:<路径>` 与 `上游原文/kafka-4.4.0/<路径>` 比较。
2. 本目录代码块是节选；注释中提到的行号均可在对应原文的该行附近找到对应语句（如 `ScramSaslServer.java` L227-237 的 `verifyClientProof()`、`StandardAuthorizerData.java` L423-430 的匹配分支）。
3. 所有行为判断仅来自静态代码阅读与已归档官方文档；未运行 Kafka、未执行 ACL/令牌/SCRAM 操作、未做日志级别调整实验。涉及实际时序、日志落点与日志量、判定耗时、动态重配置在滚动升级中的行为、委托令牌在途连接存活时间等内容均未实测，已在主文第 12 章统一标注。

<!-- kb-navigation:start -->

- [01-SASL握手与连接认证注释.md](01-SASL握手与连接认证注释.md)
- [02-SCRAM凭据与服务端校验注释.md](02-SCRAM凭据与服务端校验注释.md)
- [03-TLS双向认证与主体映射注释.md](03-TLS双向认证与主体映射注释.md)
- [04-Authorizer接口与StandardAuthorizer注释.md](04-Authorizer接口与StandardAuthorizer注释.md)
- [05-ACL判定与授权审计注释.md](05-ACL判定与授权审计注释.md)

<!-- kb-navigation:end -->
