# 注释 03：TLS 双向认证与主体映射

本注释静态阅读 Apache Kafka 4.4.0 的 TLS 默认引擎工厂、SSL 工厂与重配置校验、DN→主体映射规则，以及 SSL 配置项的默认值与可重配置边界：密钥库/信任库（JKS/PKCS12/PEM）的加载与约束、`ssl.client.auth` 三态对 `SSLEngine` 的影响、客户端端点识别、动态更新证书时的兼容性校验与“旧/新互验”握手，以及 `ssl.principal.mapping.rules` 的逐条匹配语义。

固定上游：

- `apache/kafka`，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，许可 Apache-2.0。

原文件（路径相对仓库根，原文在 [`../上游原文/kafka-4.4.0/`](../上游原文/kafka-4.4.0/LICENSE) 下同名位置）：

- `clients/src/main/java/org/apache/kafka/common/config/SslConfigs.java`
- `clients/src/main/java/org/apache/kafka/common/security/ssl/DefaultSslEngineFactory.java`
- `clients/src/main/java/org/apache/kafka/common/security/ssl/SslFactory.java`
- `clients/src/main/java/org/apache/kafka/common/security/ssl/SslPrincipalMapper.java`

说明：代码块为上游原文节选，除省略号外未改动代码；以 `//` 或正文形式出现的中文为本库补写注释。行号均指固定提交中的原文件行号，不是本文件的页内行号。下文涉及的运行时行为全部来自静态阅读，未启动 broker、未建立 TLS 连接、未执行 `keytool`、`openssl` 或任何脚本。

---

## 1. `SslConfigs`：默认值、说明与可重配置集合

### 1.1 协议、套件与端点识别（L34-58、L113-115）

```java
    public static final String SSL_PROTOCOL_CONFIG = "ssl.protocol";
    ...
    public static final String DEFAULT_SSL_PROTOCOL = "TLSv1.3";
    ...
    public static final String DEFAULT_SSL_ENABLED_PROTOCOLS = "TLSv1.2,TLSv1.3";
```

- L34-42：`ssl.protocol` 默认 `TLSv1.3`，用于生成 `SSLContext`；文档说明它允许的取值范围依赖 JVM，并提醒：若把 `ssl.protocol` 显式设为 `TLSv1.2`，即使 `ssl.enabled.protocols` 含 `TLSv1.3`，客户端也不会使用 `TLSv1.3`（因为上下文协议版本限制了引擎）。默认情况下（上下文 `TLSv1.3`、启用列表 `TLSv1.2,TLSv1.3`），对端不支持 1.3 时会降级到 1.2。
- L47-49：`ssl.cipher.suites` 默认空列表（`List.of()`，见 L131），说明写明“默认支持所有可用套件”；工厂里空列表被转换为 `null`，从而不调用 `setEnabledCipherSuites()`（第 2.2 节 L139-144）。
- L51-58：`ssl.enabled.protocols` 默认 `TLSv1.2,TLSv1.3`；若显式配置为空列表，Kafka 使用底层 `SSLEngine` 默认启用的协议，可能随 JVM 版本包含其它协议。工厂里空列表同样转成 `null`，不调用 `setEnabledProtocols()`（第 2.2 节 L146-151）。**因此“空列表”不是“禁用所有协议”，而是“交给 JDK 默认值”。**
- L113-115：`ssl.endpoint.identification.algorithm` 默认 `"https"`，用于以服务器证书校验主机名（HTTPS 语义：匹配 SAN 的 DNS 名或 CN）。工厂只在客户端模式设置该参数（第 2.3 节 L206-213）。官方文档 `encryption-and-authentication-using-ssl.md` L52-66 补充：主机名校验自 Kafka 2.0 起默认开启，可设为空字符串关闭，但不建议。

### 1.2 密钥库与信任库配置（L60-111）

- L60-63：`ssl.keystore.type` 默认 `JKS`，文档列出默认引擎工厂支持 `[JKS, PKCS12, PEM]`。
- L65-68：`ssl.keystore.key` 为“按 `ssl.keystore.type` 格式的私钥”，默认引擎工厂只支持 PEM 格式的 PKCS#8 私钥；若私钥加密，需用 `ssl.key.password` 指定口令。
- L70-72：`ssl.keystore.certificate.chain` 为 PEM 格式的 X.509 证书链。
- L74-76：`ssl.truststore.certificates` 为 PEM 格式的受信任证书。
- L78-85：`ssl.keystore.location` 对客户端可选，用于双向认证；`ssl.keystore.password` 仅当配置了 `location` 时需要，**PEM 格式不支持密钥库口令**。
- L87-89：`ssl.key.password` 是密钥库文件中私钥或 `ssl.keystore.key` 中 PEM 私钥的口令。
- L91-93：`ssl.truststore.type` 默认 `JKS`，同样支持 `[JKS, PKCS12, PEM]`。
- L95-101：`ssl.truststore.password` 的说明写明：**未设口令时信任库文件仍然会被使用，但完整性检查被禁用**；PEM 格式不支持信任库口令。这与 `DefaultSslEngineFactory.FileBasedStore.load()` L377-379 的注释与实现一一对应（第 2.5 节）。
- L103-111：`ssl.keymanager.algorithm`、`ssl.trustmanager.algorithm` 默认取 JVM 的 `KeyManagerFactory.getDefaultAlgorithm()`/`TrustManagerFactory.getDefaultAlgorithm()`。

