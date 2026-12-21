# 注释 02：SCRAM 凭据与服务端校验

本注释静态阅读 Apache Kafka 4.4.0 的 SCRAM 服务端实现与 PLAIN 对照：机制参数、RFC 5802 的密钥派生与消息格式、服务端挑战响应与 proof 校验、回调处理器、元数据记录与字符串持久化格式、控制器侧凭据增删改的校验与记录生成，以及 SASL/PLAIN 的用户名口令校验与工厂过滤。

固定上游：

- `apache/kafka`，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，许可 Apache-2.0。

原文件（路径相对仓库根，原文在 [`../上游原文/kafka-4.4.0/`](../上游原文/kafka-4.4.0/LICENSE) 下同名位置）：

- `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramMechanism.java`
- `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramFormatter.java`
- `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramMessages.java`
- `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramSaslServer.java`
- `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramServerCallbackHandler.java`
- `clients/src/main/java/org/apache/kafka/common/security/scram/internals/ScramCredentialUtils.java`
- `metadata/src/main/java/org/apache/kafka/metadata/ScramCredentialData.java`
- `metadata/src/main/java/org/apache/kafka/controller/ScramControlManager.java`
- `clients/src/main/java/org/apache/kafka/common/security/plain/internals/PlainSaslServer.java`

说明：代码块为上游原文节选，除省略号外未改动代码；以 `//` 或正文形式出现的中文为本库补写注释。行号均指固定提交中的原文件行号，不是本文件的页内行号。下文涉及的运行时行为全部来自静态阅读，未编译、未启动 broker，未执行 `kafka-configs.sh`、`kafka-storage.sh` 或任何客户端。

---

## 1. `ScramMechanism`：两种机制与迭代次数边界（L24-33、L51-64、L94-104）

```java
    SCRAM_SHA_256((byte) 1, "SHA-256", "HmacSHA256", 4096, 16384),
    SCRAM_SHA_512((byte) 2, "SHA-512", "HmacSHA512", 4096, 16384);
```

- L24-29：类前注释说明本枚举与 `org.apache.kafka.clients.admin.ScramMechanism` 重复定义，两处的 `type` 字段必须一致且不得更改，因为它同时用于 `ScramCredentialUpsertion` 与内部 `UserScramCredentialRecord`。这解释了为什么控制器 `ScramControlManager` 在 `finishUpsertion()` 里先把管理侧枚举按 `mechanismName()` 转成这里的内部枚举再计算密钥（L261-263）。
- L32-33：`SCRAM_SHA_256` 的 `type` 为 1、哈希 `SHA-256`、MAC `HmacSHA256`；`SCRAM_SHA_512` 的 `type` 为 2、哈希 `SHA-512`、MAC `HmacSHA512`。两者最小迭代次数都是 4096、最大都是 16384（L58-63 赋给字段）。这两个边界在服务端登录与控制器写入两侧各校验一次（本注释第 4.3、6.3 节）。
- L59：机制名不是写死的字符串，而是构造时由 `"SCRAM-" + hashAlgorithm` 拼出，因此机制名分别为 `SCRAM-SHA-256`、`SCRAM-SHA-512`，与官方文档的机制列表一致（`authentication-using-sasl.md` L96-102）。
- L86-96：`forMechanismName()` 按机制名查不可变映射，未命中返回 `null`；`mechanismNames()` 返回只读键集合；`isScram()` 判断名称是否属于两种 SCRAM 机制。`ScramSaslServer.ScramSaslServerFactory.createSaslServer()` 在 L251-254 用 `isScram()` 拒绝其它机制名，并列出支持的机制集合。
- L102-104：`type()` 返回的是持久化编码（1 或 2），不是迭代次数或算法编号；同一数值在元数据记录 `UserScramCredentialRecord.mechanism` 中落盘。

## 2. `ScramFormatter`：RFC 5802 的派生与编解码（L42-55、L57-87、L89-103）

```java
    public byte[] hmac(byte[] key, byte[] bytes) throws InvalidKeyException {
        mac.init(new SecretKeySpec(key, mac.getAlgorithm()));
        return mac.doFinal(bytes);
    }

    public byte[] hash(byte[] str) {
        return messageDigest.digest(str);
    }
```

