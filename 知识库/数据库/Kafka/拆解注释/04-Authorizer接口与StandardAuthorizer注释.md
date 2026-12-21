# 注释 04：Authorizer 接口与 StandardAuthorizer

本注释静态阅读 Apache Kafka 4.4.0 的授权插件接口契约与 KRaft 内置的 `StandardAuthorizer`：启动与就绪顺序、线程模型、ACL 增删查与 `authorizeByResourceType` 默认实现、`StandardAuthorizer` 的配置解析与指标、ACL 记录 `StandardAcl` 的字段与排序、不可变 `AclCache` 的双索引结构，以及资源、模式、操作、权限四组枚举的取值编码与按资源类型的操作集合。

固定上游：

- `apache/kafka`，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，许可 Apache-2.0。

原文件（路径相对仓库根，原文在 [`../上游原文/kafka-4.4.0/`](../上游原文/kafka-4.4.0/LICENSE) 下同名位置）：

- `clients/src/main/java/org/apache/kafka/server/authorizer/Authorizer.java`
- `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizer.java`
- `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAcl.java`
- `metadata/src/main/java/org/apache/kafka/metadata/authorizer/AclCache.java`
- `server/src/main/java/org/apache/kafka/security/authorizer/AclEntry.java`
- `clients/src/main/java/org/apache/kafka/common/acl/AclBinding.java`
- `clients/src/main/java/org/apache/kafka/common/resource/ResourcePattern.java`
- `clients/src/main/java/org/apache/kafka/common/resource/ResourceType.java`
- `clients/src/main/java/org/apache/kafka/common/resource/PatternType.java`
- `clients/src/main/java/org/apache/kafka/common/acl/AclOperation.java`
- `clients/src/main/java/org/apache/kafka/common/acl/AclPermissionType.java`

说明：代码块为上游原文节选，除省略号外未改动代码；以 `//` 或正文形式出现的中文为本库补写注释。行号均指固定提交中的原文件行号，不是本文件的页内行号。下文涉及的运行时行为全部来自静态阅读，未编译、未启动 broker/controller，未执行 `kafka-acls.sh` 或任何 AdminClient 调用。判定算法与审计日志的逐段注释在注释 05。

---

## 1. `Authorizer` 接口：生命周期、线程模型与契约

### 1.1 启动顺序与扩展点（L45-84）

```java
 * Startup sequence in brokers:
 * <ol>
 *   <li>Broker creates authorizer instance if configured in `authorizer.class.name`.</li>
 *   <li>Broker configures and starts authorizer instance. Authorizer implementation starts loading its metadata.</li>
 *   <li>Broker starts SocketServer to accept connections and process requests.</li>
 *   <li>For each listener, SocketServer waits for authorization metadata to be available in the
 *       authorizer before accepting connections. The future returned by {@link #start(AuthorizerServerInfo)}
 *       for each listener must return only when authorizer is ready to authorize requests on the listener.</li>
 *   <li>Broker accepts connections. For each connection, broker performs authentication and then accepts Kafka requests.
 *       For each request, broker invokes {@link #authorize(AuthorizableRequestContext, List)} to authorize
 *       actions performed by the request.</li>
 * </ol>
```

- L51-58：接口注释把 broker 的启动顺序写成五步：按 `authorizer.class.name` 创建实例 → 配置并启动（开始加载授权元数据）→ 启动 SocketServer → **每个监听器在接受连接前等待该监听器的授权元数据就绪 Future** → 接受连接，逐请求认证后调用 `authorize()`。联系 `ServerConfigs` L128-136 与 `StandardAuthorizer.start()`（第 2.3 节）：默认 `authorizer.class.name` 为空；`early.start.listeners` 默认包含 controller 监听器且不应包含对外监听器，因此对外监听器通常要等初始 ACL 加载完成才放行连接，而内部监听器可以早启动。
- L62-67：实现类可选实现 `Reconfigurable`（动态重配置）与 `Monitorable`（注册指标）；所有通过 `Monitorable` 注册的指标会自动带上三个标签：`config`=`authorizer.class.name`、`class`=Authorizer 实现类名、`role`=`broker` 或 `controller`。这对按角色/类聚合计费或区分 broker 与 controller 的指标很有用。
- L69-80：线程模型三条：所有 authorizer 操作（授权和 ACL 更新）必须线程安全；ACL 更新方法是异步的，低延迟实现可以直接返回 `CompletableFuture.completedFuture(...)` 让调用方同步处理、避免进入 purgatory，需要远程通信时返回异步完成的 Future 以免阻塞请求线程；为异步远程操作创建的线程/线程池应在 `start()` 中启动、在 `close()` 中关闭。
- L83-84：接口继承 `Configurable`（`configure(Map)`）与 `Closeable`（`close()`）。`aclCount()` 与 `authorizeByResourceType()` 是带默认实现的方法（第 1.2 节）。