### 1.3 引擎工厂与被告警的替代实现（L117-126）

- L117-118：`ssl.secure.random.implementation` 默认未设（`null`），由 `SSLContext.init()` 的 `SecureRandom` 参数决定是否显式指定。
- L120-126：`ssl.engine.factory.class` 默认 `DefaultSslEngineFactory`。文档同时提到可设为 `CommonNameLoggingSslEngineFactory`：它以 INFO 级别记录客户端用于认证的**过期证书 CN**，会为 mTLS 新连接带来少量延迟；文档末尾明确提示该实现基于自带的信任库、不如标准信任库成熟，**可能被视为安全风险**。本专题未归档该替代类，不描述其内部实现；引用该说明是为了提示：在审计场景中打开“记录过期证书 CN”的选项本身有安全取舍，应单独评估。

### 1.4 可重配置与不可重配置集合（L150-172）

```java
    public static final Set<String> RECONFIGURABLE_CONFIGS = Set.of(
            SslConfigs.SSL_KEYSTORE_TYPE_CONFIG,
            SslConfigs.SSL_KEYSTORE_LOCATION_CONFIG,
            SslConfigs.SSL_KEYSTORE_PASSWORD_CONFIG,
            SslConfigs.SSL_KEY_PASSWORD_CONFIG,
            SslConfigs.SSL_TRUSTSTORE_TYPE_CONFIG,
            SslConfigs.SSL_TRUSTSTORE_LOCATION_CONFIG,
            SslConfigs.SSL_TRUSTSTORE_PASSWORD_CONFIG,
            SslConfigs.SSL_KEYSTORE_CERTIFICATE_CHAIN_CONFIG,
            SslConfigs.SSL_KEYSTORE_KEY_CONFIG,
            SslConfigs.SSL_TRUSTSTORE_CERTIFICATES_CONFIG);
```

- L150-160：可动态更新的是 10 个与“证书材料及其口令”相关的项：密钥库类型/路径/口令/私钥口令，信任库类型/路径/口令，内联证书链/内联私钥，内联信任证书。
- L162-172：不可动态更新的是 10 项：`ssl.client.auth`、协议、provider、套件、启用协议、密钥/信任管理器算法、端点识别算法、`SecureRandom` 实现、引擎工厂类。也就是说：**开了连接后不能把 `ssl.client.auth` 从 `none` 改成 `required`（或反向），不能改协议/套件/端点识别设置，不能更换 `SslEngineFactory` 实现**。这些项如需变更，只能改静态配置并经历监听器重建/重启。
- 注意 `BrokerSecurityConfigs` 的 `ssl.allow.dn.changes`、`ssl.allow.san.changes` 不在这两个集合里；它们只在动态重配置校验时由 `SslFactory.createNewSslEngineFactory()` 从新配置映射读取（第 3.3 节 L175-178）。

## 2. `DefaultSslEngineFactory`：加载、引擎构造与存储

### 2.1 配置与重建判定（L95-175）

```java
    @Override
    public boolean shouldBeRebuilt(Map<String, Object> nextConfigs) {
        if (!nextConfigs.equals(configs)) {
            return true;
        }
        if (truststore != null && truststore.modified()) {
            return true;
        }
        return keystore != null && keystore.modified();
    }
```

- L95-103：客户端引擎传 `ConnectionMode.CLIENT` 与 `endpointIdentification`；服务端引擎传 `ConnectionMode.SERVER` 且端点识别参数为 `null`（服务端不验证客户端主机名）。
- L105-114：重建条件有三：配置映射与上次不同（`equals` 比较，注意 Password 类型按对象比较）；信任库存在且 `modified()`；密钥库存在且 `modified()`。`modified()` 对文件型存储比较文件修改时间，对内联 PEM（`PemStore`）恒为 `false`（第 2.6 节 L458-461）。
- L116-119：`reconfigurableConfigs()` 直接返回 `SslConfigs.RECONFIGURABLE_CONFIGS`。
- L131-175：`configure()` 依次保存协议、provider，调用 `SecurityUtils.addConfiguredSecurityProviders(configs)`（注册 `security.providers` 中的自定义安全提供者）；把套件与启用协议空列表转成 `null`；创建 `SecureRandom`（未配置实现则 `null`，配置了不支持的算法抛 `KafkaException`，L228-237）；解析 `ssl.client.auth`；读取 KMF/TMF 算法；构建密钥库、信任库；最后 `createSSLContext(keystore, truststore)`。**任何一步失败都在配置期抛异常，而不是等到第一条连接**。

### 2.2 `createSslEngine()`：`ssl.client.auth` 三态与客户端端点识别（L189-226）

```java
        if (connectionMode == ConnectionMode.SERVER) {
            sslEngine.setUseClientMode(false);
            switch (sslClientAuth) {
                case REQUIRED:
                    sslEngine.setNeedClientAuth(true);
                    break;
                case REQUESTED:
                    sslEngine.setWantClientAuth(true);
                    break;
                case NONE:
                    break;
            }
        } else {
            sslEngine.setUseClientMode(true);
            SSLParameters sslParams = sslEngine.getSSLParameters();
            // SSLParameters#setEndpointIdentificationAlgorithm enables endpoint validation
            // only in client mode. Hence, validation is enabled only for clients.
            sslParams.setEndpointIdentificationAlgorithm(endpointIdentification);
            sslEngine.setSSLParameters(sslParams);
        }
```

