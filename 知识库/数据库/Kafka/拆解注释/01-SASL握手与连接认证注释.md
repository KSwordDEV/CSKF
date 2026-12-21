# 注释 01：SASL 握手与连接认证

本注释静态阅读 Apache Kafka 4.4.0 的服务端 SASL 连接认证代码，逐段说明安全协议枚举与默认值、`SaslServerAuthenticator` 的状态机、握手与 `SaslAuthenticate` 令牌交换、失败消息处理、重认证约束与主体缓存。

固定上游：

- `apache/kafka`，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，许可 Apache-2.0。

原文件（路径相对仓库根，原文在 [`../上游原文/kafka-4.4.0/`](../上游原文/kafka-4.4.0/LICENSE) 下同名位置）：

- `clients/src/main/java/org/apache/kafka/common/security/auth/SecurityProtocol.java`
- `clients/src/main/java/org/apache/kafka/common/config/internals/BrokerSecurityConfigs.java`
- `clients/src/main/java/org/apache/kafka/common/security/authenticator/SaslServerAuthenticator.java`
- `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizer.java`（仅用于对照 `early.start.listeners` 的就绪语义）

说明：代码块为上游原文节选，除省略号外未改动代码；以 `//` 或正文形式出现的中文为本库补写注释。行号均指固定提交中的原文件行号，不是本文件的页内行号。下文涉及的运行时行为全部来自静态阅读，未编译、未启动 broker、未执行任何客户端或脚本。

---

## 1. `SecurityProtocol`：四种安全协议（L29-38、L43-53、L66-77）

```java
@InterfaceAudience.Public
public enum SecurityProtocol {
    /** Un-authenticated, non-encrypted channel */
    PLAINTEXT(0, "PLAINTEXT"),
    /** SSL channel */
    SSL(1, "SSL"),
    /** SASL authenticated, non-encrypted channel */
    SASL_PLAINTEXT(2, "SASL_PLAINTEXT"),
    /** SASL authenticated, SSL channel */
    SASL_SSL(3, "SASL_SSL");
```

- L31-38：枚举把“认证”和“加密”拆成两个正交维度：`PLAINTEXT` 两者皆无；`SSL` 有 TLS 但认证可选（见 `BrokerSecurityConfigs.SSL_CLIENT_AUTH_DEFAULT` 的 `NONE`）；`SASL_PLAINTEXT` 有 SASL 无传输加密；`SASL_SSL` 两者叠加。编号 `0..3` 是序列化在监听器配置与协议连接里的永久值（L55-56 注释）。
- L43-53：静态初始化同时构建 `id → 枚举` 与名称列表；`names()` 返回不可变列表（L66-68），`forId()` 按编号查（L70-72）。
- L75-77：`forName()` 用 `toUpperCase(Locale.ROOT)` 做大小写不敏感查找，与 `listener.security.protocol.map` 中文档声明的大小写不敏感一致（`listener-configuration.md` L49-54）。注意这里对未知名称会由 `Enum.valueOf` 抛 `IllegalArgumentException`，不会返回空值。

## 2. `BrokerSecurityConfigs`：与认证、传输、重认证相关的默认值

### 2.1 主体构建与映射（L51-84）

```java
public static final String PRINCIPAL_BUILDER_CLASS_CONFIG = "principal.builder.class";

public static final String SSL_PRINCIPAL_MAPPING_RULES_CONFIG = "ssl.principal.mapping.rules";
public static final String DEFAULT_SSL_PRINCIPAL_MAPPING_RULES = "DEFAULT";
...
public static final Class<? extends KafkaPrincipalBuilder> PRINCIPAL_BUILDER_CLASS_DEFAULT = DefaultKafkaPrincipalBuilder.class;
```

- L55-61：`ssl.principal.mapping.rules` 的说明写明规则按顺序求值、**首条匹配生效、后续忽略**；默认 `DEFAULT` 返回 X.500 DN 的字符串；最后一句注明“如果通过 `principal.builder.class` 提供了 `KafkaPrincipalBuilder` 的扩展，本配置被忽略”。所以自定义 PrincipalBuilder 与 DN 映射规则不能同时生效。
- L63-71：Kerberos 的主机名到本地名规则默认同样是 `DEFAULT`，其说明把 `{username}/{hostname}@{REALM}` 映射为 `{username}`，并同样注明被自定义 PrincipalBuilder 遮蔽。
- L73-84：默认主体构建器的行为说明是理解“主体从哪来”的权威文本：SSL 认证时对客户端证书 DN 应用上面的规则（未要求客户端认证且无证书时为 `ANONYMOUS`）；SASL 认证时 GSSAPI 走 Kerberos 规则、其余机制用 SASL authentication ID；`PLAINTEXT` 为 `ANONYMOUS`。最后一句强调自定义实现必须同时实现 `KafkaPrincipalSerde`，否则 broker 无法把请求转发给控制器（1.3 节）。

### 2.2 客户端认证、SASL 机制与限制（L86-141）