### 1.2 同步、异步方法与默认实现（L86-165）

- L86-96：`start(AuthorizerServerInfo)` 返回 `Map<Endpoint, ? extends CompletionStage<Void>>`，为每个端点给出“该监听器可以开始授权请求”的完成阶段；监听器只有在其对应阶段完成后才启动。
- L98-110：`authorize(requestContext, actions)` 是**同步 API**，设计用于本地缓存的 ACL；它在请求线程上逐请求调用，注释要求实现避免耗时的远程通信阻塞请求线程；返回的结果列表与传入 `actions` 顺序一一对应。
- L112-146：`createAcls()` 与 `deleteAcls()` 是**异步 API**：入参分别是 `List<AclBinding>` 与 `List<AclBindingFilter>`，返回与输入顺序对应的 `CompletionStage` 列表（`AclCreateResult`/`AclDeleteResult`）；注释说明返回已完成 Future 时由调用方在请求线程同步处理，否则由调用方在不阻塞请求线程的情况下等待。`deleteAcls()` 的结果包含“实际删除了哪些绑定”以及“匹配到但未能删除的绑定”。
- L148-157：`acls(filter)` 是**同步 API**，用于处理 `DescribeAcls` 请求；返回的 `Iterable` 允许懒加载。注释同样要求避免阻塞请求线程。
- L159-165：`aclCount()` 默认返回 `-1`，注释写明实现该方法的 authorizer 可用于指标，不实现则返回 -1；`StandardAuthorizer` 返回真实计数（第 2.2 节 L160-163），并用于 `acls-total-count` 指标（L242-244）。
- 接口中**没有**任何“审计回调”或“获取操作者”的方法签名：所有 `createAcls`/`deleteAcls` 的 `requestContext` 只在调用时传入，是否记录、记录哪些字段由实现决定；`StandardAuthorizer` 的 `aclMutator` 接口（`AclMutator`）不在本专题归档范围内。

### 1.3 `authorizeByResourceType()` 默认实现（L167-297）

```java
    default AuthorizationResult authorizeByResourceType(AuthorizableRequestContext requestContext, AclOperation op, ResourceType resourceType) {
        SecurityUtils.authorizeByResourceTypeCheckArgs(op, resourceType);

        // Check a hard-coded name to ensure that super users are granted
        // access regardless of DENY ACLs.
        if (authorize(requestContext, Collections.singletonList(new Action(
                op, new ResourcePattern(resourceType, "hardcode", PatternType.LITERAL),
                0, true, false)))
                .get(0) == AuthorizationResult.ALLOWED) {
            return AuthorizationResult.ALLOWED;
        }
```

- L167-186：Javadoc 说明该方法判断调用者是否被授权对给定类型的**至少一个资源**执行给定 ACL 操作；并给出三条不鼓励依赖默认实现的理由：① 默认实现多次遍历全部 `AclBinding`，没有按主体、主机、操作、权限类型、资源类型做缓存，自定义实现可直接访问缓存条目；② 默认实现**无法与 authorizer 自带的审计日志集成**；③ 默认实现不支持 ACL 之外的任何自定义配置或访问规则。
- L188：`SecurityUtils.authorizeByResourceTypeCheckArgs(op, resourceType)` 做参数合法性检查（该方法未归档，具体允许的操作/类型组合以调用点为准）。
- L190-197：先用一个**字面名硬编码为 `"hardcode"`** 的资源做一次普通 `authorize()`，`new Action(op, new ResourcePattern(resourceType, "hardcode", PatternType.LITERAL), 0, true, false)` 的最后两个布尔实参按 `StandardAuthorizerData` 对 `logIfAllowed`/`logIfDenied` 的使用（注释 05 第 2.2 节）分别对应“允许时记录”“拒绝时不记录”。这次调用的作用是识别“对任意资源都放行”的情形——例如 super users 或 `allow.everyone.if.no.acl.found=true` 且无 ACL；若返回 `ALLOWED`，直接返回 `ALLOWED`。**注意：这一次调用会走普通 `authorize()` 路径，因此可能在该实现里触发审计记录（`StandardAuthorizerData` 的 `logIfAllowed=false` 时不把允许写入 `kafka.authorizer.logger`，但调试/跟踪日志仍可能落盘，见注释 05）。**
- L199-204：构造过滤条件：`ResourcePatternFilter(resourceType, null, PatternType.ANY)`（任意名称、任意模式类型）与 `AccessControlEntryFilter.ANY`（任意主体、主机、操作、权限），即取出该资源类型的全部 ACL 绑定。
- L206-231：准备 `denyPatterns`、`allowPatterns` 两个 `EnumMap`，各含 `LITERAL`、`PREFIXED` 两个 `HashSet<String>`；`hasWildCardAllow=false`；从请求上下文复制 `KafkaPrincipal`（保留类型与名称）；取 `clientAddress().getHostAddress()` 作为主机串。
- L224-235：遍历 ACL 绑定时过滤：主机须等于请求主机、或为 `*`、或 `CidrUtils.isInRange(hostAddr, aclHost)`（CIDR 匹配，方法未归档）；主体解析后须等于请求主体，或主体字面为 `"User:*"`（**只有 `User:*` 通配主体，不认其它类型通配**）；操作须等于请求操作或为 `ALL`。不满足即跳过。
- L237-251：`DENY` 条目：若模式类型为 `LITERAL` 且名称等于 `*`（`ResourcePattern.WILDCARD_RESOURCE`），**立刻返回 `DENIED`**；否则把名称分别放进字面/前缀拒绝集合；`PREFIXED` 放进前缀集合；其它模式类型忽略。`continue` 后不再当作允许处理。
- L253-269：非 `ALLOW` 的权限类型跳过；`ALLOW` 条目：字面 `*` 置 `hasWildCardAllow=true`；字面其它名称与前缀名称分别收集。
- L271-273：循环结束后若有通配允许（字面 `*` 的 `ALLOW`）则返回 `ALLOWED`。由于字面 `*` 的 `DENY` 在循环内已经提前返回 `DENIED`，**DENY 优先于通配 ALLOW**。
- L275-294：随后对每个允许条目判断是否存在“支配性拒绝”：
  - 对 `LITERAL` 允许：若同名 `LITERAL` 在拒绝集合中，跳过该允许。
  - 对任意允许名称（字面或前缀）：逐字符累积前缀 `sb`，若某个前缀出现在 `PREFIXED` 拒绝集合中，则标记被支配并停止；未被支配则**返回 `ALLOWED`**。
  - 遍历完仍无可用允许则 `DENIED`（L296）。