- L42-49：四个字面量正则用于 `=`、`,` 的转义与反转义；实例持有 `MessageDigest`、`Mac` 与 `SecureRandom`。注意 `ScramFormatter` 不是线程安全的：每次 `hmac()`/`hash()` 都复用同一个 `Mac`/`MessageDigest` 实例。源码里每个 `ScramSaslServer` 构造自己的 `formatter`（`ScramSaslServer.java` L81），控制器 `finishUpsertion()` 也是每次新建（`ScramControlManager.java` L266）。
- L51-55：构造时按机制的 `hashAlgorithm()` 与 `macAlgorithm()` 取算法实例，`SecureRandom` 每次新建。
- L57-60：`hmac()` 以给定字节为密钥初始化 MAC，再计算 `HMAC(key, bytes)`。`SecretKeySpec(key, mac.getAlgorithm())` 的算法参数用的是 `Mac` 自己的算法名（如 `HmacSHA256`）。
- L62-64：`hash()` 直接调用摘要。
- L66-73：`xor()` 要求两个数组等长，否则抛 `IllegalArgumentException`。
- L75-87：`hi(str, salt, iterations)` 是 RFC 5802 定义的迭代函数：先算 `U1 = HMAC(str, salt || 0x00000001)`，再对 `i = 2..iterations` 反复 `Ui = HMAC(str, U(i-1))` 并与结果异或，返回 `U1 xor U2 xor ...`。循环从 2 开始，因此 `iterations = 1` 时只返回 `U1`；负数或 0 不会进入循环，但上层有最小迭代次数校验（本注释 4.3 与 6.3），客户端解析 `i=` 时也检查 `<= 0`（第 3.2 节）。
- L89-95：`normalize()` 只是一个 `toBytes()`（UTF-8 编码），`saltedPassword()` 即 `hi(UTF8(password), salt, iterations)`。**静态可见源码未调用 SASLprep 或其他 Unicode 规范化**：与 RFC 5802 中“密码应经 SASLprep 处理”的表述相比，这里是直接 UTF-8。这一点只有代码为证，未做跨客户端互操作验证。

## 3. `ScramFormatter`：`ClientKey`/`StoredKey`/`ServerKey` 与盐（L97-103、L140-151、L153-192）

```java
    public byte[] clientKey(byte[] saltedPassword) throws InvalidKeyException {
        return hmac(saltedPassword, toBytes("Client Key"));
    }

    public byte[] storedKey(byte[] clientKey) {
        return hash(clientKey);
    }
```

- L97-103：`ClientKey = HMAC(SaltedPassword, "Client Key")`，`StoredKey = H(ClientKey)`。`StoredKey` 是客户端证明校验的锚点，服务端不保存明文口令也不保存 `ClientKey`（本类只把 `ClientKey` 用作中间量）。
- L140-142：`storedKey(clientSignature, clientProof) = H(clientSignature XOR proof)`。服务端在最终消息里先由保存的 `StoredKey` 重算 `ClientSignature = HMAC(StoredKey, AuthMessage)`，再与客户端送来的 `proof` 异或并求摘要，最后与保存的 `StoredKey` 做常量时间比较（`ScramSaslServer.java` L229-233）。这一步把证明验证转成了“摘要是否相等”。
- L144-151：`ServerKey = HMAC(SaltedPassword, "Server Key")`；`ServerSignature = HMAC(ServerKey, AuthMessage)`，服务端在验证客户端 proof 通过后用保存的 `ServerKey` 算出 `ServerSignature` 放进 `ServerFinalMessage` 的 `v=`（`ScramSaslServer.java` L154-156），供客户端反向认证服务端。
- L118-120：`AuthMessage = ClientFirstMessageBare + "," + ServerFirstMessage + "," + ClientFinalMessageWithoutProof`，三段顺序固定。
- L122-132：`clientSignature()` 用 `StoredKey` 计算；`clientProof()` 计算 `ClientKey XOR ClientSignature`。`clientProof()` 依赖 `saltedPassword`，是客户端侧（或生成凭据时的等价计算）使用的路径；服务端校验只走 L140-142。
- L153-159：随机串 `new BigInteger(130, random).toString(36)`，约 130 位熵、base36 输出；`secureRandomBytes()` 把该随机串再按 UTF-8 取字节（L161-167）。`generateCredential(password, iterations)`（L173-181）用这个随机串作为盐的字节，再调 `saltedPassword()` 并委托 L183-192 的重载。也就是说**盐是随机串的 UTF-8 字节，而非固定 16/32 字节的随机字节数组**；这是源码字面行为，未做统计检验。
- L183-192：`generateCredential(salt, saltedPassword, iterations)` 由 `saltedPassword` 算出 `ClientKey`、`StoredKey` 与 `ServerKey`，返回 `ScramCredential`。
- L105-116：`saslName()` 把用户名中的 `=` 换成 `=3D`、`,` 换成 `=2C`（顺序是先 `=` 后 `,`，替换都使用 `Matcher.quoteReplacement`）；反函数 `username()` 先把 `=2C` 还原成逗号，再检查剩余字符串中是否还有 `=`（出现则抛 `IllegalArgumentException("Invalid username: ...")`），最后把 `=3D` 还原为 `=`。因此含 `=` 或 `,` 的用户名需按 RFC 5802 转义，非法转义会被服务端拒绝。

## 4. `ScramMessages`：四个消息的格式与限制（L36-57、L59-127、L129-180、L181-235、L236-287）

### 4.1 公共字符类与基类（L36-57）