- L190-192：先由 `sslContext.createSSLEngine(peerHost, peerPort)` 创建引擎；套件、启用协议非空时才设置。为空时保留 JDK 默认值（与第 1.1 节配置说明一致）。
- L194-205：服务端模式：`REQUIRED` 调 `setNeedClientAuth(true)`（必须提供客户端证书）；`REQUESTED` 调 `setWantClientAuth(true)`（请求但不强制）；`NONE` 不设置任何客户端认证要求。注意 `setNeedClientAuth(true)` 与 `setWantClientAuth(true)` 在 JSSE 中是互斥语义：设置其中一个会覆盖另一个，这里按枚举分支只设一个，不存在同时设置。
- L206-213：客户端模式：`setEndpointIdentificationAlgorithm(endpointIdentification)`，注释写明该方法只在客户端模式生效。默认 `https` 即校验服务器证书主机名；若把 `ssl.endpoint.identification.algorithm` 设为空串，则传空算法等效关闭主机名校验（官方文档 L52-66）。
- L216-226：`createSslClientAuth()` 用 `SslClientAuth.forConfig(key)` 解析；返回空时打 **warn 日志并回退到 `NONE`**，日志列出可识别取值。也就是说：**拼错的 `ssl.client.auth` 值不会阻止启动，而是静默降级为“不要求客户端证书”**，只留下一条 warn。这是配置基线与日志检测需要关注的点（检测映射第 2 节）。

### 2.3 上下文与密钥/信任管理器（L239-277）

- L239-270：若配置了 `ssl.provider` 则按 `SSLContext.getInstance(protocol, provider)` 取上下文，否则按 `protocol`；仅当 `keystore != null || kmfAlgorithm != null` 时才构建 `KeyManager[]`（没有密钥库但显式给了 KMF 算法时仍会 `kmf.init(null, null)`）；信任管理器始终按 `tmfAlgorithm` 构建；`sslContext.init(keyManagers, trustManagers, secureRandomImplementation)`。任何异常统一包装为 `KafkaException`。
- L272-277：`getTrustManagers()` 用信任库（或 `null` 表示 JDK 默认信任库）初始化 `TrustManagerFactory`。注意：**信任库为 `null` 时传 `tmf.init((KeyStore) null)`，即使用 JVM 默认信任库**，并不是“不信任任何证书”。对于 broker，如果未配置 truststore 而开启客户端认证，就没有可用于验证客户端证书的信任锚（除非 JVM 默认库恰好包含），这是静态可见的初始化路径。
- L264-265：debug 日志记录 `keystore`、`truststore` 对象与 provider 名称；`SecurityStore.toString()` 只输出路径与修改时间（L400-405），不含口令。

### 2.4 密钥库/信任库的构造分支与 PEM 约束（L280-330）

```java
    protected SecurityStore createKeystore(String type, String path, Password password, Password keyPassword, Password privateKey, Password certificateChain) {
        if (privateKey != null) {
            if (!PEM_TYPE.equals(type))
                throw new InvalidConfigurationException("SSL private key can be specified only for PEM, but key store type is " + type + ".");
            else if (certificateChain == null)
                throw new InvalidConfigurationException("SSL private key is specified, but certificate chain is not specified.");
            else if (path != null)
                throw new InvalidConfigurationException("Both SSL key store location and separate private key are specified.");
            else if (password != null)
                throw new InvalidConfigurationException("SSL key store password cannot be specified with PEM format, only key password may be specified.");
            else
                return new PemStore(certificateChain, privateKey, keyPassword);
        } else if (certificateChain != null) {
            throw new InvalidConfigurationException("SSL certificate chain is specified, but private key is not specified");
        } ...
```

- L281-291（内联私钥）：指定 `ssl.keystore.key` 时，必须 `type=PEM`、必须同时给 `ssl.keystore.certificate.chain`、不能同时给 `ssl.keystore.location`、不能给 `ssl.keystore.password`（只允许 `ssl.key.password`）。满足后构造 `PemStore(certificateChain, privateKey, keyPassword)`。
- L292-293：只给证书链不给私钥 → `InvalidConfigurationException`。
- L294-298：`type=PEM` 且有 `location`：不允许 `ssl.keystore.password`；构造 `FileBasedPemStore(path, keyPassword, true)`，即从文件读 PEM，可用 `ssl.key.password` 解密私钥。
- L299-306：其余组合：只给口令不给路径 → 报错；只给路径不给口令 → 报错；两者都有 → `FileBasedStore(type, path, password, keyPassword, true)`；都没有 → `null`（注释：`path == null, clients may use this path with brokers that don't require client auth`）。**因此非 PEM 的密钥库必须显式给 `ssl.keystore.password`**；客户端不配置密钥库时返回 `null`，由服务端的 `ssl.client.auth` 决定是否接受该客户端。
- L309-330（信任库）：给了 `ssl.truststore.certificates` 时必须 `type=PEM`、不能同时给 `location`、不能给 `ssl.truststore.password`，构造 `PemStore(trustStoreCerts)`；`type=PEM` 且有 `location` 时不允许口令，构造 `FileBasedPemStore(path, null, false)`；只给口令不给路径报错；**非 PEM 且有路径时允许不设 `ssl.truststore.password`**（`new FileBasedStore(type, path, password, null, false)`，L326-327），与第 1.2 节“口令缺省时完整性检查禁用”一致；都没有则返回 `null`。