- 语义要点（静态阅读）：① 只要存在一个 `ALLOW`（或被 `"hardcode"` 检查捕获的放行情形），且没有字面同名 `DENY` 或前缀 `DENY` 支配它，就返回 `ALLOWED`，不要求真的存在对应资源；② 这里的操作匹配只做“等于 `op` 或 `ALL`”，**不展开 `AclOperation` 的隐含关系**（例如请求 `DESCRIBE` 时，一条 `ALLOW READ` 不会在此默认实现里被当作 `DESCRIBE` 的允许；而 `AclOperation` javadoc L33-39 写明 `ALLOW READ` 隐含 `ALLOW DESCRIBE`。实际判定中的隐含展开在 `StandardAuthorizerData` 里，见注释 05）；③ 第 2 条 javadoc 的警告意味着默认实现下 `authorizeByResourceType()` 的结果不会出现在 authorizer 自己的审计日志中（`StandardAuthorizer` 是否覆盖该默认实现不在本注释归档文件内；`StandardAuthorizer.java` 中未见该方法，按静态可见代码它继承此默认实现，并会在 L192-195 调一次普通 `authorize()`）。

## 2. `StandardAuthorizer`：KRaft 内置授权器（L54-184、L195-255）

### 2.1 类职责、初始加载与 ACL 变更入口（L54-122）

```java
public class StandardAuthorizer implements ClusterMetadataAuthorizer, Monitorable {
    public static final String SUPER_USERS_CONFIG = "super.users";

    public static final String ALLOW_EVERYONE_IF_NO_ACL_IS_FOUND_CONFIG = "allow.everyone.if.no.acl.found";

    /**
     * A future which is completed once we have loaded up to the initial high watermark.
     */
    private final CompletableFuture<Void> initialLoadFuture = new CompletableFuture<>();
```