```java
public static final String SSL_CLIENT_AUTH_CONFIG = "ssl.client.auth";
public static final String SSL_CLIENT_AUTH_DEFAULT = SslClientAuth.NONE.toString();
...
public static final String SASL_ENABLED_MECHANISMS_CONFIG = "sasl.enabled.mechanisms";
public static final List<String> DEFAULT_SASL_ENABLED_MECHANISMS = List.of(SaslConfigs.GSSAPI_MECHANISM);
...
public static final String CONNECTIONS_MAX_REAUTH_MS_CONFIG = "connections.max.reauth.ms";
public static final long DEFAULT_CONNECTIONS_MAX_REAUTH_MS = 0L;
...
public static final String SASL_SERVER_MAX_RECEIVE_SIZE_CONFIG = "sasl.server.max.receive.size";
public static final int DEFAULT_SASL_SERVER_MAX_RECEIVE_SIZE = 524288;
...
public static final String SSL_ALLOW_DN_CHANGES_CONFIG = "ssl.allow.dn.changes";
public static final boolean DEFAULT_SSL_ALLOW_DN_CHANGES_VALUE = false;
...
public static final String SSL_ALLOW_SAN_CHANGES_CONFIG = "ssl.allow.san.changes";
public static final boolean DEFAULT_SSL_ALLOW_SAN_CHANGES_VALUE = false;
...
public static final String SASL_MECHANISM_INTER_BROKER_PROTOCOL_CONFIG = "sasl.mechanism.inter.broker.protocol";
```

- L86-95：`ssl.client.auth` 默认 `none`；说明列出常见三态：`required` 要求客户端认证、`requested` 可选（不出示认证信息的客户端仍可连接）、`none` 不需要。这与 `DefaultSslEngineFactory.createSslEngine()` 的三态分支一一对应（见注释 03）。
- L97-101：broker 启用的 SASL 机制列表默认只含 `GSSAPI`。
- L103-107：服务端回调处理器只接受带监听器前缀与小写机制名的配置名，示例 `listener.name.sasl_ssl.plain.sasl.server.callback.handler.class`。
- L109-115：`connections.max.reauth.ms` 默认 0（不启用会话寿命通告）；设为正数时，在认证时向 2.2.0 及以上客户端通告不超过该值的会话寿命；broker 会断开在寿命内未重认证、且此后又用于非重认证目的的连接；配置名可带监听器与机制前缀（示例 `listener.name.sasl_ssl.oauthbearer.connections.max.reauth.ms=3600000`）。
- L117-121：`sasl.server.max.receive.size` 默认 524,288 字节，用于“初始 SASL 认证之前与期间”的最大接收尺寸；说明指出 GSSAPI 限制 64K，默认给到 512K 是给自定义机制留余量，而 PLAIN、SCRAM、OAUTH 实际可用小得多的值。
- L123-131：动态重配置证书时，DN 与 SAN 的变化默认都被禁止（`false`）。
- L133-134：跨 broker 通信的 SASL 机制来自 `sasl.mechanism.inter.broker.protocol`，说明写默认 GSSAPI；定义在 L176 使用 `SaslConfigs.DEFAULT_SASL_MECHANISM`，后者在 `SaslConfigs.java` L36-37 等于 `GSSAPI`。
- L136-141：OAUTHBEARER 的允许 URL 与允许文件列表配置（`org.apache.kafka.sasl.oauthbearer.allowed.urls`、`...allowed.files`）默认均为空串。

### 2.3 配置注册（L143-152、L176-180）

- L145-147：`connections.max.reauth.ms`、`sasl.server.max.receive.size`、`security.providers` 进入 `CONFIG_DEF`。
- L150-154：`principal.builder.class`（CLASS，默认 `DefaultKafkaPrincipalBuilder.class`）、`ssl.client.auth`（STRING，默认 `NONE`，由 `SslClientAuth` 枚举生成合法值）、`ssl.principal.mapping.rules`（默认 `DEFAULT`）、两个“允许动态改证书”布尔项。
- L176-180：跨 broker 机制、启用机制、服务端回调处理器、Kerberos 映射规则、`sasl.jaas.config`（PASSWORD 类型，默认 null）等注册项。

## 3. `SaslServerAuthenticator`：字段与状态机（L93-153）

```java
public class SaslServerAuthenticator implements Authenticator {
    private static final Logger LOG = LoggerFactory.getLogger(SaslServerAuthenticator.class);
    ...
    private enum SaslState {
        INITIAL_REQUEST,               // May be SaslHandshake or ApiVersions for authentication
        HANDSHAKE_OR_VERSIONS_REQUEST, // May be SaslHandshake or ApiVersions
        HANDSHAKE_REQUEST,             // After an ApiVersions request, next request must be SaslHandshake
        AUTHENTICATE,                  // Authentication tokens (SaslHandshake v1 and above indicate SaslAuthenticate headers)
        COMPLETE,                      // Authentication completed successfully
        FAILED,                        // Authentication failed
        REAUTH_PROCESS_HANDSHAKE,      // Initial state for re-authentication, processes SASL handshake request
        REAUTH_BAD_MECHANISM,          // When re-authentication requested with wrong mechanism, generate exception
    }
```