- L38-46：正则片段分别为：`ALPHA` 仅字母；`VALUE_SAFE` 为 `0x01-0x7F` 中除 `=`、`,` 外的字符；`VALUE` 为 `0x01-0x7F` 中除 `,` 外的字符；`PRINTABLE` 为 `0x21-0x7E` 中除 `,` 外的字符；`SASLNAME` 允许普通安全字符或 `=2C`、`=3D`；`BASE64` 允许标准 Base64 字符与结尾填充；`RESERVED` 是可选 `m=...`；`EXTENSIONS` 是若干个 `,key=value`。
- L50-52：所有消息以 `toBytes()` 输出 UTF-8 字节。

### 4.2 `ClientFirstMessage`（L59-127）

```java
        private static final Pattern PATTERN = Pattern.compile(String.format(
                "n,(a=(?<authzid>%s))?,%sn=(?<saslname>%s),r=(?<nonce>%s)(?<extensions>%s)",
                SASLNAME,
                RESERVED,
                SASLNAME,
                PRINTABLE,
                EXTENSIONS));
```

- L59-66：注释明确“只支持 gs2-header `n`”且“扩展被忽略”。正则要求报文以 `n,` 开头；可选 `a=` 授权标识；可选保留的 `m=` 字段；必须含 `n=<saslname>`、`r=<nonce>`；尾部为扩展。
- L81-93：解析失败抛 `SaslException("Invalid SCRAM client first message format: ...")`，该消息会把原始报文拼进异常文本（服务端最终是否透传取决于上层 `SaslServerAuthenticator` 的异常分支，见注释 01 第 7 节）；`authzid` 缺失时置空串；扩展字符串若以逗号开头则去掉首字符后交给 `ScramExtensions`，否则用空扩展。
- L94-99：服务端/测试用的构造重载把 `authorizationId` 固定为空串（注释：gs2-header 未指定可选 authzid）。
- L109-126：`gs2Header()` 输出 `"n," + authorizationId + ","`；`clientFirstMessageBare()` 输出 `n=<saslname>,r=<nonce>`，有扩展时追加 `,key=value`（按 `extensions.map()` 的 `Utils.mkString` 顺序）；`toMessage()` 为二者拼接。这一段串正是后续 `AuthMessage` 的第一部分。

### 4.3 `ServerFirstMessage`（L129-180）

- L137-142：正则 `[m=...]r=<nonce>,s=<salt>,i=<iterations>[,ext...]`；盐只允许标准 Base64，迭代次数只允许数字。
- L150-158：格式不符、迭代次数不是整数或 `<= 0` 都抛 `SaslException`；`NumberFormatException` 被包装为 `SaslException("... invalid iterations", e)`。这是客户端解析服务端首条消息时的检查（服务端构造时 `iterations` 来自已保存凭据，见第 5 节与第 6 节的不小于 4096 检查）。
- L159-161：nonce 原样取用；盐做 Base64 解码。
- L163-167：服务端构造时 `nonce = clientNonce + serverNonce`，把客户端随机串与服务端随机串拼接，与 RFC 5802 的做法一致。
- L177-179：序列化为 `r=<nonce>,s=<base64 salt>,i=<iterations>`。

### 4.4 `ClientFinalMessage` 与 `ServerFinalMessage`（L181-235、L236-287）

- L189-194：`ClientFinalMessage` 正则 `c=<base64 channel binding>,r=<nonce>[,ext...],p=<base64 proof>`。
- L199-208：解析失败抛 `SaslException`；`channelBinding` 与 `proof` 做 Base64 解码。Kafka 的 SCRAM 机制本身不提供完整性/隐私层（`ScramSaslServer.wrap()/unwrap()` 直接抛异常，L203-215），这里的 `c=` 字段只作为 `AuthMessage` 的一部分参与签名。
- L225-229：`clientFinalMessageWithoutProof()` 输出 `c=<base64>,r=<nonce>`；L230-234 的 `toMessage()` 再追加 `,p=<base64 proof>`。注意 `withoutProof` 形式同样是由解码后再编码得到的规范化字符串，而不是原始切片。
- L243-287：`ServerFinalMessage` 只允许两种形式之一：`e=<错误值>` 或 `v=<base64 签名>`，后者允许紧跟扩展。L257-269 先尝试取 `error` 组，取不到则为 `null` 并解析签名；两者互斥。

## 5. `ScramSaslServer`：状态机与两步交换（L56-84、L96-172）

```java
    enum State {
        RECEIVE_CLIENT_FIRST_MESSAGE,
        RECEIVE_CLIENT_FINAL_MESSAGE,
        COMPLETE,
        FAILED
    }
```