- L54-57：类注释“Built-in authorizer implementation that stores ACLs in the metadata log”，实现 `ClusterMetadataAuthorizer` 与 `Monitorable`。官方文档 `authorization-and-acls.md` L29-33 说明 KRaft 模式下所有节点（broker 与 controller）都使用 `StandardAuthorizer`。
- L58-60：两个配置常量：`super.users` 与 `allow.everyone.if.no.acl.found`。两者从 `configs` 映射按字面读取，不经 `ConfigDef` 默认值（因此缺省即空集合/`DENIED`，见 L195-214）。
- L62-65：`initialLoadFuture` 在加载到初始高水位后完成。
- L67-72：`data` 字段是 `volatile StandardAuthorizerData`，初值 `StandardAuthorizerData.createEmpty()`（默认结果 `DENIED`，无 ACL）。注释说明预期一个写者、多个读者，用读写锁保证写者变更数据时读者看到一致快照；实际可见实现是“写时复制换引用 + 不可变数据对象”（第 3 节与注释 05）。
- L76-88：`setAclMutator()` 通过 `copyWithNewAclMutator` 生成新数据对象；`aclMutatorOrException()` 取数据对象里的 `aclMutator`，为空时抛 `NotControllerException("The current node is not the active controller.")`——即只有活动 controller 才允许变更 ACL。
- L90-95：`completeInitialLoad()` 把数据复制为“加载完成”并把日志级别对象记录 INFO “Completed initial ACL load process.”，随后完成 `initialLoadFuture`。
- L97-103：带异常的 `completeInitialLoad(Exception e)` 若 Future 尚未完成，记 error 日志“Failed to complete initial ACL load process.”并以异常完成 Future；若已完成则忽略。
- L105-113：`addAcl(Uuid id, StandardAcl acl)`、`removeAcl(Uuid id)` 直接委托给当前 `data`，由 `StandardAuthorizerData` 做写时复制（注释 05）。
- L115-122：`loadSnapshot(Map<Uuid, StandardAcl>)` 先建新的空数据对象并逐个 `addAcl`，再复制到当前数据对象的 ACL 缓存上（`data.copyWithNewAcls(newData.getAclCache())`）。这用于从元数据镜像构建初始 ACL 集合。

### 2.2 开始监听、授权、查询与关闭（L124-170）

```java
    @Override
    public Map<Endpoint, ? extends CompletionStage<Void>> start(
            AuthorizerServerInfo serverInfo) {
        Map<Endpoint, CompletableFuture<Void>> result = new HashMap<>();
        for (Endpoint endpoint : serverInfo.endpoints()) {
            if (serverInfo.earlyStartListeners().contains(
                    endpoint.listener())) {
                result.put(endpoint, CompletableFuture.completedFuture(null));
            } else {
                result.put(endpoint, initialLoadFuture);
            }
        }
        return result;
    }
```

- L124-137：对每个端点：若端点监听器名在 `serverInfo.earlyStartListeners()` 中，返回已完成的 Future（监听器可立即开始接受连接）；否则返回 `initialLoadFuture`（必须等初始 ACL 加载完成）。`early.start.listeners` 的默认值与说明见 `ServerConfigs` L132-136（默认包含 `controller.listeners`，**不应包含对外监听器**）。
- L139-151：`authorize()` 先取一次 `volatile data` 快照 `curData`（一次调用内的所有 Action 都在同一快照上判定），逐个 action 调用 `curData.authorize(...)`，把结果加入列表并调用 `authorizerMetrics.recordAuthorizerMetrics(result)`。注意：**指标按 Action 计数，不是按请求计数**；若 `authorizerMetrics` 未被注入（未调用 `withPluginMetrics()`），这里会空指针——是否总会注入取决于 broker/controller 的装配代码（未归档）。
- L153-158：`acls(filter)` 返回 `data.acls(filter)`，注释说明返回值建立在只读 ACL 数据副本上，因此迭代期间是一致的。
- L160-163：`aclCount()` 返回当前数据对象的 ACL 总数。
- L165-170：`close()` 若初始加载尚未完成，以 `TimeoutException("The authorizer was closed before the initial load could complete.")` 异常完成 `initialLoadFuture`，让等待该 Future 的监听器不会永久挂起。

### 2.3 配置解析与启动日志（L172-214）

```java
    static Set<String> getConfiguredSuperUsers(Map<String, ?> configs) {
        Object configValue = configs.get(SUPER_USERS_CONFIG);
        if (configValue == null) return Set.of();
        String[] values = configValue.toString().split(";");
        Set<String> result = new HashSet<>();
        for (String value : values) {
            String v = value.trim();
            if (!v.isEmpty()) {
                SecurityUtils.parseKafkaPrincipal(v);
                result.add(v);
            }
        }
        return result;
    }
```

- L172-184：`configure()` 解析三个输入：`super.users` 集合；`allow.everyone.if.no.acl.found` 对应的默认结果；`node.id`（取 `configs.get("node.id").toString().trim()` 转整数，任何异常都将 `nodeId` 置 `-1`）。随后 `data = data.copyWithNewConfig(nodeId, superUsers, defaultResult)`，并记 INFO 日志“`set super.users={}, default result={}`”，第一个占位符是把集合用逗号连接后的字符串，第二个是 `ALLOWED`/`DENIED`。
- L195-208：`getConfiguredSuperUsers()`：`super.users` 为空返回空集合；否则按 **分号 `;`** 分隔（不是逗号），逐项 `trim()`，跳过空项；对每个非空项调用 `SecurityUtils.parseKafkaPrincipal(v)`（格式不合法会抛异常，从而在启动配置期失败），最后把**去掉首尾空白后的字符串**加入集合。注意集合保存的是原始条目字符串，大小写敏感；与主体比较时如何解析/匹配见注释 05（`StandardAuthorizerData` 的 `matchingPrincipals` 与 super user 规则）。
- L210-214：`getDefaultResult()`：配置缺失返回 `DENIED`；否则 `Boolean.parseBoolean(trimmed)` 为真返回 `ALLOWED`，否则 `DENIED`。**即只有缺失或解析为 `true` 才有意义，任何非 `"true"` 字符串都视为拒绝**（`Boolean.parseBoolean` 对大小写不敏感地接受 `"true"`）。
- L183 的 INFO 日志在每次 `configure()` 调用时出现，包含全部 super users 列表；这为审计/基线提供了一条“super users 实际生效值”的日志观察点（检测映射第 2 节）。