- L96-107：类注释说明初始认证从 `INITIAL_REQUEST` 走到 `COMPLETE` 或 `FAILED`；重认证从 `REAUTH_PROCESS_HANDSHAKE` 开始，若客户端换了机制可先进入 `REAUTH_BAD_MECHANISM` 再转 `FAILED`，否则汇入 `AUTHENTICATE`，后续相同。这解释了为什么 `REAUTH_BAD_MECHANISM` 单独存在——源码在 L659-663 注释里说明：如果一开始就立即返回错误，重认证失败指标不会被更新。
- L119-132：构造期固定下来的字段，包括 `securityProtocol`、`listenerName`、`enabledMechanisms`、`principalBuilder`、`callbackHandlers`、`connectionsMaxReauthMsByMechanism`、`time` 等。注意每个连接一个 `SaslServerAuthenticator` 实例，因此下面这些可变状态都是连接私有的。
- L134-145：运行时状态包括 `saslState`、`pendingSaslState`、`pendingException`、`saslServer`、`saslMechanism` 与缓存主体 `principal`。L142-144 的注释写明：已认证主体是连接作用域的，`principal()` 每个请求都会被调用，所以首次构建后缓存；只有 Processor 线程访问，无需同步；重认证会安装新的 `SaslServerAuthenticator`，因此缓存也是新的。

## 4. 构造期校验与 `SaslServer` 创建（L155-243）

### 4.1 启用机制、回调处理器与 Subject（L180-202）

```java
List<String> enabledMechanisms = (List<String>) this.configs.get(BrokerSecurityConfigs.SASL_ENABLED_MECHANISMS_CONFIG);
if (enabledMechanisms == null || enabledMechanisms.isEmpty())
    throw new IllegalArgumentException("No SASL mechanisms are enabled");
this.enabledMechanisms = new ArrayList<>(new HashSet<>(enabledMechanisms));
for (String mechanism : this.enabledMechanisms) {
    if (!callbackHandlers.containsKey(mechanism))
        throw new IllegalArgumentException("Callback handler not specified for SASL mechanism " + mechanism);
    if (!subjects.containsKey(mechanism))
        throw new IllegalArgumentException("Subject cannot be null for SASL mechanism " + mechanism);
    ...
}
this.principalBuilder = ChannelBuilders.createPrincipalBuilder(configs, kerberosNameParser, null);
saslAuthRequestMaxReceiveSize = (Integer) configs.get(BrokerSecurityConfigs.SASL_SERVER_MAX_RECEIVE_SIZE_CONFIG);
if (saslAuthRequestMaxReceiveSize == null)
    saslAuthRequestMaxReceiveSize = BrokerSecurityConfigs.DEFAULT_SASL_SERVER_MAX_RECEIVE_SIZE;
```

- L182-190：三个“一票否决”——机制列表为空、任一机制没有回调处理器、任一机制没有 Subject，都会让认证器创建失败。`sasl.enabled.mechanisms` 默认只有 `GSSAPI`（2.2 节），因此只配置机制名而不配置 JAAS/回调处理器会在此处失败，而不是等到客户端握手才报错。
- L197：主体构建器通过 `ChannelBuilders.createPrincipalBuilder(configs, kerberosNameParser, null)` 创建；该工厂类未纳入本专题归档，不展开。
- L199-201：接收上限取配置值，缺失时回退默认 524,288 字节。

### 4.2 `createSaslServer()`：GSSAPI 特例与通用 JDK SASL（L204-221）

```java
private void createSaslServer(String mechanism) throws IOException {
    this.saslMechanism = mechanism;
    Subject subject = subjects.get(mechanism);
    final AuthenticateCallbackHandler callbackHandler = callbackHandlers.get(mechanism);
    if (mechanism.equals(SaslConfigs.GSSAPI_MECHANISM)) {
        saslServer = createSaslKerberosServer(callbackHandler, configs, subject);
    } else {
        try {
            saslServer = SecurityManagerCompatibility.get().callAs(subject, () ->
                Sasl.createSaslServer(saslMechanism, "kafka", serverAddress().getHostName(), configs, callbackHandler));
            if (saslServer == null) {
                throw new SaslException("Kafka Server failed to create a SaslServer to interact with a client during session authentication with server mechanism " + saslMechanism);
            }
        } catch (CompletionException e) {
            throw new SaslException("Kafka Server failed to create a SaslServer to interact with a client during session authentication with server mechanism " + saslMechanism, e.getCause());
        }
    }
}
```

- L205-207：每次创建都记录 `saslMechanism`，并从构造期映射中取该机制的 Subject 与回调处理器。
- L208-209：`GSSAPI` 走 Kerberos 专用分支：从 Subject 的首个主体解析服务名与主机名（L223-243），并在 Subject 下调用 `Sasl.createSaslServer(servicePrincipalName, serviceHostname, ...)`。
- L211-219：其余机制（PLAIN、SCRAM、OAUTHBEARER 与自定义机制）统一由 `Sasl.createSaslServer(机制名, "kafka", 本地主机名, configs, callbackHandler)` 创建；`SecurityManagerCompatibility.get().callAs(subject, ...)` 表示在对应 Subject 下执行。返回 null 视为创建失败并抛带机制名的 `SaslException`；`CompletionException` 解包为原因异常。PLAIN/SCRAM 的工厂实现在注释 02 中说明。