- L49-55：类注释写明这是 `SaslServer` 实现，配合回调处理器与“基于凭据存储”的管理器；注释里仍提到 Zookeeper-based password store，这是历史表述，在 KRaft 模式下凭据实际存放在元数据日志（`authentication-using-sasl.md` L288）。
- L59：唯一“支持的扩展”是 `ScramLoginModule.TOKEN_AUTH_CONFIG`（即 `tokenauth`），用于委托令牌认证（官方文档 L852-867）。L102-105：若客户端首条消息带了集合之外的扩展，只打一条 debug 日志“Unsupported extensions will be ignored”，**并未从 `scramExtensions` 中剔除**；这些扩展仍参与 `clientFirstMessageBare()` 的序列化与 `AuthMessage`。静态可见的是日志行为，是否视为“忽略”取决于它对后续扩展查询的影响（`getNegotiatedProperty()` 只返回支持的扩展名，L192-193）。
- L61-77：四个状态；字段包括机制、格式化器、回调处理器、`clientFirstMessage`、`serverFirstMessage`、`scramExtensions`、`scramCredential`、`authorizationId` 与 `tokenExpiryTimestamp`（令牌认证时非空）。
- L79-84：构造时创建 `ScramFormatter`，初始状态为 `RECEIVE_CLIENT_FIRST_MESSAGE`。

### 5.1 首条消息：查凭据、校验授权标识与最小迭代次数（L99-145）

```java
                        if (scramExtensions.tokenAuthenticated()) {
                            DelegationTokenCredentialCallback tokenCallback = new DelegationTokenCredentialCallback();
                            credentialCallback = tokenCallback;
                            callbackHandler.handle(new Callback[]{nameCallback, tokenCallback});
                            if (tokenCallback.tokenOwner() == null)
                                throw new SaslException("Token Authentication failed: Invalid tokenId : " + username);
                            this.authorizationId = tokenCallback.tokenOwner();
                            this.tokenExpiryTimestamp = tokenCallback.tokenExpiryTimestamp();
                        } else {
                            credentialCallback = new ScramCredentialCallback();
                            callbackHandler.handle(new Callback[]{nameCallback, credentialCallback});
                            this.authorizationId = username;
                            this.tokenExpiryTimestamp = null;
                        }
```

- L100-106：解析客户端首条消息，取扩展，生成服务端随机串 `serverNonce`（`formatter.secureRandomString()`）。
- L108-110：`saslName` 经 `ScramFormatter.username()` 反转义成用户名（非法转义在这里抛 `IllegalArgumentException`，会被 L143-144 的 `catch (Throwable)` 包装成 `SaslException("... Credentials could not be obtained", e)`）；构造 `NameCallback` 传给回调处理器。
- L112-119：若扩展含 `tokenauth`，用 `DelegationTokenCredentialCallback`，回调处理器填令牌凭据、令牌所有者与到期时间；`tokenOwner() == null` 视为无效 tokenId 并抛 `SaslException`（消息带 `username`）；授权标识取令牌所有者，**不是客户端声明的用户名**；同时记下 `tokenExpiryTimestamp`。
- L120-125：普通 SCRAM 分支用 `ScramCredentialCallback` 查用户凭据，授权标识即用户名，到期时间为空。
- L126-128：回调未返回凭据（用户不存在或机制无凭据）时抛通用 `SaslException("Authentication failed: Invalid user credentials")`；不区分“用户不存在”与“机制未登记”，避免向未认证客户端泄露账号是否存在。
- L129-131：若客户端首条消息带了非空 `authzid` 且与用户名不同，抛 `SaslAuthenticationException("Authentication failed: Client requested an authorization id that is different from username")`。PLAIN 分支有同样的检查（第 8.1 节 L107-108）。
- L133-134：保存的凭据迭代次数小于机制最小值（4096）时抛 `SaslException("Iterations ... is less than the minimum ... for ...")`。所以历史上用低迭代次数生成的凭据无法再登录；控制器写入侧也拒绝低于 4096 的更新（第 6.3 节 `validateUpsertion()`）。
- L135-140：构造 `ServerFirstMessage(clientNonce, serverNonce, salt, iterations)`，状态切到 `RECEIVE_CLIENT_FINAL_MESSAGE` 并返回其字节。
- L141-145：`SaslException` 与 `AuthenticationException` 原样重抛；其它 `Throwable` 统一包装成 `SaslException("Authentication failed: Credentials could not be obtained", e)`，不让内部异常细节直接到达客户端。

### 5.2 最终消息：nonce、proof 与服务器签名（L147-162、L227-237）

```java
                case RECEIVE_CLIENT_FINAL_MESSAGE:
                    try {
                        ClientFinalMessage clientFinalMessage = new ClientFinalMessage(response);
                        if (!clientFinalMessage.nonce().equals(serverFirstMessage.nonce())) {
                            throw new SaslException("Invalid client nonce in the final client message.");
                        }
                        verifyClientProof(clientFinalMessage);
                        byte[] serverKey = scramCredential.serverKey();
                        byte[] serverSignature = formatter.serverSignature(serverKey, clientFirstMessage, serverFirstMessage, clientFinalMessage);
                        ServerFinalMessage serverFinalMessage = new ServerFinalMessage(null, serverSignature);
                        clearCredentials();
                        setState(State.COMPLETE);
                        return serverFinalMessage.toBytes();
                    } catch (InvalidKeyException e) {
                        throw new SaslException("Authentication failed: Invalid client final message", e);
                    }
```