### 2.4 指标（L216-255）

```java
            authorizationAllowedSensor = metrics.addSensor("authorizer-authorization-allowed");
            authorizationAllowedSensor.add(
                    metrics.metricName("authorization-allowed-rate-per-minute", "The number of authorization allowed per minute", new LinkedHashMap<>()),
                    new Rate(TimeUnit.MINUTES, new WindowedCount()));
```

- L216-219：`withPluginMetrics()` 创建 `AuthorizerMetrics`。指标名均无显式分组名（`metrics.metricName(name, description, tags)` 形式），描述文本分别为“每分钟授权通过数”“每分钟授权拒绝数”“每分钟授权请求数”。
- L227-240：三个传感器分别为 `authorizer-authorization-allowed`、`authorizer-authorization-denied`、`authorizer-authorization-request`，各自注册一个 `Rate(TimeUnit.MINUTES, new WindowedCount())` 的速率指标。
- L242-244：注册 `Gauge<Integer>` 指标 `acls-total-count`（描述“The number of acls defined”），读取时调用 `aclCount()`。
- L247-254：`recordAuthorizerMetrics(result)`：结果等于 `ALLOWED` 记允许传感器，否则（包括 `DENIED`）记拒绝传感器；无论结果都记请求传感器。注意：`authorize()` 对每个 Action 调用一次，因此 `authorization-request-rate-per-minute` 实际是“每分钟判定次数（Action 数）”，不是每分钟的 Kafka 请求数。
- 指标由 `Monitorable` 机制自动附加 `config`/`class`/`role` 标签（接口注释 L64-67）；`StandardAuthorizer` 出现在 broker 与 controller 两种角色上时可用 `role` 区分（controller 是否也做客户端请求授权取决于部署，见主文）。

## 3. `StandardAcl` 与 `AclCache`：元数据记录与不可变索引

### 3.1 `StandardAcl`：七字段与逆序排序（L31-99）

```java
public record StandardAcl(ResourceType resourceType, String resourceName, PatternType patternType, String principal,
                          String host, AclOperation operation,
                          AclPermissionType permissionType) implements Comparable<StandardAcl> {
```

- L31-36：record 七个字段即一条 ACL 的全部内容；注释“A Kafka ACLs which is identified by a UUID and stored in the metadata log”——UUID 不在 record 内，而由 `AclCache` 的 `aclsById` 映射保存（`addAcl(Uuid, StandardAcl)`）。**记录中没有创建者、创建时间、修改时间、来源请求等审计字段**；这一点决定了授权审计无法从 ACL 记录本身还原“谁在何时改了哪条 ACL”（检测映射第 5 节）。
- L37-46：`fromRecord()` 从 `AccessControlEntryRecord` 按编码还原七个字段（`fromCode` 遇到未知编码返回 UNKNOWN）；L48-57：`fromAclBinding()` 从公共 API 的 `AclBinding` 拆出 `pattern` 与 `entry` 字段。
- L59-68：`kafkaPrincipal()` 按第一个冒号切分主体字符串为类型与名称（名称部分可包含后续冒号）；若整个字符串没有冒号抛 `IllegalStateException("Could not parse principal from `...` (no colon is present separating the principal type from the principal name)")`。因此 ACL 记录里的 `principal` 字段必须是 `类型:名称` 形式，否则在判定或打印时出错。
- L70-76：`toBinding()` 重建 `ResourcePattern` 与 `AccessControlEntry`，再组成 `AclBinding`。L78-81 注释指向 `StandardAuthorizerData.authorize` 解释排序原因。
- L82-99：`compareTo()` 的字段顺序：`resourceType` 升序 → `resourceName` **逆序**（L87 注释“REVERSE sort by resource name.”）→ `patternType` 升序 → `operation` 升序 → `principal` 升序 → `host` 升序 → `permissionType` 升序。资源名逆序是判定时用有界前缀扫描的关键（注释 05 第 3 节：对请求资源名 `foo`，集合中排在 `foo` 之前/之后的前缀条目被按“`foo` 的逐字符缩短前缀”扫描）。枚举按 Java 枚举声明顺序比较：`ResourceType`（UNKNOWN, ANY, TOPIC, GROUP, CLUSTER, TRANSACTIONAL_ID, DELEGATION_TOKEN, USER）、`PatternType`（UNKNOWN, ANY, MATCH, LITERAL, PREFIXED）、`AclOperation`（UNKNOWN, ANY, ALL, READ, WRITE, CREATE, DELETE, ALTER, DESCRIBE, CLUSTER_ACTION, DESCRIBE_CONFIGS, ALTER_CONFIGS, IDEMPOTENT_WRITE, CREATE_TOKENS, DESCRIBE_TOKENS, TWO_PHASE_COMMIT）、`AclPermissionType`（UNKNOWN, ANY, DENY, ALLOW）。