### 2.5 文件型存储与口令缺省时的行为（L339-406）

```java
        protected KeyStore load(boolean isKeyStore) {
            try (InputStream in = Files.newInputStream(Paths.get(path))) {
                KeyStore ks = KeyStore.getInstance(type);
                // If a password is not set access to the truststore is still available, but integrity checking is disabled.
                char[] passwordChars = password != null ? password.value().toCharArray() : null;
                ks.load(in, passwordChars);
                return ks;
            } catch (GeneralSecurityException | IOException e) {
                throw new KafkaException("Failed to load SSL keystore " + path + " of type " + type, e);
            }
        }
```

- L347-355：构造时记录 `fileLastModifiedMs = lastModifiedMs(path)` 并立即 `load(isKeyStore)`；`lastModifiedMs` 读不到修改时间时打 error 日志并返回 `null`（L386-393）。
- L363-366：`keyPassword()` 是 `ssl.key.password`，未设时回退到存储口令 `password`；两者都空则返回 `null`（传给 KMF 的 `kmf.init(keystore, keyPassword)`，L253）。
- L374-384：`ks.load(in, passwordChars)` 的 `passwordChars` 为 `null` 时，JKS/PKCS12 信任库仍可加载证书条目，但如注释所说完整性检查被禁用；对于 PKCS12 密钥库，缺口令通常会在加载或取私钥时失败，异常被包装为 `KafkaException("Failed to load SSL keystore ...", e)`。这里静态只能确认传参路径，未实测不同 keystore 类型在缺口令下的具体异常。
- L395-398：`modified()` 比较当前文件修改时间与构造时记录值，不同（且非空）即认为被外部替换。`FileBasedPemStore` 覆盖 `load()`（L413-423）：每次加载都把整个 PEM 文件读成字符串再交给 `PemStore`；其 `modified()` 仍继承自 `FileBasedStore` 的修改时间比较，因此**替换 PEM 文件并触发重配置/重建时可以重新读入**；但注意是否触发重建取决于上层是否调用 `shouldBeRebuilt()`（第 3 节）。

### 2.6 `PemStore` 与 `PemParser`（L408-490、L492-588）

- L408-424：`FileBasedPemStore` 的 `load()` 读取文件内容为 `Password`，作为密钥库时构造 `new PemStore(storeContents, storeContents, keyPassword)`（证书链与私钥都来自同一文件），作为信任库时构造 `new PemStore(storeContents)`；失败抛 `InvalidConfigurationException("Failed to load PEM SSL keystore " + path, e)`。注意该异常消息仍写“keystore”，即使加载的是信任库。
- L426-433：`PemStore` 的解析器只识别 `CERTIFICATE` 与 `PRIVATE KEY` 两种块名（`BEGIN PRIVATE KEY`，即 PKCS#8；不识别 `BEGIN RSA PRIVATE KEY` 这类 PKCS#1 形式），私钥加载按 `RSA`、`DSA`、`EC` 三种 `KeyFactory` 依次尝试。
- L438-446：密钥库构造把 `keyPassword` 转 `char[]` 后调用 `createKeyStoreFromPem(privateKey, certificateChain, keyPassword)`；信任库构造 `createTrustStoreFromPem(trustStoreCerts)`。L458-461：`modified()` 恒返回 `false`（内联 PEM 的变化只能通过配置映射变化触发重建）。
- L463-474：`createKeyStoreFromPem()` 建一个 `KeyStore.getDefaultType()` 空库，把私钥与证书链以别名 `"kafka"` 写入，失败抛 `InvalidConfigurationException("Invalid PEM keystore configs", e)`。
- L476-490：`createTrustStoreFromPem()` 把每个证书依次以 `"kafka0"`、`"kafka1"`… 为别名写入，失败抛 `InvalidConfigurationException("Invalid PEM truststore configs", e)`。
- L492-503：`certs()` 用 `PemParser("CERTIFICATE")` 找块，空列表报 `At least one certificate expected, but none found`，再逐块用 X.509 `CertificateFactory` 生成证书。
- L505-536：`privateKey()`：要求恰好一个 `PRIVATE KEY` 块（空则 `Private key not provided`，多于一个则 `Expected one private key, but found ...`）；**没有 `ssl.key.password` 时按未加密 PKCS#8 直接解析**（L514-515）；给了口令时用 `EncryptedPrivateKeyInfo` 取算法名，再用 `SecretKeyFactory.getInstance(algorithm)` 与 `PBEKeySpec(keyPassword)` 生成密钥，`Cipher.getInstance(algorithm)` 解密取 `PKCS8EncodedKeySpec`（L516-524）。也就是说加密 PEM 的解密依赖 JDK 对该 `EncryptedPrivateKeyInfo` 算法（如 PBES2）的支持；官方文档 L228-232 也注明外部工具生成的加密密钥支持有限。最后依次尝试 RSA/DSA/EC 工厂，失败抛 `InvalidConfigurationException("Private key could not be loaded", firstException)`。
- L438-441 与 L505-524 合起来说明：**PEM 私钥口令只在 `ssl.key.password` 指定；`ssl.keystore.password` 在 PEM 下被显式拒绝**（L288-289、L295-296）。
- L547-588：`PemParser` 用正则匹配 `-----BEGIN <name>-----` 到 `-----END <name>-----` 之间的内容，允许块头后带编码参数行（`\s*[^\r\n]*:[^\r\n]*[\r\n]+` 重复），允许块前有额外文本；`pemEntries()` 去掉空白后做 Base64 解码；没有任何条目时抛 `InvalidConfigurationException("No matching " + name + " entries in PEM file")`。内联 PEM 值末尾缺换行时由 `pem + "\n"` 补齐（L578）。