- L150-152：最终消息的 nonce 必须与服务端首条消息中拼接后的 nonce 完全相等，否则拒绝。这绑定了两步交换属于同一会话。
- L153：`verifyClientProof()`（L227-237）用保存的 `StoredKey` 重算 `ClientSignature`，把 `ClientSignature XOR proof` 求摘要得到 `computedStoredKey`，用 `MessageDigest.isEqual()` 与保存的 `StoredKey` 做**常量时间比较**；不相等抛 `SaslException("Invalid client credentials")`。这里的比较顺序是“先算再比”，不会把保存的 `StoredKey` 直接暴露给客户端。
- L154-159：验证通过后取保存的 `ServerKey` 计算 `ServerSignature`，封装 `ServerFinalMessage(null, serverSignature)`（`v=` 形式），**在返回之前** `clearCredentials()` 清空 `scramCredential`、`clientFirstMessage`、`serverFirstMessage`，然后置 `COMPLETE` 并返回。
- L160-161：`InvalidKeyException` 包装为 `SaslException("Authentication failed: Invalid client final message", e)`。
- L164-165：其它状态再次调用 `evaluateResponse()` 会抛 `IllegalSaslStateException("Unexpected challenge in Sasl server state ...")`。

### 5.3 失败清理、授权标识与协商属性（L167-243）

- L167-171：任何 `SaslException | AuthenticationException` 都会先 `clearCredentials()` 再把状态置为 `FAILED`，然后重抛；因此失败后 `isComplete()` 为假，也无法继续交换。
- L175-179：只有 `COMPLETE` 才允许取授权标识，否则抛 `IllegalStateException`。
- L187-196：`CREDENTIAL_LIFETIME_MS_SASL_NEGOTIATED_PROPERTY_KEY` 返回 `tokenExpiryTimestamp`（普通 SCRAM 为 `null`）；受支持的扩展名返回其值；其它返回 `null`。上层 `SaslServerAuthenticator` 依据这个寿命值限制重认证窗口（注释 01 第 9 节）。
- L198-201：`isComplete()` 等价于状态为 `COMPLETE`。
- L203-215：`unwrap()`/`wrap()` 无论完成与否都不可用：未完成抛“交换未完成”，完成后抛“SCRAM 不提供完整性或隐私”。因此 SCRAM 只完成身份认证，通道加密依赖 `SASL_SSL` 的 TLS 层。
- L239-243：`clearCredentials()` 把凭据与两条首消息引用置空，避免凭据对象在认证完成后仍被当前 `SaslServer` 持有。
- L245-267：工厂 `ScramSaslServerFactory.createSaslServer()` 拒绝非 SCRAM 机制，支持时按名称创建；`getMechanismNames()` 返回两种机制名。

## 6. 回调处理器、持久化格式与控制器写入路径

### 6.1 `ScramServerCallbackHandler`（L37-45、L52-71）

```java
            else if (callback instanceof DelegationTokenCredentialCallback) {
                DelegationTokenCredentialCallback tokenCallback = (DelegationTokenCredentialCallback) callback;
                tokenCallback.scramCredential(tokenCache.credential(saslMechanism, username));
                tokenCallback.tokenOwner(tokenCache.owner(username));
                TokenInformation tokenInfo = tokenCache.token(username);
                if (tokenInfo != null)
                    tokenCallback.tokenExpiryTimestamp(tokenInfo.expiryTimestamp());
            } else if (callback instanceof ScramCredentialCallback) {
                ScramCredentialCallback sc = (ScramCredentialCallback) callback;
                sc.scramCredential(credentialCache.get(username));
            }
```

- L37-45：处理器持有普通用户 SCRAM 凭据缓存 `credentialCache` 与委托令牌缓存 `tokenCache`；`configure()` 记录当前机制名（L48-50）。也就是说同一处理器实例按机制配置，因为令牌缓存的键是“机制 + 用户名”。
- L52-71：遍历回调数组，先取 `NameCallback` 的默认名作为用户名；遇到令牌回调时依次填入令牌的 SCRAM 凭据（`tokenCache.credential(mechanism, username)`）、所有者（`owner(username)`）与到期时间（`token(user).expiryTimestamp()`，令牌信息不存在则保持未设）；遇到普通 `ScramCredentialCallback` 时从 `credentialCache.get(username)` 取；其它回调类型抛 `UnsupportedCallbackException`。
- 与第 5 节对照：普通分支的用户名就是客户端申明的 `username`；令牌分支的用户名是 tokenId，`ScramSaslServer` 随后把授权标识设为 `tokenOwner`。两条路径都在同一个 `evaluateResponse()` 首消息分支里完成，差异只在使用的回调和得到的授权标识/到期时间。

### 6.2 `ScramCredentialData` 与 `ScramCredentialUtils`：记录与字符串

```java
public record ScramCredentialData(byte[] salt, byte[] storedKey, byte[] serverKey, int iterations) {
```