## 5. `authenticate()`：按状态分派与异常处理（L252-308）

```java
@SuppressWarnings("fallthrough")
@Override
public void authenticate() throws IOException {
    if (saslState != SaslState.REAUTH_PROCESS_HANDSHAKE) {
        if (netOutBuffer != null && !flushNetOutBufferAndUpdateInterestOps())
            return;
        if (saslServer != null && saslServer.isComplete()) {
            setSaslState(SaslState.COMPLETE);
            return;
        }
        if (netInBuffer == null) netInBuffer = new NetworkReceive(saslAuthRequestMaxReceiveSize, connectionId);
        try {
            netInBuffer.readFrom(transportLayer);
        } catch (InvalidReceiveException e) {
            throw new SaslAuthenticationException("Failing SASL authentication due to invalid receive size", e);
        }
        if (!netInBuffer.complete()) return;
        netInBuffer.payload().rewind();
    }
    byte[] clientToken = new byte[netInBuffer.payload().remaining()];
    netInBuffer.payload().get(clientToken, 0, clientToken.length);
    netInBuffer = null;
    try {
        switch (saslState) {
            case REAUTH_PROCESS_HANDSHAKE:
            case HANDSHAKE_OR_VERSIONS_REQUEST:
            case HANDSHAKE_REQUEST:
            case INITIAL_REQUEST:
                handleKafkaRequest(clientToken);
                break;
            case REAUTH_BAD_MECHANISM:
                throw new SaslAuthenticationException(reauthInfo.badMechanismErrorMessage);
            case AUTHENTICATE:
                handleSaslToken(clientToken);
                if (saslServer.isComplete()) setSaslState(SaslState.COMPLETE);
                break;
            default:
                break;
        }
    } catch (AuthenticationException e) {
        setSaslState(SaslState.FAILED, e);
    } catch (Exception e) {
        saslState = SaslState.FAILED;
        LOG.debug("Failed during {}: {}", reauthInfo.authenticationOrReauthenticationText(), e.getMessage());
        throw e;
    }
}
```

- L255-262：非重认证入口先冲刷未完成的出站缓冲；只有写完后才继续。若 `saslServer` 已经完成（例如重认证后直接复用已完成状态），直接切 `COMPLETE`。
- L264-274：每帧按 `NetworkReceive(最大尺寸, connectionId)` 读取；超限导致 `InvalidReceiveException` 时包装成 `SaslAuthenticationException`。未读满一帧就返回，等下次可读事件继续。
- L276-278：整帧取出作为 `clientToken`，并把 `netInBuffer` 置空，下一帧重新分配。
- L280-298：四个“仍在握手/请求阶段”的状态都交给 `handleKafkaRequest`；`REAUTH_BAD_MECHANISM` 直接以其消息抛 `SaslAuthenticationException`；`AUTHENTICATE` 交给 `handleSaslToken`，完成后切 `COMPLETE`。
- L299-307：`AuthenticationException` 是“可礼貌告知客户端”的失败，记到 `setSaslState(FAILED, e)` 后由写出流程在响应发出后再抛出（见 7.1 节）；其他异常立即置 `FAILED`、记一条 debug 日志并原样抛出。这就是为什么 `SaslAuthenticationException` 能让客户端收到具体错误响应，而一般 I/O 异常会直接断连。

## 6. 握手：`handleKafkaRequest`、`handleHandshakeRequest`、`handleApiVersionsRequest`（L515-594）

### 6.1 首个请求白名单（L515-544）

```java
private void handleKafkaRequest(byte[] requestBytes) throws IOException, AuthenticationException {
    try {
        ByteBuffer requestBuffer = ByteBuffer.wrap(requestBytes);
        RequestHeader header = RequestHeader.parse(requestBuffer);
        ApiKeys apiKey = header.apiKey();

        // Raise an error prior to parsing if the api cannot be handled at this layer. This avoids
        // unnecessary exposure to some of the more complex schema types.
        if (apiKey != ApiKeys.API_VERSIONS && apiKey != ApiKeys.SASL_HANDSHAKE)
            throw new InvalidRequestException("Unexpected Kafka request of type " + apiKey + " during SASL handshake.");
        ...
        RequestContext requestContext = new RequestContext(header, connectionId, clientAddress(), Optional.of(clientPort()),
                KafkaPrincipal.ANONYMOUS, listenerName, securityProtocol, ClientInformation.EMPTY, false);
        RequestAndSize requestAndSize = requestContext.parseRequest(requestBuffer);

        if (saslState == SaslState.INITIAL_REQUEST)
            setSaslState(SaslState.HANDSHAKE_OR_VERSIONS_REQUEST);

        if (apiKey == ApiKeys.API_VERSIONS)
            handleApiVersionsRequest(requestContext, (ApiVersionsRequest) requestAndSize.request);
        else {
            String clientMechanism = handleHandshakeRequest(requestContext, (SaslHandshakeRequest) requestAndSize.request);
            if (!reauthInfo.reauthenticating() || reauthInfo.saslMechanismUnchanged(clientMechanism)) {
                createSaslServer(clientMechanism);
                setSaslState(SaslState.AUTHENTICATE);
            }
        }
    } catch (InvalidRequestException e) {
        if (saslState == SaslState.INITIAL_REQUEST) {
            throw new InvalidRequestException("Invalid request, potential reasons: kafka client configured with the " +
                "wrong security protocol, it does not support KIP-43 or it is not a kafka client.", e);
        }
        throw e;
    }
}
```