### 3.2 `AclCache`：两个不可变索引（L29-106）

```java
    /**
     * Contains all of the current ACLs sorted by (resource type, resource name).
     */
    private final ImmutableNavigableSet<StandardAcl> aclsByResource;

    /**
     * Contains all of the current ACLs indexed by UUID.
     */
    private final ImmutableMap<Uuid, StandardAcl> aclsById;
```

- L29-45：不可变类；默认构造空集合；两个索引：按 `StandardAcl` 自然顺序（`compareTo`，即资源类型升序、资源名逆序）的 `ImmutableNavigableSet`，以及按 UUID 的 `ImmutableMap`。
- L52-54：`aclsByResource()` 暴露有序集合，供判定器做 `tailSet` 等范围查询（注释 05）。
- L56-65：`acls(filter)` 遍历有序集合，对每条 `toBinding()` 后用 `filter.matches(aclBinding)` 过滤并收集为列表。**这是 O(ACL 总数) 的线性扫描**，与判定路径的范围扫描不同；`DescribeAcls` 类请求的成本随 ACL 总数增长。
- L67-73：`count()` 返回按 ID 映射大小；`getAcl(Uuid)` 按 ID 取。
- L75-90：`addAcl(id, acl)`：同一 ID 已存在抛 `RuntimeException("An ACL with ID ... already exists.")`；如果有序集中已包含“完全相同字段”的 ACL（`contains` 依据 `compareTo`）抛 `RuntimeException("Unable to add the ACL with ID ... to aclsByResource")`。**也就是说相同七元组只允许保存一条，即使 UUID 不同。** 返回新的 `AclCache` 对象。
- L92-106：`removeAcl(id)`：ID 不存在抛 `RuntimeException("ID ... not found in aclsById.")`；有序集中不含该 ACL 抛 `RuntimeException("Unable to remove the ACL with ID ... from aclsByResource")`；返回新的 `AclCache`。
- 不可变性的含义：每次增删都产生新的有序集与映射对象（持久化数据结构共享未变部分），旧快照仍可被并发读者安全使用。`AclCache` 自身的去重与查找完全依赖 `StandardAcl` 的七字段 `compareTo` 与 `equals`，不涉及 UUID 以外的可变状态。

## 4. ACL 模型枚举：资源、模式、操作、权限

### 4.1 `AclBinding` 与 `ResourcePattern`（L29-116；L29-117）

- `AclBinding.java` L29-42：公共类持有非空 `ResourcePattern` 与 `AccessControlEntry`；L47-49 `isUnknown()` 只要任一部分含 UNKNOWN 即为真；L68-70 `toFilter()` 生成只匹配自身的过滤器；L77-89 以 `pattern` 与 `entry` 的相等定义 `equals`/`hashCode`，L72-75 `toString` 形如 `(pattern=..., entry=...)`。
- `ResourcePattern.java` L29-33：`WILDCARD_RESOURCE = "*"`，注释“A special literal resource name that corresponds to 'all resources of a certain type'”，即通配是通过 **`PatternType.LITERAL` + 名称 `*`** 表达的。
- L46-58：构造时三个字段都非空；`resourceType` 不得为 `ANY`（抛 `IllegalArgumentException("resourceType must not be ANY")`）；`patternType` 不得为 `MATCH` 或 `ANY`（抛 `IllegalArgumentException("patternType must not be ...")`）。因此具体模式只能是 `LITERAL`、`PREFIXED`（或 `UNKNOWN`，虽然理论上允许但不合法用途）。
- L84-86：`toFilter()` 返回同字段的 `ResourcePatternFilter`；L93-98 `isUnknown()` 仅检查资源类型与模式类型是否为 UNKNOWN，**不检查名称**；L100-116 相等性由三元组决定。

### 4.2 `ResourceType`（L29-123）与 `PatternType`（L32-124）