- `ScramCredentialData.java` L32：四个字段即元数据记录保存的全部凭据材料，不含明文口令、`ClientKey` 或 `SaltedPassword`。L33-41 从 `UserScramCredentialRecord` 读四字段；L43-54 反向构造记录时 `setMechanism(mechanism.type())` 用的是 `clients.admin.ScramMechanism`（管理侧枚举）的 `type()`；L56-58 转 `ScramCredential`；L81-89 的 `toString()` 把四个字段全部写成 `[hidden]`，避免日志或异常打印凭据。类注释 L27-30 写“Represents the ACLs in the metadata image”，是从 ACL 类复制来的过期表述，实际字段是 SCRAM 凭据；以字段与调用点为准。
- `ScramCredentialUtils.java` L26-33 注释给出持久化字符串格式：`salt=<salt>,stored_key=<stored_key>,server_key=<server_key>,iterations=<iterations>`。
- L43-53：`credentialToString()` 把盐、`StoredKey`、`ServerKey` 做标准 Base64，迭代次数用十进制，四项以逗号连接，顺序固定。
- L55-66：`credentialFromString()` 先按逗号与等号拆成 `Properties`（L68-78，段内没有 `=` 或 `=` 在首位即抛 `IllegalArgumentException`），**必须恰好四个键**且四键齐全，否则抛 `IllegalArgumentException("Credentials not valid: ...")`；随后 Base64 解码三项、整数解析迭代次数并重建 `ScramCredential`。注意 L59 的异常消息把原始字符串拼了进去，若这条消息被记录到日志，会包含 Base64 凭据材料本身；是否记录取决于调用方。
- L80-85：`createCache()` 只为启用的机制创建凭据缓存。

### 6.3 `ScramControlManager`：凭据的增、删、改（L175-258、L260-322、L324-348）

```java
    public ControllerResult<AlterUserScramCredentialsResponseData> alterCredentials(
        AlterUserScramCredentialsRequestData request,
        MetadataVersion metadataVersion
    ) {
        boolean scramIsSupported = metadataVersion.isScramSupported();
```

- L175-178：注释说明传入 `MetadataVersion` 是为了在版本过低时给调用方返回响应。
- L183-207：先处理删除项：同一用户名若已在删除映射中则报 `DUPLICATE_RESOURCE`（消息“A user credential cannot be altered twice in the same request”）；元数据版本不支持 SCRAM 报 `UNSUPPORTED_VERSION`；再调用 `validateDeletion()`。L208-228 处理更新项：如果该用户名已在删除或更新集合里（同一请求内先删后改或重复改）同样报 `DUPLICATE_RESOURCE`；版本检查同上；再 `validateUpsertion()`。注意 L189、L209 用 `userToError.containsKey(name)` 跳过已有错误的用户，错误只记第一条。
- L229-239：对每个删除项，响应置 `NONE`，记录一条 `RemoveUserScramCredentialRecord(name, mechanism)`（版本 0）。
- L240-250：对每个更新项调用 `finishUpsertion()`，成功则响应置 `NONE`，失败就把错误放回 `userToError`；**`finishUpsertion()` 在失败前可能没有追加记录，但成功追加的记录与错误项是分开的**。
- L251-256：错误项按用户名写入响应结果，带错误码与消息。
- L257：返回 `ControllerResult.atomicOf(records, response)`，记录列表整体提交。

```java
    static ApiError finishUpsertion(List<ApiMessageAndVersion> records, ScramCredentialUpsertion upsertion) {
        org.apache.kafka.common.security.scram.internals.ScramMechanism internalMechanism = 
                org.apache.kafka.common.security.scram.internals.ScramMechanism.forMechanismName(
                ScramMechanism.fromType(upsertion.mechanism()).mechanismName());

        try { // Convert from saltedPassword to storedKey and serverKey
            ScramFormatter formatter = new ScramFormatter(internalMechanism);

            records.add(new ApiMessageAndVersion(new UserScramCredentialRecord().
                setName(upsertion.name()).
                setMechanism(upsertion.mechanism()).
                setSalt(upsertion.salt()).

                // Convert from saltedPassword to storedKey and serverKey
                setStoredKey(formatter.storedKey(formatter.clientKey(upsertion.saltedPassword()))).
                setServerKey(formatter.serverKey(upsertion.saltedPassword())).
                setIterations(upsertion.iterations()), (short) 0));

        } catch (Throwable e) {
            return ApiError.fromThrowable(e);
        }
        return ApiError.NONE;
    }
```