- L523-524：只有 `API_VERSIONS` 与 `SASL_HANDSHAKE` 能在握手层解析，其他 API 在解析请求体之前就拒绝；源码注释说明这样做避免暴露复杂 schema 的解析路径。
- L528-530：构造请求上下文时主体先用 `KafkaPrincipal.ANONYMOUS`——握手阶段尚未认证，任何按主体判定都还没有意义。
- L532-543：合法请求后把 `INITIAL_REQUEST` 推进到 `HANDSHAKE_OR_VERSIONS_REQUEST`；`ApiVersions` 交给专门处理；握手请求取到机制名后，只有非重认证或机制与原来一致才创建 `SaslServer` 并进入 `AUTHENTICATE`。
- L545-554：首请求的 `InvalidRequestException` 会附加“可能是安全协议配置错误、客户端不支持 KIP-43 或不是 Kafka 客户端”的说明；非首请求则原样抛出。

### 6.2 机制白名单与响应（L557-573）

```java
private String handleHandshakeRequest(RequestContext context, SaslHandshakeRequest handshakeRequest) throws IOException, UnsupportedSaslMechanismException {
    String clientMechanism = handshakeRequest.data().mechanism();
    short version = context.header.apiVersion();
    if (version >= 1)
        this.enableKafkaSaslAuthenticateHeaders(true);
    if (enabledMechanisms.contains(clientMechanism)) {
        LOG.debug("Using SASL mechanism '{}' provided by client", clientMechanism);
        sendKafkaResponse(context, new SaslHandshakeResponse(
                new SaslHandshakeResponseData().setErrorCode(Errors.NONE.code()).setMechanisms(enabledMechanisms)));
        return clientMechanism;
    } else {
        LOG.debug("SASL mechanism '{}' requested by client is not supported", clientMechanism);
        buildResponseOnAuthenticateFailure(context, new SaslHandshakeResponse(
                new SaslHandshakeResponseData().setErrorCode(Errors.UNSUPPORTED_SASL_MECHANISM.code()).setMechanisms(enabledMechanisms)));
        throw new UnsupportedSaslMechanismException("Unsupported SASL mechanism " + clientMechanism);
    }
}
```

- L559-561：握手 v1 起启用 `SaslAuthenticate` 请求头模式。这个开关一旦打开不会回退。
- L562-566：机制在 `enabledMechanisms` 中时回成功响应，并携带服务端启用的全部机制列表，供客户端选择。
- L567-572：机制不在列表时先在 `authenticationFailureSend` 里构建 `UNSUPPORTED_SASL_MECHANISM` 响应（由失败出口发送），再抛 `UnsupportedSaslMechanismException`。注意响应里同样返回服务端启用的机制列表，排障时客户端/抓包可以看到 broker 到底开了哪些机制。

### 6.3 `ApiVersions` 之后必须握手（L580-594）

```java
private void handleApiVersionsRequest(RequestContext context, ApiVersionsRequest apiVersionsRequest) throws IOException {
    if (saslState != SaslState.HANDSHAKE_OR_VERSIONS_REQUEST)
        throw new IllegalStateException("Unexpected ApiVersions request received during SASL authentication state " + saslState);

    if (apiVersionsRequest.hasUnsupportedRequestVersion())
        sendKafkaResponse(context, apiVersionsRequest.getErrorResponse(0, Errors.UNSUPPORTED_VERSION.exception()));
    else if (!apiVersionsRequest.isValid())
        sendKafkaResponse(context, apiVersionsRequest.getErrorResponse(0, Errors.INVALID_REQUEST.exception()));
    else {
        metadataRegistry.registerClientInformation(new ClientInformation(apiVersionsRequest.data().clientSoftwareName(),
            apiVersionsRequest.data().clientSoftwareVersion()));
        sendKafkaResponse(context, apiVersionSupplier.apply(apiVersionsRequest.version()));
        setSaslState(SaslState.HANDSHAKE_REQUEST);
    }
}
```