## 3. `SslFactory`：实例化、动态重配置与兼容性校验

### 3.1 初始化（L87-108）

```java
        this.endpointIdentification = (String) configs.get(SslConfigs.SSL_ENDPOINT_IDENTIFICATION_ALGORITHM_CONFIG);

        // The input map must be a mutable RecordingMap in production.
        Map<String, Object> nextConfigs = (Map<String, Object>) configs;
        if (clientAuthConfigOverride != null) {
            nextConfigs.put(BrokerSecurityConfigs.SSL_CLIENT_AUTH_CONFIG, clientAuthConfigOverride);
        }
        SslEngineFactory builder = instantiateSslEngineFactory(nextConfigs);
        if (keystoreVerifiableUsingTruststore) {
            try {
                SslEngineValidator.validate(builder, builder);
            } catch (Exception e) {
                throw new ConfigException("A client SSLEngine created with the provided settings " +
                        "can't connect to a server SSLEngine created with those settings.", e);
            }
        }
```

- L88-90：`SslFactory` 只能配置一次，重复配置抛 `IllegalStateException`。
- L91-97：记录端点识别算法；若构造时给了 `clientAuthConfigOverride`（例如跨 broker 客户端强制某个 `ssl.client.auth`），会**直接改写传入的配置映射**。注释强调生产环境传入的必须是可变 `RecordingMap`；因此这个改写会反映到配置映射持有者的记录中。
- L98-107：`instantiateSslEngineFactory()`（L135-148）从 `ssl.engine.factory.class` 取类，`null` 时用 `DefaultSslEngineFactory`，否则用 `Utils.newInstance(...)` 反射创建并调用 `configure(configs)`；保存配置映射引用。若 `keystoreVerifiableUsingTruststore` 为真（跨 broker 监听器场景），用 `SslEngineValidator.validate(builder, builder)` 让**同一份配置**构建的客户端引擎与服务端引擎互相握手一次；失败抛 `ConfigException`（消息说明“用提供的设置创建的客户端引擎无法连接到用这些设置创建的服务端引擎”）。这相当于启动期的自检：证书链、信任库、主机名（校验时主机名为空、端点识别关闭，见 L417-424）不匹配会在启动时报错。
- `SslFactory` 构造参数 `keystoreVerifiableUsingTruststore` 的默认无参构造为 `false`（L64-66），是否启用取决于调用方（事件监听器/跨 broker 路径）。

### 3.2 重配置入口与 `peerHost`（L110-133、L196-255）

- L110-113：`reconfigurableConfigs()` 委托给当前引擎工厂（默认即第 1.4 节的 10 项）。
- L115-122：`validateReconfiguration()` 尝试 `createNewSslEngineFactory()`，把 `IllegalStateException` 包装为 `ConfigException`。
- L124-133：`reconfigure()` 真正生成新工厂；若返回的是同一个对象（未重建）则什么也不做；否则 `Utils.closeQuietly` 关闭旧工厂，替换引用，并记 INFO 日志（含新工厂的 keystore、truststore 对象）。
- L196-213：`createSslEngine(Socket)` 用 `peerHost(socket)` 得到对端主机字符串；`createSslEngine(peerHost, peerPort)` 按 `connectionMode` 调工厂的服务端或客户端方法，客户端传入 `endpointIdentification`。
- L249-251：`peerHost()` 用 `new InetSocketAddress(socket.getInetAddress(), 0).getHostString()`，**不触发反向 DNS 解析**。L215-247 的注释解释原因：客户端以主机名连接时用该主机名校验证书 SAN/CN；以 IP 连接且证书含 DNS SAN 时不应靠反向 DNS 通过校验；证书含 IP SAN 时直接用客户端看到的 IP 作为提示，避免依赖可能不安全的 DNS。服务端只知道客户端 IP，用 IP 作为会话缓存提示即可。

### 3.3 动态更新的逐项检查（L150-194）

```java
        Map<String, Object> nextConfigs = new HashMap<>(sslEngineFactoryConfig);
        copyMapEntries(nextConfigs, newConfigs, reconfigurableConfigs());
        if (clientAuthConfigOverride != null) {
            nextConfigs.put(BrokerSecurityConfigs.SSL_CLIENT_AUTH_CONFIG, clientAuthConfigOverride);
        }
        if (!sslEngineFactory.shouldBeRebuilt(nextConfigs)) {
            return sslEngineFactory;
        }
```