- L261-263：**把管理侧枚举转换为内部枚举**：`ScramMechanism.fromType(upsertion.mechanism())` 得到 `SCRAM_SHA_256`/`SCRAM_SHA_512`/`UNKNOWN`，再按 `mechanismName()` 查内部枚举。若 `fromType` 返回 `UNKNOWN`，`forMechanismName("UNKNOWN")` 返回 `null`，后续 `new ScramFormatter(null)` 触发空指针，被 L278-279 捕获成 `ApiError`——但正常路径在 `validateUpsertion()` 已先拒绝未知机制（L318-320）。
- L265-276：请求里带的是 `saltedPassword`（客户端/工具算好的派生值），控制器**不接收明文口令**，只把 `saltedPassword` 转成 `StoredKey = H(ClientKey)` 与 `ServerKey = HMAC(SaltedPassword, "Server Key")`，连同 `salt`、`iterations` 存入 `UserScramCredentialRecord`，版本 0。因此元数据记录里没有明文口令，但有 `salt`、`StoredKey`、`ServerKey` 与迭代次数；掌握元数据日志读取权限的一方可以离线对猜测口令做 SCRAM 验证（这是 SCRAM 凭据存储的固有性质，是否需要重点保护元数据日志见主文与检测映射）。
- L284-296：`validateUpsertion()` 先校验用户名与机制（L311-322：空用户名报 `UNACCEPTABLE_CREDENTIAL("Username must not be empty")`，未知机制报 `UNSUPPORTED_SASL_MECHANISM("Unknown SCRAM mechanism")`）；迭代次数小于内部机制最小值 4096 报 `UNACCEPTABLE_CREDENTIAL("Too few iterations")`，大于 `MAX_ITERATIONS = 16384`（L58）报 `UNACCEPTABLE_CREDENTIAL("Too many iterations")`。边界值是闭区间 `[4096, 16384]`。
- L298-309：`validateDeletion()` 校验用户名/机制后按 `(username, mechanism)` 查内存 `credentials` 时间线映射，不存在报 `RESOURCE_NOT_FOUND("Attempt to delete a user credential that does not exist")`。
- L324-348：`replay()` 两个重载分别把删除与新增/修改落到 `TimelineHashMap`，并记 INFO 日志（“Replayed RemoveUserScramCredentialRecord for {} with mechanism {}.”、“Replayed UserScramCredentialRecord creating new entry for {}…/modifying existing entry for {}…”）。日志只含用户名与机制，不含凭据材料；**此处没有操作者身份、请求来源或时间戳字段**。`replay(Remove)` 找不到键时抛 `RuntimeException`（L327-329），属于不一致状态。
- 缺口说明：`ScramCredentialValue.toString()`（L153-161）同样把四项写成 `[hidden]`。`UserScramCredentialRecord` 的 schema 定义与 `AlterUserScramCredentials` 请求的鉴权路径未归档，本注释不推断；官方文档说明动态更新通过 `kafka-configs.sh --alter --add-config 'SCRAM-SHA-256=[password=...]'` 完成（`authentication-using-sasl.md` L288-304）。

## 7. 静态阅读得到的校验顺序汇总（SCRAM）

把 `ScramSaslServer.evaluateResponse()` 与 `ScramControlManager` 的检查按发生顺序并列：

1. 客户端首条消息格式（正则，L100）→ 失败：`SaslException("Invalid SCRAM client first message format")`。
2. 用户名反转义（L109，`ScramFormatter.username()`）→ 失败：`IllegalArgumentException`，被包装成通用 `SaslException`。
3. 扩展是否含 `tokenauth`（L112）→ 令牌路径取 `tokenCache` 的凭据/所有者/到期；所有者为空即“Invalid tokenId”。
4. 凭据是否存在（L127-128）→ 失败：通用“Invalid user credentials”。
5. 客户端 `authzid` 与用户名是否一致（L130-131）→ 失败：`SaslAuthenticationException`（消息会透传给客户端，属于源码注释 L87-93 提醒需谨慎的“自定义错误消息”）。
6. 已保存迭代次数是否 `>= 4096`（L133-134）→ 失败：`SaslException`（含迭代次数与机制名）。
7. 最终消息格式（L149）→ 失败：`SaslException`。
8. 最终 nonce 是否等于 `客户端 nonce + 服务端 nonce`（L150-151）→ 失败：“Invalid client nonce in the final client message.”
9. proof 校验（L153 → L227-237）→ 失败：“Invalid client credentials”。
10. 全部通过后生成 `v=` 服务器签名并清空凭据引用（L154-159）。

写入侧（`ScramControlManager`）的顺序：元数据版本支持 SCRAM（L183/L215）→ 同请求重复（L190-192/L210-213）→ 用户名/机制合法性（L311-322）→ 迭代次数范围 `[4096, 16384]`（L290-294）或删除目标存在性（L304-307）→ 派生并追加记录（L260-282）。两侧的迭代次数下界都是 4096，但写入侧额外拒绝超过 16384 的值，登录侧没有对超大值的检查（因为写入侧已经拦住）。

## 8. `PlainSaslServer`：SASL/PLAIN 对照（L50-58、L71-134、L160-199）

### 8.1 报文解析与校验（L71-114）

```java
        String response = new String(responseBytes, StandardCharsets.UTF_8);
        List<String> tokens = extractTokens(response);
        String authorizationIdFromClient = tokens.get(0);
        String username = tokens.get(1);
        String password = tokens.get(2);

        if (username.isEmpty()) {
            throw new SaslAuthenticationException("Authentication failed: username not specified");
        }
        if (password.isEmpty()) {
            throw new SaslAuthenticationException("Authentication failed: password not specified");
        }
```