- L581-582：只有 `HANDSHAKE_OR_VERSIONS_REQUEST` 状态允许 `ApiVersions`；重认证或其他阶段收到会抛 `IllegalStateException`。
- L584-587：不支持或无效的 `ApiVersions` 只回错误响应，状态不推进（仍可重试或改发握手）。
- L588-593：合法请求登记客户端软件信息（进入连接元数据），回 `apiVersionSupplier` 生成的版本响应，然后把状态推进到 `HANDSHAKE_REQUEST`——注释已说明“发过 ApiVersions 后，下一个必须是 SaslHandshake”。

## 7. 令牌交换与失败处理（L429-508）

### 7.1 完成后、重认证中的校验与旧式路径（L429-440）

```java
private void handleSaslToken(byte[] clientToken) throws IOException {
    if (!enableKafkaSaslAuthenticateHeaders) {
        byte[] response = saslServer.evaluateResponse(clientToken);
        if (saslServer.isComplete()) {
            reauthInfo.calcCompletionTimesAndReturnSessionLifetimeMs();
            if (reauthInfo.reauthenticating())
                reauthInfo.ensurePrincipalUnchanged(principal());
        }
        if (response != null) {
            netOutBuffer = ByteBufferSend.sizePrefixed(ByteBuffer.wrap(response));
            flushNetOutBufferAndUpdateInterestOps();
        }
    } else {
```

- L430-440：旧式（无 Kafka 请求头）路径直接把字节交给 `evaluateResponse`，响应为空则不发送字节，否则以 4 字节大端长度前缀加负载写出。完成后计算会话寿命；若处于重认证，立即校验主体未变。`evaluateResponse` 返回 `null` 在 JDK SASL 语义中表示“没有挑战要回”，与返回空数组（有响应但长度为 0）不同；这里对 `null` 不发送任何东西，而带请求头路径会把空响应编码进 `SaslAuthenticateResponse.authBytes`（L474）。

### 7.2 带 `SaslAuthenticate` 请求头的路径（L441-481）

```java
    } else {
        ByteBuffer requestBuffer = ByteBuffer.wrap(clientToken);
        RequestHeader header = RequestHeader.parse(requestBuffer);
        ApiKeys apiKey = header.apiKey();
        RequestContext requestContext = new RequestContext(header, connectionId, clientAddress(), Optional.of(clientPort()),
                KafkaPrincipal.ANONYMOUS, listenerName, securityProtocol, ClientInformation.EMPTY, false);
        RequestAndSize requestAndSize = requestContext.parseRequest(requestBuffer);
        if (apiKey != ApiKeys.SASL_AUTHENTICATE) {
            IllegalSaslStateException e = new IllegalSaslStateException("Unexpected Kafka request of type " + apiKey + " during SASL authentication.");
            buildResponseOnAuthenticateFailure(requestContext, requestAndSize.request.getErrorResponse(e));
            throw e;
        }
        short version = header.apiVersion();
        if (!header.isApiVersionSupported()) {
            throw new UnsupportedVersionException("Version " + version + " is not supported for apiKey " + apiKey);
        }
        if (!reauthInfo.connectedClientSupportsReauthentication)
            reauthInfo.connectedClientSupportsReauthentication = version > 0;
        SaslAuthenticateRequest saslAuthenticateRequest = (SaslAuthenticateRequest) requestAndSize.request;

        try {
            byte[] responseToken = saslServer.evaluateResponse(
                    Utils.copyArray(saslAuthenticateRequest.data().authBytes()));
            if (reauthInfo.reauthenticating() && saslServer.isComplete())
                reauthInfo.ensurePrincipalUnchanged(principal());
            byte[] responseBytes = responseToken == null ? new byte[0] : responseToken;
            long sessionLifetimeMs = !saslServer.isComplete() ? 0L
                    : reauthInfo.calcCompletionTimesAndReturnSessionLifetimeMs();
            sendKafkaResponse(requestContext, new SaslAuthenticateResponse(
                    new SaslAuthenticateResponseData()
                    .setErrorCode(Errors.NONE.code())
                    .setAuthBytes(responseBytes)
                    .setSessionLifetimeMs(sessionLifetimeMs)));
```

- L442-447：把整个 `clientToken` 当 Kafka 请求解析；上下文主体同样暂用匿名。
- L448-452：API key 不是 `SASL_AUTHENTICATE` 时，先构建 `IllegalSaslStateException` 的响应、再抛出。
- L453-458：`SaslAuthenticate` 版本不支持时直接抛 `UnsupportedVersionException`（源码注释解释：此时无法构造错误响应，正常客户端会先用 `ApiVersions` 探测）。
- L464-465：只要任一 `SaslAuthenticate` 请求版本 > 0，就把连接标记为支持重认证；客户端在 `SaslHandshake` v1 及以上就会打开请求头模式，重认证能力由 `SaslAuthenticate` 版本体现。
- L468-481：调用 `evaluateResponse`；重认证完成时校验主体；把 `null` 响应归一为空数组；未完成时 `sessionLifetimeMs` 为 0，完成时计算并随响应下发。注意会话寿命只在认证完成的那一次响应里给出。

### 7.3 两类失败消息（L482-506）