- L154-158：先复制旧配置，只把**可重配置集合**中的键从新配置覆盖进来（L266-289 的 `copyMapEntries` 只复制源映射中存在且键在集合中的项）。因此即使调用方在 `newConfigs` 中改了不可重配置项，也不会进入 `nextConfigs`；这些项的更新由配置框架另行拒绝（`SslConfigs.NON_RECONFIGURABLE_CONFIGS`）。之后再次应用 `clientAuthConfigOverride`。
- L159-161：若 `shouldBeRebuilt()` 为假（配置映射相等且文件未改），直接返回旧工厂，不产生新对象。
- L162-179：生成新工厂后检查：
  - 旧无密钥库、新有密钥库 → `ConfigException("Cannot add SSL keystore to an existing listener for which no keystore was configured.")`（L164-168）。
  - 旧有密钥库、新无密钥库 → `ConfigException("Cannot remove the SSL keystore from an existing listener for which a keystore was configured.")`（L170-173）。
  - 两边都有密钥库时，读取新配置中的 `ssl.allow.dn.changes`、`ssl.allow.san.changes`（默认均为 `false`，见 `BrokerSecurityConfigs` L123-131），调用 `CertificateEntries.ensureCompatible(newKeystore, oldKeystore, allowDnChanges, allowSanChanges)`（L175-178）。
- L180-183：旧无信任库、新有信任库 → `ConfigException("Cannot add SSL truststore to an existing listener for which no truststore was configured.")`。**反向（旧有、新无）在 L180-183 没有对应检查**；但若接下来 `keystoreVerifiableUsingTruststore` 为真且旧工厂有信任库或密钥库，会走 L184-188 的新旧互验，新工厂没有信任库时能否通过取决于互验结果（例如新服务端不需要信任库而旧客户端仍信任旧链时可能通过）。静态只能确认：添加被显式禁止，移除信任库没有单独的分支。
- L184-188：`keystoreVerifiableUsingTruststore` 为真，且旧工厂的信任库或密钥库存在时，调用 `SslEngineValidator.validate(sslEngineFactory, newSslEngineFactory)`：用**旧服务端+新客户端**、**新服务端+旧客户端**各握手一次（L409-415）。这确保轮换不会出现“旧客户端连不上新服务端”或“新客户端连不上旧服务端”；但注意校验引擎的主机名为空串且客户端端点识别算法为空串（L417-424），所以端点识别不在校验范围内。
- L190-193：以上任何异常都会被包装成 `ConfigException("Validation of dynamic config update of SSLFactory failed: ...")`，并以 debug 级别记录原始异常。**校验失败即拒绝这次动态更新，旧工厂保留**（因为赋值发生在 `reconfigure()` 返回之后，L129）。

### 3.4 `CertificateEntries` 的 DN 与 SAN 兼容规则（L296-395）

- L301-311：`create()` 遍历密钥库所有别名，只收集 `X509Certificate` 类型的证书（保存别名、`getSubjectX500Principal()` 与 SAN 集合）。
- L313-324：`ensureCompatible()` 当 `allowDnChanges` 为假时比对 DN 列表，当 `allowSanChanges` 为假时比对 SAN 列表。
- L326-348：DN 比对先要求新旧条目数量相等（否则报 `Keystore entries do not match, existing store contains %d entries, new store contains %d entries`）；再按枚举顺序逐项比较：`Principal.equals` 不等**且** `getName()` 忽略大小写也不等时才报 `Keystore DistinguishedName does not match: existing={alias=..., DN=...}, new={alias=..., DN=...}`。注释说明先比较 `Principal` 以忽略字段前后空白等规范差异，再比较 RFC2253 名称以兼容字段标签可打印/十六进制表示差异。也就是说 DN 相同（或 RFC2253 忽略大小写相同）的证书可以原地轮换。
- L350-366：SAN 比对比对同样要求数量相等；随后检查 `newEntry.subjectAltNames.containsAll(oldEntry.subjectAltNames)`，**不满足才报错**：新证书的 SAN 集合必须包含旧证书的全部 SAN；只删不加但增加新 SAN 是允许的，删除旧 SAN（或替换成别的）则被拒。注意该比较只检查“新包含旧”，若新旧 SAN 数量相同但内容不同（旧的有新没有的），会因不包含而报错。
- L368-374：构造时用 `Set.copyOf(altNames)`，将证书 SAN 的 `Collection<List<?>>` 转成不可变集合。
- 说明：`CertificateEntries` 只对密钥库（`keystore()`）调用；信任库的动态变化不受这两条 DN/SAN 规则限制（只需“不能新增”与互验通过）。

### 3.5 校验握手 `SslEngineValidator`（L397-495）