- `ResourceType` 编码（L34-69）：`UNKNOWN(0)`、`ANY(1)`、`TOPIC(2)`、`GROUP(3)`、`CLUSTER(4)`、`TRANSACTIONAL_ID(5)`、`DELEGATION_TOKEN(6)`、`USER(7)`。L86-92 `fromString()` 大写后 `valueOf`，失败返回 `UNKNOWN`（不抛异常）；L97-103 `fromCode()` 查表，找不到返回 `UNKNOWN`；L121-123 `isUnknown()`。`USER` 是 4.4.0 中新增的资源类型（与 `AclEntry.supportedOperations()` 的 `USER -> CREATE_TOKENS, DESCRIBE_TOKENS` 对应，L60）。
- `PatternType` 编码（L36-70）：`UNKNOWN(0)`、`ANY(1)`、`MATCH(2)`、`LITERAL(3)`、`PREFIXED(4)`。
- `PatternType` L43-54 的 `MATCH` 注释给出过滤器语义示例：`ResourcePatternFilter(TOPIC, "payments.received", MATCH)` 会匹配同类型同名的 `LITERAL`、同类型的通配 `LITERAL("*")`，以及名称是该主题匹配前缀的 `PREFIXED` 模式（示例中为 `PREFIXED("payments.")`）。
- L56-63：`LITERAL` 注释说明完整名称，且特殊字符 `*` 可表示任意名称；L65-70：`PREFIXED` 表示名称前缀。
- L104-109：`isSpecific()` 当且仅当既不是 UNKNOWN、ANY、MATCH 时为真（即 LITERAL 与 PREFIXED）；L114-123 `fromCode`/`fromString` 找不到都返回 UNKNOWN。

### 4.3 `AclOperation`（L25-40、L43-126）与 `AclPermissionType`（L29-49）

```java
 * Some operations imply other operations:
 * <ul>
 * <li><code>ALLOW ALL</code> implies <code>ALLOW</code> everything
 * <li><code>DENY ALL</code> implies <code>DENY</code> everything
 *
 * <li><code>ALLOW READ</code> implies <code>ALLOW DESCRIBE</code>
 * <li><code>ALLOW WRITE</code> implies <code>ALLOW DESCRIBE</code>
 * <li><code>ALLOW DELETE</code> implies <code>ALLOW DESCRIBE</code>
 *
 * <li><code>ALLOW ALTER</code> implies <code>ALLOW DESCRIBE</code>
 *
 * <li><code>ALLOW ALTER_CONFIGS</code> implies <code>ALLOW DESCRIBE_CONFIGS</code>
 * </ul>
```

- L25-40：类注释列出隐含关系的全部文字表述（ALL、READ/WRITE/DELETE/ALTER 隐含 `DESCRIBE`、`ALTER_CONFIGS` 隐含 `DESCRIBE_CONFIGS`）。注意这里写的是 `ALLOW`；判定实现中 `DENY` 侧是否按同类隐含处理见注释 05 第 4 节（`StandardAuthorizerData.IMPLIES_DESCRIBE`/`IMPLIES_DESCRIBE_CONFIGS` 的用法）。
- L43-123：枚举与编码：`UNKNOWN(0)`、`ANY(1)`、`ALL(2)`、`READ(3)`、`WRITE(4)`、`CREATE(5)`、`DELETE(6)`、`ALTER(7)`、`DESCRIBE(8)`、`CLUSTER_ACTION(9)`、`DESCRIBE_CONFIGS(10)`、`ALTER_CONFIGS(11)`、`IDEMPOTENT_WRITE(12)`、`CREATE_TOKENS(13)`、`DESCRIBE_TOKENS(14)`、`TWO_PHASE_COMMIT(15)`。
- L125-126：注释“最多只能有 30 个 ACL 操作，否则需要修改 `MetadataResponse` 中描述 ACL 操作的格式”。目前 16 个取值（含 UNKNOWN/ANY），距上限有余量。
- L143-160：`fromString()` 大写后 `valueOf`，失败返回 `UNKNOWN`；`fromCode()` 查表，找不到返回 `UNKNOWN`。
- `AclPermissionType.java` L29-49：`UNKNOWN(0)`、`ANY(1)`、`DENY(2)`、`ALLOW(3)`；L66-83 `fromString`/`fromCode` 找不到返回 `UNKNOWN`。判定器只把 `DENY`/`ALLOW` 当作有效权限类型（`StandardAuthorizerData` 中非 DENY 非 ALLOW 的条目会被跳过或按代码分支处理，见注释 05）。

### 4.4 `AclEntry`：通配常量与按资源类型的合法操作（L43-74）