```java
        } catch (SaslAuthenticationException e) {
            buildResponseOnAuthenticateFailure(requestContext,
                    new SaslAuthenticateResponse(
                            new SaslAuthenticateResponseData()
                            .setErrorCode(Errors.SASL_AUTHENTICATION_FAILED.code())
                            .setErrorMessage(e.getMessage())));
            throw e;
        } catch (SaslException e) {
            KerberosError kerberosError = KerberosError.fromException(e);
            if (kerberosError != null && kerberosError.retriable()) {
                throw e;
            } else {
                // DO NOT include error message from the `SaslException` in the client response since it may
                // contain sensitive data like the existence of the user.
                String errorMessage = "Authentication failed during "
                        + reauthInfo.authenticationOrReauthenticationText()
                        + " due to invalid credentials with SASL mechanism " + saslMechanism;
                buildResponseOnAuthenticateFailure(requestContext, new SaslAuthenticateResponse(
                        new SaslAuthenticateResponseData()
                        .setErrorCode(Errors.SASL_AUTHENTICATION_FAILED.code())
                        .setErrorMessage(errorMessage)));
                throw new SaslAuthenticationException(errorMessage, e);
            }
        }
```

- L482-488：`SaslAuthenticationException` 的消息由机制实现主动构造，源码在多处要求“不得泄露给未认证客户端的信息”（例如 `PlainSaslServer.java` L60-69 的类注释）；这里原样放入响应后重抛。
- L489-493：可重试的 Kerberos 错误按 I/O 异常处理，不转换成认证失败，以免触发客户端放弃重试。
- L494-505：其余 `SaslException` 一律替换为固定文本，原因写在注释里：原异常消息可能包含“用户是否存在”等敏感数据；新消息写明当前是认证还是重认证与机制名，并作为 `SaslAuthenticationException` 抛出。

## 8. 重认证：入口、约束与会话寿命（L350-380、L626-727）

### 8.1 `reauthenticate()`（L350-365）

```java
@Override
public void reauthenticate(ReauthenticationContext reauthenticationContext) throws IOException {
    NetworkReceive saslHandshakeReceive = reauthenticationContext.networkReceive();
    if (saslHandshakeReceive == null)
        throw new IllegalArgumentException(
            "Invalid saslHandshakeReceive in server-side re-authentication context: null");
    SaslServerAuthenticator previousSaslServerAuthenticator = (SaslServerAuthenticator) reauthenticationContext.previousAuthenticator();
    reauthInfo.reauthenticating(previousSaslServerAuthenticator.saslMechanism,
            previousSaslServerAuthenticator.principal(), reauthenticationContext.reauthenticationBeginNanos());
    previousSaslServerAuthenticator.close();
    netInBuffer = saslHandshakeReceive;
    LOG.debug("Beginning re-authentication: {}", this);
    netInBuffer.payload().rewind();
    setSaslState(SaslState.REAUTH_PROCESS_HANDSHAKE);
    authenticate();
}
```

- L352-355：网络层调用重认证时必须传入包含客户端握手请求的 `NetworkReceive`，否则抛 `IllegalArgumentException`。
- L356-359：记录前一个认证器的机制与主体作为约束基准，随后关闭前一个认证器（会释放其 `SaslServer`，见 L342-348）。
- L360-364：直接把当前缓冲替换为握手请求并同步驱动 `authenticate()`，状态为 `REAUTH_PROCESS_HANDSHAKE`，走的仍是 `handleKafkaRequest` 分支（L281-285）。

### 8.2 不可换机制、不可换主体（L646-673）

```java
public String authenticationOrReauthenticationText() {
    return reauthenticating() ? "re-authentication" : "authentication";
}

public void ensurePrincipalUnchanged(KafkaPrincipal reauthenticatedKafkaPrincipal) throws SaslAuthenticationException {
    if (!previousKafkaPrincipal.equals(reauthenticatedKafkaPrincipal)) {
        throw new SaslAuthenticationException(String.format(
                "Cannot change principals during re-authentication from %s.%s: %s.%s",
                previousKafkaPrincipal.getPrincipalType(), previousKafkaPrincipal.getName(),
                reauthenticatedKafkaPrincipal.getPrincipalType(), reauthenticatedKafkaPrincipal.getName()));
    }
}

public boolean saslMechanismUnchanged(String clientMechanism) {
    if (previousSaslMechanism.equals(clientMechanism))
        return true;
    badMechanismErrorMessage = String.format(
            "SASL mechanism '%s' requested by client is not supported for re-authentication of mechanism '%s'",
            clientMechanism, previousSaslMechanism);
    LOG.debug(badMechanismErrorMessage);
    setSaslState(SaslState.REAUTH_BAD_MECHANISM);
    return false;
}
```

- L650-657：主体比较调用 `KafkaPrincipal.equals`，即只比较类型与名（`KafkaPrincipal.java` L69-77），`tokenAuthenticated` 标志不参与；因此用不同认证方式得到同一 `User:alice` 是允许的，换成别的用户或类型会失败。
- L664-673：机制必须字面相等（区分大小写，因为 `enabledMechanisms` 里的名字如此）；不等时只记录错误消息并把状态设为 `REAUTH_BAD_MECHANISM`，不在握手响应里立即抛错，下一次 `authenticate()` 才抛出（见 L287-288 与 L659-663 注释）。