- L60-68：方法与 SCRAM 相同的提醒：抛 `SaslAuthenticationException` 可自定义错误文本，但必须避免泄露未认证客户端不该知道的信息，否则更安全的是抛通用 `SaslException`。
- L72-83：引用 RFC 4616 报文格式 `[authzid] NUL authcid NUL passwd`。
- L116-134：`extractTokens()` 最多按 NUL 切四段；切片结束时若找不到 NUL 就把剩余部分整段加入；**切完后必须恰好 3 段**，否则抛 `SaslAuthenticationException("Invalid SASL/PLAIN response: expected 3 tokens, got ...")`。这意味着多一个 NUL 或缺少段都会在进入认证前被拒。
- L91-96：用户名为空或密码为空分别抛带具体原因的 `SaslAuthenticationException`（“username not specified”“password not specified”）。
- L98-104：构造 `NameCallback` 与 `PlainAuthenticateCallback(password.toCharArray())`，交给回调处理器；回调处理器抛出的任何 `Throwable` 都被包装成 `SaslAuthenticationException("Authentication failed: credentials for user could not be verified", e)`。
- L105-106：回调未判定通过时抛 `SaslAuthenticationException("Authentication failed: Invalid username or password")`，不区分用户名和密码哪个错。
- L107-108：客户端 `authzid` 非空且不等于用户名时拒绝，与 SCRAM 的检查一致；L110 把授权标识设为用户名；L112-113 置 `complete` 并返回空数组。
- 对比 SCRAM：PLAIN 一步完成、无挑战响应、口令以明文形式出现在 SASL 报文中（由上层通道决定是否受 TLS 保护）。官方文档明确 PLAIN 只应在 TLS 之上使用（`authentication-using-sasl.md` L279），默认 broker 回调处理器读取 `user_<username>` 形式的配置或外部认证服务器（同文档 L220-281）；本专题未归档 PLAIN 的 broker 回调处理器实现，此处只描述 `PlainSaslServer` 自身。

### 8.2 完成态与工厂过滤（L136-199）

- L136-141：未完成时取授权标识抛 `IllegalStateException`。
- L148-153：协商属性永远为空（未完成抛异常，完成返回 `null`），PLAIN 没有令牌到期时间之类的寿命通告。
- L160-172：`unwrap()`/`wrap()` 均抛 `IllegalStateException`（未完成时提示交换未完成，完成后提示“PLAIN supports neither integrity nor privacy”）。
- L178-188：`PlainSaslServerFactory.createSaslServer()` 只接受机制名 `PLAIN`，否则抛 `SaslException("Mechanism '...' is not supported. Only PLAIN is supported.")`。
- L190-199：`getMechanismNames()` 在 `props` 为空时返回 `{PLAIN}`；若 `Sasl.POLICY_NOPLAINTEXT` 等于 `"true"`，返回空数组（不公布 PLAIN 机制），否则返回 `{PLAIN}`。这是 JDK SASL 策略属性在工厂层的过滤，源码未在此处检查 TLS 是否启用；是否允许 `SASL_PLAINTEXT` 下使用 PLAIN 取决于配置与部署策略，本专题不作推断。

## 9. 官方文档与源码的对应及未覆盖范围

- 官方文档 `authentication-using-sasl.md` L282-380 说明 SCRAM 凭据存储在元数据日志中：`kafka-storage.sh` 在启动前写入需跨 broker 一致，`kafka-configs.sh` 可动态更新，已有连接继续用旧凭据、新连接用新凭据，默认迭代次数 4096、随机盐，存储 `salt`、`iterations`、`StoredKey`、`ServerKey`（L288-306）；删除用户凭据的命令在 L315-321。这与第 6.2、6.3 节源码一致：记录只含四字段，写入只接受 `saltedPassword`，`StoredKey`/`ServerKey` 由它派生。
- 官方文档 L373-379 的安全注意事项（强口令、限制管理员对 `SCRAM` 配置的写权限、元数据日志保护）与本注释第 6.3 节对元数据记录的静态观察互相印证；文档未展开的细节（如盐的生成方式、未调用 SASLprep、异常消息拼接原文）以本注释引用的源码行为为准。
- 未归档、因此未逐行注释的相关代码：客户端侧 `ScramSaslClient`、`ScramLoginModule`、`PlainLoginModule`、broker 侧默认回调处理器（读取 JAAS 配置与凭据缓存的更新逻辑）、`DelegationTokenCache` 的维护逻辑、`AlterUserScramCredentials` 请求的鉴权与路由。本注释只在已归档类与官方文档明确描述处提及它们。
- 未执行：未运行 `kafka-configs.sh` 增删 SCRAM 凭据，未构造 SCRAM 报文验证 mock 交互，未测量迭代 4096/16384 的实际耗时，未在集群中验证“新连接用新凭据、旧连接保留旧凭据”的时序。以上均为静态阅读结论。