```java
    public static final KafkaPrincipal WILDCARD_PRINCIPAL = new KafkaPrincipal(KafkaPrincipal.USER_TYPE, "*");
    ...
    public static Set<AclOperation> supportedOperations(ResourceType resourceType) {
        return switch (resourceType) {
            case TOPIC -> Set.of(READ, WRITE, CREATE, DESCRIBE, DELETE, ALTER, DESCRIBE_CONFIGS, ALTER_CONFIGS);
            case GROUP -> Set.of(READ, DESCRIBE, DELETE, DESCRIBE_CONFIGS, ALTER_CONFIGS);
            case CLUSTER -> Set.of(CREATE, CLUSTER_ACTION, DESCRIBE_CONFIGS, ALTER_CONFIGS, IDEMPOTENT_WRITE, ALTER, DESCRIBE);
            case TRANSACTIONAL_ID -> Set.of(DESCRIBE, WRITE, TWO_PHASE_COMMIT);
            case DELEGATION_TOKEN -> Set.of(DESCRIBE);
            case USER -> Set.of(CREATE_TOKENS, DESCRIBE_TOKENS);
            default -> throw new IllegalArgumentException("Not a concrete resource type");
        };
    }
```

- L45-48：通配常量：主体 `User:*`（`WILDCARD_PRINCIPAL` 与字符串形式）、主机 `*`、资源名 `*`（引用 `ResourcePattern.WILDCARD_RESOURCE`）。
- L49-51：`ACL_OPERATIONS` 是去掉 `UNKNOWN` 与 `ANY` 后的全部操作集合。
- L53-63：按资源类型列出允许配置的操作（校验 ACL 创建请求时使用，调用方未归档）：TOPIC 8 个（READ/WRITE/CREATE/DESCRIBE/DELETE/ALTER/DESCRIBE_CONFIGS/ALTER_CONFIGS）；GROUP 5 个（READ/DESCRIBE/DELETE/DESCRIBE_CONFIGS/ALTER_CONFIGS）；CLUSTER 7 个（CREATE/CLUSTER_ACTION/DESCRIBE_CONFIGS/ALTER_CONFIGS/IDEMPOTENT_WRITE/ALTER/DESCRIBE）；TRANSACTIONAL_ID 3 个（DESCRIBE/WRITE/TWO_PHASE_COMMIT）；DELEGATION_TOKEN 1 个（DESCRIBE）；USER 2 个（CREATE_TOKENS/DESCRIBE_TOKENS）；其它（UNKNOWN、ANY）抛 `IllegalArgumentException("Not a concrete resource type")`。
- L65-74：`authorizationError(resourceType)` 把资源类型映射为协议错误码：TOPIC→`TOPIC_AUTHORIZATION_FAILED`、GROUP→`GROUP_AUTHORIZATION_FAILED`、CLUSTER→`CLUSTER_AUTHORIZATION_FAILED`、TRANSACTIONAL_ID→`TRANSACTIONAL_ID_AUTHORIZATION_FAILED`、DELEGATION_TOKEN→`DELEGATION_TOKEN_AUTHORIZATION_FAILED`；**没有 `USER` 分支**，`USER` 会落入 `default` 抛 `IllegalArgumentException("Authorization error type not known")`。这是静态可见的不对称：`supportedOperations()` 接受 `USER`，但 `authorizationError()` 不接受；`USER` 资源相关请求失败时如何选择错误码取决于调用方（未归档），本注释不推断，仅记录此事实。
- 与文档的对照：归档的 `authorization-and-acls.md` L625-645 列出各资源的操作，其中**没有列出 `TWO_PHASE_COMMIT`**（该操作码 15 在 `AclOperation.java` L120-123 中已经存在，且 `AclEntry.supportedOperations(TRANSACTIONAL_ID)` 已包含它）。文档与源码在这一点上不一致，本专题以源码为准并保留差异（主文“版本差异与常见误解”有记录）。

## 5. 静态阅读的边界与缺口

- 未归档 `ClusterMetadataAuthorizer`、`AclMutator`、`AuthorizerServerInfo`、`Action`、`AuthorizableRequestContext`、`AuthorizationResult`、`AclCreateResult`、`AclDeleteResult`、`AccessControlEntry(Filter)`、`ResourcePatternFilter`、`AclBindingFilter`、`SecurityUtils`（含 `parseKafkaPrincipal` 与 `authorizeByResourceTypeCheckArgs`）、`CidrUtils`，以及 `CreateAcls`/`DeleteAcls`/`DescribeAcls` 请求处理器与 `StandardAuthorizer` 在 broker/controller 的装配代码。本注释只引用这些类型的调用点与已归档文档对其职责的说明，不推断内部实现。
- 未归档旧版 ZooKeeper 模式授权器（`AclAuthorizer`）及其存储；本专题只覆盖 KRaft 的 `StandardAuthorizer`。
- 未执行：未启动 KRaft 集群验证 `early.start.listeners` 下监听器的实际放行时序、未测量 `acls(filter)` 线性扫描与判定范围扫描的耗时、未验证 `authorizeByResourceType()` 默认实现在 `StandardAuthorizer` 上的行为（例如 `"hardcode"` 调用是否会在 `kafka-authorizer.log` 留下记录）、未验证 `USER` 资源相关请求的报错路径。以上均为静态阅读结论。