### 8.3 会话寿命计算（L675-714）

```java
private long calcCompletionTimesAndReturnSessionLifetimeMs() {
    long retvalSessionLifetimeMs = 0L;
    long authenticationEndMs = time.milliseconds();
    authenticationEndNanos = time.nanoseconds();
    Long credentialExpirationMs = (Long) saslServer
            .getNegotiatedProperty(SaslInternalConfigs.CREDENTIAL_LIFETIME_MS_SASL_NEGOTIATED_PROPERTY_KEY);
    Long connectionsMaxReauthMs = connectionsMaxReauthMsByMechanism.get(saslMechanism);
    boolean maxReauthSet = connectionsMaxReauthMs != null && connectionsMaxReauthMs > 0;

    if (credentialExpirationMs != null || maxReauthSet) {
        if (credentialExpirationMs == null)
            retvalSessionLifetimeMs = zeroIfNegative(connectionsMaxReauthMs);
        else if (!maxReauthSet)
            retvalSessionLifetimeMs = zeroIfNegative(credentialExpirationMs - authenticationEndMs);
        else
            retvalSessionLifetimeMs = zeroIfNegative(Math.min(credentialExpirationMs - authenticationEndMs, connectionsMaxReauthMs));

        sessionExpirationTimeNanos = Math.addExact(authenticationEndNanos, Utils.msToNs(retvalSessionLifetimeMs));
    }
    ...
    return retvalSessionLifetimeMs;
}
```

- L679-680：从 `SaslServer` 的协商属性取“凭据到期时间戳”。在归档实现里，只有 `ScramSaslServer` 在令牌认证时返回 `tokenExpiryTimestamp`（`ScramSaslServer.java` L187-196）。
- L681-682：按机制取 `connections.max.reauth.ms`；只有正值才算“配置了最大重认证间隔”。
- L684-693：两者都无时返回 0（不设置会话过期时间）；只有 broker 配置时取其值；只有凭据到期时取“到期时间 − 当前时间”；两者都有时取较小值；负值会被 `zeroIfNegative` 归零（L724-726）。`Math.addExact` 若溢出会抛异常，属于极端边界。
- L695-712：按“凭据是否存在到期时间”分三种情况记录 debug 日志，包含 broker 配置、凭据到期时间、会话到期时间与下发给客户端的毫秒数——这是排查“为什么连接在某个时刻被断开”时可以对照的日志文本，但日志实际落点取决于网络层与 log4j2 配置，本专题未实测。
- L716-722：重认证延迟按毫秒计时，非重认证返回 null，有延迟时至少记 1 ms。

## 9. 主体缓存（L310-325）

```java
@Override
public KafkaPrincipal principal() {
    if (principal != null)
        return principal;

    Optional<SSLSession> sslSession = transportLayer instanceof SslTransportLayer ?
            Optional.of(((SslTransportLayer) transportLayer).sslSession()) : Optional.empty();
    SaslAuthenticationContext context = new SaslAuthenticationContext(saslServer, securityProtocol,
            clientAddress(), listenerName.value(), sslSession);
    KafkaPrincipal builtPrincipal = principalBuilder.build(context);
    if (ScramMechanism.isScram(saslMechanism) && Boolean.parseBoolean((String) saslServer.getNegotiatedProperty(ScramLoginModule.TOKEN_AUTH_CONFIG))) {
        builtPrincipal.tokenAuthenticated(true);
    }
    principal = builtPrincipal;
    return principal;
}
```

- L312-313：缓存命中直接返回，避免每个请求重复调用 PrincipalBuilder。
- L315-318：传输层是 `SslTransportLayer` 时把 `SSLSession` 放进上下文，供自定义构建器读取证书信息；不是 SSL 时为空。
- L319：调用构造期创建的 `principalBuilder.build(context)`。默认实现的行为见注释 01 第 2.1 节引用的 `BrokerSecurityConfigs` 说明与 `authorization-and-acls.md` L64-88。
- L320-322：仅当机制是 SCRAM 且协商属性 `tokenauth` 为 `true` 时，把主体标记为“经令牌认证”。`Boolean.parseBoolean(null)` 为 false，所以普通 SCRAM 不会置位。
- L323：写入缓存并返回；由于 `principal` 字段非 volatile 且只在 Processor 线程访问，注释（L142-144）说明无需同步。

## 10. 与其它注释的衔接

- 尝试登录的主体在 `principal()` 中确定后，进入请求层授权时由 `StandardAuthorizerData.authorize()` 使用并记入审计日志（注释 05）。
- SCRAM 的挑战响应、`tokenauth` 分支与凭据存储见注释 02；TLS 证书到主体验证、`ssl.client.auth` 对 `SSLEngine` 的影响见注释 03；`Authorizer` 与 `StandardAuthorizer` 的接口和就绪语义见注释 04。