- L397-401 注释：校验器用于验证跨 broker 通信中密钥库的动态更新，检查用本 `SslFactory` 配置的密钥库与信任库能否成功握手。
- L409-415：`validate(old, new)` 调用两次单向组合：旧服务端↔新客户端，新服务端↔旧客户端。
- L417-424：校验用引擎的主机名为空串、端口 0，客户端端点识别算法为 `""`（关闭主机名校验），所以该校验只回答“证书链与信任锚能否互认”，不回答“主机名/SAN 是否匹配实际主机名”。
- L426-440：用内存缓冲驱动两个 `SSLEngine` 的 `beginHandshake()`/`wrap()`/`unwrap()`/委托任务直到双方完成；`finally` 中关闭双方。L448-493 的循环在 `NEED_WRAP`/`NEED_UNWRAP`/`NEED_TASK`/`FINISHED`/`NOT_HANDSHAKING` 间推进，出现意外状态抛 `SSLException`。
- 运行时成本：启动或每次动态更新时做两次内存 TLS 握手；未实测耗时。

## 4. `SslPrincipalMapper`：DN 到主体名的规则引擎（L30-38、L44-102、L104-214）

### 4.1 规则切分与解析（L30-81）

```java
    private static final String RULE_PATTERN = "(DEFAULT)|RULE:((\\\\.|[^\\\\/])*)/((\\\\.|[^\\\\/])*)/([LU]?).*?|(.*?)";
    private static final Pattern RULE_SPLITTER = Pattern.compile("\\s*(" + RULE_PATTERN + ")\\s*(,\\s*|$)");
    private static final Pattern RULE_PARSER = Pattern.compile(RULE_PATTERN);
```

- L30-32：规则串由逗号分隔，`RULE_SPLITTER` 允许规则前后空白与逗号后空白。`RULE:` 的模式与替换串中用 `\` 转义 `/` 或 `\`；末尾可选 `L` 或 `U` 标志，再之后的字符被 `.*?` 吞掉而不参与解析。
- L44-56：`splitRules()` 对 `null` 使用默认规则串 `DEFAULT`（来自 `BrokerSecurityConfigs.DEFAULT_SSL_PRINCIPAL_MAPPING_RULES`）；对整个串 `trim()` 后用 `RULE_SPLITTER` 逐段提取 `matcher.group(1)`。注意匹配循环不校验 `matcher.find()` 之间是否存在无法匹配的字符间隙：如果规则串中有不匹配 `RULE_SPLITTER` 的内容，这些内容会被跳过而不是直接报错（例如任意文本会被 `RULE_PATTERN` 最后一个分支 `(.*?)` 吞成一条规则，然后在下个阶段解析）。
- L58-81：`parseRules()` 逐条用 `RULE_PARSER.lookingAt()` 检查：
  - 规则串无法匹配或有多余子串 → `IllegalArgumentException("Invalid rule: ...")`（L62-67）。
  - 命中 `group(1)`（`DEFAULT`）→ 加入一条默认规则 `new Rule()`（L70-71）。注意注释 L69 写“empty rules are ignored”，但代码实际为 `DEFAULT` 添加规则；按代码理解。
  - 命中 `group(2)`（`RULE:` 分支）→ 以模式 `group(2)`、替换 `group(4)`、`group(6)` 是否 `L`/`U` 构造规则（L72-77）。
  - 两条都不命中（如空串落入最后分支）则跳过。`RULE:` 里模式与替换是否为空由正则 `((\\.|[^\\/])*)` 允许为空串。
- L83-91：`getName()` 按规则顺序依次 `apply()`，**严格返回第一条返回非 `null` 的结果**；所有规则都不匹配时抛 `NoMatchingRule("No rules apply to " + distinguishedName + ", rules " + rules)`。`NoMatchingRule` 继承 `IOException`（L98-102），是受检异常，调用方必须处理。若调用方把 `DEFAULT` 放在规则链最末，则其返回原 DN，不会抛出；若没有任何规则匹配且没有 `DEFAULT`，认证路径如何处理该异常取决于调用方（`DefaultKafkaPrincipalBuilder` 未归档，见第 6 节）。

### 4.2 匹配、替换与大小写（L104-189）

```java
        String apply(String distinguishedName) {
            if (isDefault) {
                return distinguishedName;
            }

            String result = null;
            final Matcher m = pattern.matcher(distinguishedName);

            if (m.matches()) {
                result = distinguishedName.replaceAll(pattern.pattern(), escapeLiteralBackReferences(replacement, m.groupCount()));
            }

            if (toLowerCase && result != null) {
                result = result.toLowerCase(Locale.ENGLISH);
            } else if (toUpperCase && result != null) {
                result = result.toUpperCase(Locale.ENGLISH);
            }

            return result;
        }
```

- L113-119：`DEFAULT` 规则没有模式与替换，`apply()` 直接返回传入的 DN（L130-132）。
- L121-127：`Rule` 构造时把模式串编译为 `Pattern`；`replacement` 原样保存。
- L134-139：`m.matches()` 要求**整个 DN 都被模式匹配**（不是部分查找），匹配后对整个 DN 执行 `replaceAll(pattern, escapedReplacement)`。因为已经整串匹配，`replaceAll` 实际上等价于用捕获组构造替换结果；但调用的是 `replaceAll`，所以替换串里的 `$n` 会被当作捕获组引用，由 L154-189 的 `escapeLiteralBackReferences()` 预先处理无效引用。
- L141-145：匹配成功且结果非空时，若标志为 `L` 或 `U`，分别以 `Locale.ENGLISH` 转小写或大写；`L` 优先于 `U`（解析阶段两者不会同时为真，因为 `group(6)` 只能取 `L`、`U` 或空）。
- L150-189：`escapeLiteralBackReferences()` 的规则：没有捕获组时原样返回；对替换串中的每个 `$<数字>`，忽略前导 0 的（如 `$0` 不变）；把数字解析为索引后，若大于捕获组数且 `>= 10`，反复除以 10 直到不大于捕获组数或小于 10；仍大于捕获组数则在该 `$` 前插入反斜杠把它转义为字面量。示例（注释 L150-152）：若有 3 个捕获组而替换值是 `$1@$4`，`$4` 被当成字面量 `"$4"`。另有 `$123` 在不足 123 组时依次尝试 12、1 的说明（L169-172）。
- 未在 `RULE_PATTERN` 中看到对替换串内逗号的特殊保护：`RULE_SPLITTER` 以逗号分隔规则，规则的模式或替换若需包含逗号需依赖转义规则（`\\.` 可匹配任意转义字符，包括 `\,`），否则会被拆成下一条规则。这是从正则字面读出的限制，未做行为测试。
- 官方文档 `authorization-and-acls.md` L64-88 给出 SSL 映射规则示例（如 `RULE:^CN=(.*?),OU=ServiceUsers.*$/$1/L,DEFAULT` 形式）并说明规则按顺序求值、首条匹配生效；`security-model.md` L65 说明 mTLS 完成后会应用映射规则得到 `KafkaPrincipal`。具体示例文字以归档文档为准，本注释不重复抄写。

## 5. 与配置、监听器、审计的衔接（静态观察）

- 监听器层面：`listener-configuration.md` L43-47 用 `listener.security.protocol.map` 把监听器名映射为四种安全协议；L68-70 说明 `inter.broker.listener.name`/`security.inter.broker.protocol` 默认 `PLAINTEXT`，`controller.listener.names` 不能与跨 broker 监听器同名；L72-83 说明只承担 broker 角色的节点也必须声明 controller 监听器配置。安全协议为 `SSL` 或 `SASL_SSL` 的监听器才会走到本注释的 TLS 路径；`ssl.client.auth` 只影响服务端是否请求/要求客户端证书。
- 双向认证的部署前提（官方文档 `encryption-and-authentication-using-ssl.md`）：L196 写 `requested`/`required` 需要 broker 配置信任库；L228-232 写 PEM 支持自 2.7.0 起、PEM 不使用 store 口令、加密私钥支持有限；L234-250 写客户端证书需含 `clientAuth`（及 `serverAuth`）扩展用途、需提供中间证书、复制文件时要保留扩展；L270-276 列出可选配置（信任库口令可选但强烈建议、`requested` 劝退、启用协议示例、类型 JKS、`SecureRandom`）。这些说明与本注释第 1、2 节源码分支一致。
- 主体映射：`SslPrincipalMapper` 只负责把 DN 转成主体名字符串；它何时被调用、映射失败的 `NoMatchingRule` 如何处理、最终 `KafkaPrincipal` 的构造都在 `DefaultKafkaPrincipalBuilder` 内（`BrokerSecurityConfigs` L73-84 说明默认构建器对 SSL 会话应用 `ssl.principal.mapping.rules`，未要求客户端证书且无证书时为 `ANONYMOUS`）。该类未归档，本注释不推断其细节。
- 审计与日志观察点：`createSslClientAuth()` 的 warn 日志（非法 `ssl.client.auth` 回退 NONE，L221-224）；`SslFactory.reconfigure()` 的 INFO 日志（新工厂 keystore/truststore 对象，L130-131）；`DefaultSslEngineFactory` 的 debug 日志（上下文创建，L264-265）与 error 日志（读取修改时间失败，L390）；`FileBasedStore` 的 URI 路径在异常消息中出现（L382）。这些文本格式来自代码，是否被具体日志配置采集取决于 `log4j2.yaml`（见注释 05）与部署。

## 6. 未覆盖范围与静态阅读的边界

- 未归档 `DefaultKafkaPrincipalBuilder`、`CommonNameLoggingSslEngineFactory`、`SaslClientAuthenticator`、网络层 `Selector`/`SslTransportLayer`、`PemParser` 之外的 PEM 工具与 `ConfigProvider` 解析实现；有关“DN 何时被映射”“映射失败是否断开连接”“证书吊销检查”“TLS 会话恢复”“跨 broker 与控制器 PKI 的差异”等问题，本注释只记录已归档类中的行为，不作推断。
- 未实测：JKS/PKCS12/PEM 的实际加载兼容性、加密 PEM 在不同 JDK 上的解密、`ssl.protocol`/`ssl.enabled.protocols` 组合下的协商结果、`ssl.client.auth=requested` 时客户端不提供证书的连接结果、`SslEngineValidator` 的握手耗时与在含中间证书/多条目 keystore 时的表现、`ssl.principal.mapping.rules` 各类边界正则的实际匹配结果（含转义逗号、无效反向引用）。以上均为静态阅读结论。
- 额外的文档差异：归档的 `encryption-and-authentication-using-ssl.md` L273 的启用协议示例含较旧版本（如 `TLSv1.1`、`TLSv1`），这只是文档示例，不代表 4.4.0 默认值；默认值以 `SslConfigs` L58 为准。
