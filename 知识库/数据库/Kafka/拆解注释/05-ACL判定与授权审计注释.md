# 注释 05：ACL 判定与授权审计

本注释静态阅读 Apache Kafka 4.4.0 的 ACL 判定与审计核心 `StandardAuthorizerData`：判定顺序（super users → 加载完成检查 → ACL 查找）、按资源类型与资源名逆序组织的有界扫描、`*` 通配条目、主体/主机/操作匹配与 `ALLOW` 隐含权限、结果合成规则，审计消息的字段顺序与 `logIfAllowed`/`logIfDenied` 对应的日志级别；同时覆盖委托令牌的配置、HMAC 派生、SCRAM 凭据准备与签发/续期/过期/清理的控制面路径、元数据记录，以及发行版默认 `log4j2.yaml` 里与授权审计相关的 appender 与 logger 设置。

固定上游：

- `apache/kafka`，标签 `4.4.0`，提交 `1156b2752aaa28eafc0b4c4d387e63356793268d`，许可 Apache-2.0。

原文件（路径相对仓库根，原文在 [`../上游原文/kafka-4.4.0/`](../上游原文/kafka-4.4.0/LICENSE) 下同名位置）：

- `metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizerData.java`
- `server-common/src/main/java/org/apache/kafka/security/DelegationTokenManager.java`
- `server-common/src/main/java/org/apache/kafka/server/config/DelegationTokenManagerConfigs.java`
- `metadata/src/main/java/org/apache/kafka/controller/DelegationTokenControlManager.java`
- `metadata/src/main/java/org/apache/kafka/metadata/DelegationTokenData.java`
- `config/log4j2.yaml`

说明：代码块为上游原文节选，除省略号外未改动代码；以 `//` 或正文形式出现的中文为本库补写注释。行号均指固定提交中的原文件行号，不是本文件的页内行号。下文涉及的运行时行为全部来自静态阅读，未编译、未启动 broker/controller，未执行 `kafka-delegation-tokens.sh`，未运行任何日志采集或检测规则。

---

## 1. `StandardAuthorizerData`：数据对象与日志器

- L58-63：类注释“封装 StandardAuthorizer 拥有的配置与 ACL 数据；**非线程安全**”。它是 `StandardAuthorizer` 用 `volatile` 引用指向的不可变快照对象（除 `addAcl`/`removeAcl` 在同一写者上下文内替换 `aclCache` 字段外，其余字段 final），读者每次 `authorize()` 取一次引用即可保证一致性。
- L64-73：通配常量：`WILDCARD = "*"`（用于主机与资源名）；`WILDCARD_PRINCIPAL = "User:*"`（ACL 主体字符串通配）；`WILDCARD_KAFKA_PRINCIPAL = new KafkaPrincipal("User", "*")`。**主体通配只认 `User:*`**，其它主体类型（如 `Group:*`）不会自动匹配。
- L75-83：两个日志器字段：`log` 为普通日志，`auditLog` 为审计日志。
- L110-116：`createLogger(nodeId)` 使用 `LogContext("[StandardAuthorizer " + nodeId + "] ")` 生成带节点前缀的类日志器（`StandardAuthorizerData` 类名）；`auditLogger()` 直接取名为 **`kafka.authorizer.logger`** 的日志器。因此所有审计行都写到该 logger，由 `log4j2.yaml` 路由到 `kafka-authorizer.log`（第 4 节）。
- L118-125：`createEmpty()`：节点 `-1`、`aclMutator=null`、`loadingComplete=false`、空 super users、默认结果 `DENIED`、空 `AclCache`。注意初始态的 `loadingComplete=false` 会让非 super user 的判定抛 `AuthorizerNotReadyException`（第 2.1 节），直到初始加载完成。
- L127-140：构造器把 `defaultResult` 包成 `DefaultRule` 存为 `noAclRule`；`auditLog` 固定取 `kafka.authorizer.logger`。
- L142-183：四个复制方法每次创建新的 `StandardAuthorizerData`：`copyWithNewAclMutator`、`copyWithNewLoadingComplete`、`copyWithNewConfig(nodeId, superUsers, defaultResult)`（用新 nodeId 重建带前缀日志器，L165）、`copyWithNewAcls(aclCache)`（L173-183，记录 INFO 日志“Initialized with {} acl(s).”）。后者的参数是 `AclCache`，返回新数据对象；`StandardAuthorizer.loadSnapshot()` 把新构建的缓存复制到当前数据上时触发这条 INFO。
- L185-204：`addAcl(id, acl)` 生成新的 `AclCache` 并写回字段，trace 记录“Added ACL {}: {}”；异常时记 error“addAcl error”并重抛。`removeAcl(id)` 先移除并取旧快照（`getAcl(id)` 从移除后的快照取），trace 记录“Removed ACL {}: {}”，异常记 error“removeAcl error”并重抛。**两条记录都是 trace 级别**，在默认 INFO 级别下不会出现在 `server.log`；且不包含操作者身份。

## 2. `authorize()`：判定顺序与审计触发（L218-309）

### 2.1 判定入口（L218-251）

```java
    public AuthorizationResult authorize(
        AuthorizableRequestContext requestContext,
        Action action
    ) {
        if (action.resourcePattern().patternType() != LITERAL) {
            throw new IllegalArgumentException("Only literal resources are supported. Got: " + action.resourcePattern().patternType());
        }
        KafkaPrincipal principal = baseKafkaPrincipal(requestContext);
        final MatchingRule rule;

        // Superusers are authorized to do anything.
        if (superUsers.contains(principal.toString())) {
            rule = SuperUserRule.INSTANCE;
        } else if (!loadingComplete) {
            throw new AuthorizerNotReadyException();
        } else {
            rule = findAclRule(
                matchingPrincipals(requestContext),
                requestContext.clientAddress().getHostAddress(),
                action
            );
        }
        logAuditMessage(principal, requestContext, action, rule);
        return rule.result();
    }
```

- L218-226：Javadoc 说明判定语义：任何匹配的 `DENY` 都拒绝，无论有多少 `ALLOW`；既无 `ALLOW` 也无 `DENY` 匹配时返回默认结果；并提醒默认结果通常应配置为 `DENIED`，但有人（和单元测试）会配置为 `ALLOWED`。
- L231-233：**只接受资源模式类型为 `LITERAL` 的 Action**，其它类型直接抛 `IllegalArgumentException("Only literal resources are supported. Got: ...")`。因此请求侧必须以具体资源名（`LITERAL`）发起判定；`PREFIXED` 的 ACL 是靠判定器的扫描匹配到具体资源名，而不是作为 Action 的模式。
- L234：`baseKafkaPrincipal(requestContext)`（L457-462）把会话主体归一为 `KafkaPrincipal`：若 `principal()` 的运行时类**恰为** `KafkaPrincipal.class` 直接使用，否则用其类型与名称新建基类对象（丢弃自定义子类的附加字段）。后续 super user 比较与审计打印都用这个归一化主体。
- L237-241：**super user 检查先于加载完成检查**：`superUsers.contains(principal.toString())` 命中时规则为 `SuperUserRule.INSTANCE`（结果恒为 `ALLOWED`，`toString()` 为 `"SuperUser"`），此时即使 `loadingComplete=false` 也直接放行。super users 集合元素来自配置字符串的 `trim` 结果（注释 04 第 2.3 节），与 `principal.toString()`（形如 `User:alice`）做**区分大小写的字符串包含比较**。因此配置里大小写、类型前缀必须与主体字符串完全一致。
- L240-241：非 super user 且加载未完成 → 抛 `AuthorizerNotReadyException`（请求失败并返回相应错误，而不是默认拒绝）。这对应监听器启动阶段的等待：正常对外监听器会在加载完成后才放行，但内部连接/早启动监听器可能遇到该异常。
- L242-248：否则 `findAclRule(matchingPrincipals(requestContext), requestContext.clientAddress().getHostAddress(), action)`：`matchingPrincipals()`（L464-470）返回 `{归一化主体, User:*}` 两个元素；主机取 `clientAddress().getHostAddress()` 字符串。
- L249-250：无论规则来源（SuperUser、ACL 匹配、默认允许/拒绝）都调用 `logAuditMessage(principal, requestContext, action, rule)`，再返回 `rule.result()`。审计是否真正落盘取决于规则结果、`logIfAllowed`/`logIfDenied` 与 logger 级别（第 2.2 节）。

### 2.2 审计消息构造与级别条件（L253-309）

```java
    private String buildAuditMessage(
        KafkaPrincipal principal,
        AuthorizableRequestContext context,
        Action action,
        MatchingRule rule
    ) {
        StringBuilder bldr = new StringBuilder();
        bldr.append("Principal = ").append(principal);
        bldr.append(" is ").append(rule.result() == ALLOWED ? "Allowed" : "Denied");
        bldr.append(" operation = ").append(action.operation());
        bldr.append(" from host = ").append(context.clientAddress().getHostAddress());
        bldr.append(" on resource = ");
        appendResourcePattern(action.resourcePattern(), bldr);
        bldr.append(" for request = ").append(ApiKeys.forId(context.requestType()).name);
        bldr.append(" with resourceRefCount = ").append(action.resourceReferenceCount());
        bldr.append(" based on rule ").append(rule);
        return bldr.toString();
    }
```

- L253-270：审计消息字段顺序固定为：`Principal = <主体>`、`is Allowed|Denied`、`operation = <操作枚举名>`、`from host = <客户端 IP>`、`on resource = <资源类型>:<模式类型>:<资源名>`、`for request = <API 名称>`、`with resourceRefCount = <引用计数>`、`based on rule <规则>`。其中主体是 `KafkaPrincipal.toString()`（`类型:名称`）；API 名称由 `ApiKeys.forId(requestType).name` 给出（如 `PRODUCE`、`FETCH`、`DESCRIBE_ACLS` 等）；`resourceReferenceCount` 来自 Action。
- L272-278：`appendResourcePattern()` 输出 `SecurityUtils.resourceTypeName(resourceType)` + `":"` + `patternType` + `":"` + 资源名。资源类型显示名由 `SecurityUtils.resourceTypeName` 生成（未归档，不推断各类型的具体拼写），模式类型使用枚举 `toString()`（Action 要求 `LITERAL`，所以通常显示 `LITERAL`）。
- L280-309：`logAuditMessage()` 的级别逻辑：

```java
        switch (rule.result()) {
            case ALLOWED:
                // logIfAllowed is true if access is granted to the resource as a result of this authorization.
                // In this case, log at debug level. If false, no access is actually granted, the result is used
                // only to determine authorized operations. So log only at trace level.
                if (action.logIfAllowed() && auditLog.isDebugEnabled()) {
                    auditLog.debug(buildAuditMessage(principal, requestContext, action, rule));
                } else if (auditLog.isTraceEnabled()) {
                    auditLog.trace(buildAuditMessage(principal, requestContext, action, rule));
                }
                return;

            case DENIED:
                // logIfDenied is true if access to the resource was explicitly requested. Since this is an attempt
                // to access unauthorized resources, log at info level. If false, this is either a request to determine
                // authorized operations or a filter (e.g for regex subscriptions) to filter out authorized resources.
                // In this case, log only at trace level.
                if (action.logIfDenied()) {
                    auditLog.info(buildAuditMessage(principal, requestContext, action, rule));
                } else if (auditLog.isTraceEnabled()) {
                    auditLog.trace(buildAuditMessage(principal, requestContext, action, rule));
                }
        }
```

- 允许（`ALLOWED`）：只有 `action.logIfAllowed()` 为真**且** `kafka.authorizer.logger` 的 DEBUG 已启用时才写 DEBUG；否则若 TRACE 启用则写 TRACE。**在默认 `log4j2.yaml` 把 `kafka.authorizer.logger` 设为 INFO 的情况下，允许结果不会写入 `kafka-authorizer.log`**（既不满足 `isDebugEnabled()`，也不满足 `isTraceEnabled()`）。
- 拒绝（`DENIED`）：`action.logIfDenied()` 为真时直接 `info(...)`（INFO 级别；默认 logger 级别为 INFO，因此会落盘）；否则若 TRACE 启用写 TRACE。`logIfDenied=false` 的来源按注释包括：请求“查询某主体拥有哪些授权操作”的判定，以及正则订阅等“过滤掉无权资源”的探测。
- 两种结果都在 TRACE 级别下无条件记录（只要 TRACE 开启），因此把 `kafka.authorizer.logger` 调到 TRACE 会使**所有**判定（含探测、过滤、授权操作计算）全部落盘，日志量与敏感度都会明显上升。
- 审计行文本里包含主体名、客户端 IP、操作、资源类型/模式/资源名、API 名、引用计数与规则描述；规则描述 `MatchingAcl(acl=...)` 内嵌 `StandardAcl` 的 record `toString()`，形如 `StandardAcl[resourceType=..., resourceName=..., patternType=..., principal=..., host=..., operation=..., permissionType=...]`，即命中规则时会把整条 ACL 七字段打印出来；`SuperUser`、`DefaultAllow`、`DefaultDeny` 分别来自第 5 节三个 `MatchingRule` 的 `toString()`。
- 与官方文档的对应：`security-model.md` L115-119 说明审计使用 `kafka.authorizer.logger`，INFO 记录拒绝、DEBUG 也记录允许，建议送往异地持久且仅追加的存储，并说明 Kafka 不内置防篡改链；`authorization-and-acls.md` L37-39 说明未配置 ACL 时只有 super users 能访问。这两段说明与本节代码一致。

## 3. `findAclRule()`：按资源名逆序的有界扫描

### 3.1 扫描思路与示例（L311-365）

```java
        // This code relies on the ordering of StandardAcl within the NavigableMap.
        // Entries are sorted by resource type first, then REVERSE resource name.
        // Therefore, we can find all the applicable ACLs by starting at
        // (resource_type, resource_name) and stepping forwards until we reach
        // an ACL with a resource name which is not a prefix of the current one.
        // At that point, we need to search for if there are any more ACLs at
        // the first divergence point.
        //
        // For example, when trying to authorize a TOPIC resource named foobar, we would
        // start at element 2, and continue on to 3 and 4 following map:
        //
        // 1. rs=TOPIC rn=gar pt=PREFIX
        // 2. rs=TOPIC rn=foobar pt=PREFIX
        // 3. rs=TOPIC rn=foob pt=LITERAL
        // 4. rs=TOPIC rn=foo pt=PREFIX
        // 5. rs=TOPIC rn=fb pt=PREFIX
        // 6. rs=TOPIC rn=fa pt=PREFIX
        // 7. rs=TOPIC rn=f  pt=PREFIX
        // 8. rs=TOPIC rn=eeee pt=LITERAL
        //
        // Once we reached element 5, we would jump to element 7.
```

- L316-336：注释解释利用 `StandardAcl` 在有序集合中的顺序（资源类型升序、资源名**逆序**）：从 `(resourceType, resourceName)` 位置向后走，直到遇到资源名不再是当前请求资源名前缀的条目；此时把“查找起点”缩短到两者的公共前缀（第一处分歧点之前），从那里继续向后找，示例中从元素 5（`fb`）跳到元素 7（`f`）再结束。这样只需扫描“请求资源名本身、其逐个前缀、以及 `*` 通配”的所有 ACL，而不是全表。
- L337-345：用 `noAclRule` 构造 `MatchingRuleBuilder`；构造第一个 exemplar：`new StandardAcl(action.resourcePattern().resourceType(), action.resourcePattern().name(), PatternType.UNKNOWN, "", "", AclOperation.UNKNOWN, AclPermissionType.UNKNOWN)`。注释说明 `UNKNOWN` 排序在所有模式类型之前，因此 exemplar 排在“同资源类型、同资源名”的所有真实 ACL（LITERAL、PREFIXED）之前，作为 `tailSet(exemplar, true)` 的起点。
- L346-350：取 `aclCache` 的局部快照引用，调用 `checkSection()` 扫描精确名与其前缀条目；若已发现拒绝 ACL（`foundDeny()`）立即返回构建结果（拒绝优先，无需再查通配）。
- L352-364：第二个 exemplar：`new StandardAcl(resourceType, "*", LITERAL, "", "", UNKNOWN, UNKNOWN)`，再调用 `checkSection()` 扫描 `LITERAL` 名称为 `*` 的“任意资源名”ACL；最后返回 `build()`。
- 注意：`StandardAcl` 的排序在资源名之后依次是 `patternType`、`operation`、`principal`、`host`、`permissionType`（注释 04 第 3.1 节），所以 exemplar 的 `UNKNOWN` 字段保证它排在同资源类型、同资源名、同模式类型的真实 ACL 之前；`tailSet(exemplar, true)` 包含 exemplar 位置起的所有元素。

### 3.2 `matchesUpTo()` 与 `checkSection()`（L367-432）

```java
    static int matchesUpTo(
        String resource,
        String pattern
    ) {
        int i = 0;
        while (true) {
            if (resource.length() == i) break;
            if (pattern.length() == i) break;
            if (resource.charAt(i) != pattern.charAt(i)) break;
            i++;
        }
        return i;
    }
```

- L367-379：`matchesUpTo()` 返回两个字符串的最长公共前缀长度（区分大小写）。
- L381-397：`checkSection()` 从 `aclCacheSnapshot.aclsByResource().tailSet(exemplar, true)` 取迭代器，逐个检查：资源类型与请求不一致时 `break`（已离开该资源类型区段）。
- L398-405：计算 `matchesUpTo = matchesUpTo(resourceName, acl.resourceName())`。若等于 ACL 资源名长度（即 ACL 名是请求名的前缀，或与请求名相等）：
  - 如果 ACL 是 `LITERAL` 且不是完全相等（`matchesUpTo != resourceName.length()`），**跳过该 ACL**（字面名只是前缀不构成匹配），但继续扫描后续条目，因为后面可能还有 `PREFIXED` 条目。
  - 否则（完全相等的 LITERAL，或任意是请求名前缀的 PREFIXED）进入匹配处理（L423 起）。
- L407-422：若 ACL 资源名不是请求名的前缀，且不是 `LITERAL` 通配 `*` 的特殊情形：把 exemplar 的 `resourceName` 替换为 `exemplar.resourceName().substring(0, matchesUpTo)`（保留其它字段，尤其 `patternType=UNKNOWN`），用新 exemplar 重新 `tailSet(exemplar, true)` 并重置迭代器 `continue`。这样在“第一处分歧点”之前重新定位，继续寻找更短前缀上的 ACL；由于 exemplar 名长度严格缩短，循环必然终止。通配条目（`*` + `LITERAL`）不会被这个分支跳过：`matchesUpTo` 为 0 且 ACL 名就是 `*`，条件 `!(acl.resourceName().equals("*") && acl.patternType() == LITERAL)` 为假，因此落入后续匹配处理——所以第一轮 `checkSection()` 实际也会处理 `*` 通配条目（它们按逆序排在扫描路径的末端）。
- L423-430：进入匹配处理的每条 ACL 先置 `hasResourceAcls = true`（**不论主体、主机、操作是否匹配**），再调用 `findResult(action, matchingPrincipals, host, acl)`：
  - 返回 `ALLOWED`：记录 `allowAcl = acl`（后遇到允许会覆盖先前的，仅影响审计行里显示的规则）。
  - 返回 `DENIED`：记录 `denyAcl = acl` 并**立即 `return`**（该区段扫描结束；拒绝优先）。
  - 返回 `null`（不匹配）：继续。
- `hasResourceAcls` 在 `findResult` 之前置位，带来一个重要语义：**`allow.everyone.if.no.acl.found=true` 的“未找到 ACL”是按资源维度而不是按主体维度判断的**——只要该资源（或 `*` 通配）存在任意一条 ACL（哪怕属于别人、或操作不同），`hasResourceAcls` 就为真，最终 `build()` 会给出 `DefaultDeny` 而不是 `DefaultAllow`。这是从代码顺序（L423 在 L424 之前）直接读出的结论。
- 扫描成本（静态推断）：每次判定通常只遍历请求资源名、其前缀与 `*` 相关的条目；但若前缀集合或同类型 ACL 密集，缩短 exemplar 会多次重建 `tailSet`。未实测耗时。

## 4. `findResult()`：主体、主机、操作匹配与隐含权限（L434-524）

```java
    private static final Set<AclOperation> IMPLIES_DESCRIBE =
        Set.of(DESCRIBE, READ, WRITE, DELETE, ALTER);

    private static final Set<AclOperation> IMPLIES_DESCRIBE_CONFIGS =
        Set.of(DESCRIBE_CONFIGS, ALTER_CONFIGS);
```

- L434-444：两个集合的注释都强调“when used in an ALLOW acl”：只有 `ALLOW` ACL 才享受隐含关系。`IMPLIES_DESCRIBE = {DESCRIBE, READ, WRITE, DELETE, ALTER}`；`IMPLIES_DESCRIBE_CONFIGS = {DESCRIBE_CONFIGS, ALTER_CONFIGS}`。注意 `READ/WRITE/DELETE/ALTER` 隐含 `DESCRIBE`；`ALTER_CONFIGS` 隐含 `DESCRIBE_CONFIGS`；`ALL` 单独处理（L503）。
- L446-470：`matchingPrincipals()` 返回的集合包含归一化主体与 `User:*`；也就是说 ACL 的主体为 `User:*` 时匹配任何用户的请求（与主体类型无关），其它类型通配不生效。
- L484-491：`findResult()` 先查主体：`matchingPrincipals.contains(acl.kafkaPrincipal())`，不包含返回 `null`。`acl.kafkaPrincipal()` 对没有冒号的主体字符串抛 `IllegalStateException`（注释 04 第 3.1 节），这意味着元数据里若存在格式错误的主体，判定会在异常中失败而不是跳过该 ACL。
- L493-495：主机匹配：ACL 主机为 `*`、或与请求主机字符串完全相等、或 `CidrUtils.isInRange(host, acl.host())`（CIDR 区间判定，方法未归档）；否则返回 `null`。
- L496-502：注释说明操作匹配的“略微复杂之处”：READ、WRITE、DELETE、ALTER 等操作隐含 `DESCRIBE`，`ALTER_CONFIGS` 等隐含 `DESCRIBE_CONFIGS`；**但规则只适用于 ALLOW ACL**，例如对某资源的 `DENY READ` 并不会拒绝该资源的 `DESCRIBE`。
- L503-521：操作匹配分支：
  - 若 `acl.operation() == ALL`：跳过操作检查，任何请求操作都匹配（因此 `ALLOW ALL` 允许一切、`DENY ALL` 拒绝一切）。
  - 否则若 ACL 权限类型为 `ALLOW`：
    - 请求 `DESCRIBE`：ACL 操作必须在 `IMPLIES_DESCRIBE` 中，否则返回 `null`；
    - 请求 `DESCRIBE_CONFIGS`：ACL 操作必须在 `IMPLIES_DESCRIBE_CONFIGS` 中，否则返回 `null`；
    - 其它请求操作：必须与 ACL 操作相等，否则返回 `null`。
  - 否则（`DENY` 以及任何非 `ALLOW` 权限类型）：请求操作必须与 ACL 操作完全相等，否则返回 `null`。
- L523：匹配全部通过后返回 `acl.permissionType().equals(ALLOW) ? ALLOWED : DENIED`。**注意**：只要主体、主机、操作匹配且权限类型不是 `ALLOW`，都返回 `DENIED`——包括 `DENY`，也包括理论上不应落入正常记录的非 ALLOW/DENY 取值（例如 `ANY`/`UNKNOWN`，若元数据里出现）。这属于“白名单放行、其余拒绝”的写法。
- 综上，一次普通判定（非 super user）的完整优先级为：`DENY` 匹配（精确或隐含不允许）→ 拒绝；否则任一 `ALLOW` 匹配 → 允许；否则有资源 ACL → `DefaultDeny`；否则 `noAclRule`（由 `allow.everyone.if.no.acl.found` 决定 `DefaultAllow`/`DefaultDeny`）。注意隐含权限只扩大 `ALLOW` 的覆盖范围，不扩大 `DENY` 的覆盖范围。

## 5. `MatchingRule` 与结果合成（L526-600）

- L536-552：`MatchingRule` 接口只有 `result()`；`SuperUserRule` 是单例，结果 `ALLOWED`，`toString()` 为 `"SuperUser"`。
- L554-560：`DefaultRule` 是 record，`toString()` 在结果 `ALLOWED` 时为 `"DefaultAllow"`，否则 `"DefaultDeny"`。
- L562-568：`MatchingAclRule` 是 record，`toString()` 为 `"MatchingAcl(acl=" + acl + ")"`，内嵌 `StandardAcl` 的完整字段文本。
- L570-596：`MatchingRuleBuilder` 字段 `denyAcl`、`allowAcl`、`hasResourceAcls`；`foundDeny()` 即 `denyAcl != null`（L581-583）；`build()`（L585-595）的合成顺序是：
  1. `denyAcl != null` → `MatchingAclRule(denyAcl, DENIED)`；
  2. 否则 `allowAcl != null` → `MatchingAclRule(allowAcl, ALLOWED)`；
  3. 否则 `!hasResourceAcls` → `noAclRule`（配置的默认结果）；
  4. 否则 → 常量 `DENY_RULE`（`DefaultRule(DENIED)`，`toString()` 为 `"DefaultDeny"`）。
- L598-600：`getAclCache()` 供 `StandardAuthorizer.loadSnapshot()` 复制缓存使用；`acls(filter)`（L532-534）直接委托 `aclCache.acls(filter)` 做线性过滤。

## 6. 委托令牌：配置、密钥派生与生命周期

### 6.1 配置项（`DelegationTokenManagerConfigs.java` L30-67）

```java
    public static final String DELEGATION_TOKEN_SECRET_KEY_CONFIG = "delegation.token.secret.key";
    public static final String DELEGATION_TOKEN_SECRET_KEY_DOC = "Secret key to generate and verify delegation tokens. The same key must be configured across all the brokers. " +
            " If using Kafka with KRaft, the key must also be set across all controllers. " +
            " If the key is not set or set to empty string, brokers will disable the delegation token support.";
```

- L31-34：`delegation.token.secret.key`：生成与验证委托令牌的密钥；**所有 broker 必须配同一密钥，KRaft 下所有 controller 也必须配置**；未设置或设为空串则 broker 禁用委托令牌支持。官方文档 `authentication-using-sasl.md` L803 同样写明 secret 需跨 broker 与 controller 一致、为空则失败。
- L37-39：`delegation.token.max.lifetime.ms` 默认 7 天（`7 * 24 * 60 * 60 * 1000L`），说明写“超过该最大生命周期的令牌不能再续期”。
- L41-43：`delegation.token.expiry.time.ms` 默认 1 天，即令牌在需要续期前的有效时长。
- L45-47：`delegation.token.expiry.check.interval.ms` 默认 1 小时，是清理过期令牌的扫描间隔。
- L49-53：`CONFIG_DEF`：secret key 为 `PASSWORD` 类型默认 `null`；三个长整型默认值如上且都要求 `atLeast(1)`（必须 ≥1 毫秒）。
- L61-67：构造时取 `getPassword`；`tokenAuthEnabled = secretKey != null && !value().isEmpty()`——**空串算禁用**；其余三个长整型直接读取。

### 6.2 `DelegationTokenManager`：本地 HMAC 与 SCRAM 凭据准备（L42-128）

```java
    public DelegationTokenManager(DelegationTokenManagerConfigs config, DelegationTokenCache tokenCache) {
        this.tokenCache = tokenCache;

        byte[] keyBytes = config.tokenAuthEnabled() ? config.delegationTokenSecretKey().value().getBytes(StandardCharsets.UTF_8) : null;
        if (keyBytes == null || keyBytes.length == 0) {
            this.secretKey = null;
        } else {
            this.secretKey = createSecretKey(keyBytes);
        }
    }
```

- L42-44：HMAC 算法固定 `HmacSHA512`；`ERROR_TIMESTAMP = -1`。
- L49-58：密钥按 UTF-8 字节构造 `SecretKeySpec`；禁用或空字节时 `secretKey = null`。`isEnabled()`（L107-109）以 `secretKey != null` 为准。
- L64-74：`createHmac(tokenId, secretKey)` 计算 `HMAC-SHA512(secretKey, UTF8(tokenId))`；密钥非法抛 `IllegalArgumentException("Invalid key to HMAC computation", e)`，其它异常抛 `RuntimeException("Error while creating HMAC", e)`。
- L76-83：`prepareScramCredentials(hmacString)` 对两种 SCRAM 机制分别用 `ScramFormatter.generateCredential(hmacString, mechanism.minIterations())` 生成凭据：**用令牌 HMAC 的 Base64 字符串作为“密码”，盐为每次生成的随机盐，迭代次数取机制下限 4096**（`ScramMechanism` 定义见注释 02）。因此同一个令牌每次调用 `updateToken()` 都会得到不同的盐和 SCRAM 凭据，缓存中以令牌当前凭据为准。
- L85-89：`updateToken(token)` 取 `token.hmacAsBase64String()` 准备 SCRAM 凭据并更新 `DelegationTokenCache`。`tokenCache` 的更新/失效细节在 `DelegationTokenCache`（未归档）。
- L91-94：`getDelegationToken(tokenInfo)` 用本地密钥重新计算 `HMAC(tokenId)` 并构造 `DelegationToken(tokenInfo, hmac)`；这意味着 **元数据记录不需要保存 HMAC**，只要各节点配置相同 secret key 就能按 tokenId 重算（第 6.4 节 `DelegationTokenData` 的记录字段也印证这一点）。
- L96-98：`removeToken(tokenId)` 从缓存移除。
- L100-105：`getTokens(filterToken)` 用谓词过滤缓存中的令牌并逐个重算 HMAC 返回。
- L111-128：`filterToken(requesterPrincipal, owners, token, authorizeToken, authorizeRequester)` 的可见性判定：① 若指定了 `owners` 且其中没有任何一个满足 `token.ownerOrRenewer(...)`，返回 `false`（不列出）；② 否则若请求者是所有者或续期者，返回 `true`；③ 否则返回 `authorizeToken(tokenId) || authorizeRequester(token.owner())`，即要么被授权描述该令牌、要么被授权以所有者身份操作（两个函数由调用方注入，具体 ACL 判定未归档；对应文档 `authentication-using-sasl.md` L813 的“描述他人令牌需要 `DESCRIBE_TOKENS` on `User`”）。

### 6.3 `DelegationTokenControlManager`：签发、续期、过期与清理（L131-366）

```java
        long maxLifeTime = tokenDefaultMaxLifetimeMs;
        if (requestData.maxLifetimeMs() > 0) {
            maxLifeTime = Math.min(maxLifeTime, requestData.maxLifetimeMs());
        }

        long maxTimestamp = sum(now, maxLifeTime);
        long expiryTimestamp = Math.min(maxTimestamp, sum(now, tokenDefaultRenewLifetimeMs));
```

- L63：`MAX_RECORDS_PER_EXPIRATION = 1000`，每次批量清理最多生成 1000 条删除记录。
- L131-141：`createHmac(tokenId)` 用 `HmacSHA512` 与 `toBytes(tokenSecretKeyString)` 直接构造 `SecretKeySpec`（与 `DelegationTokenManager` 的算法一致）。L143-146：`getToken(hmac)` 把请求里的 HMAC 字节做 Base64 后调用 `tokenCache.tokenForHmac(base64Pwd)` 反查令牌；**请求方必须出示 HMAC，控制器通过缓存反查 tokenId，而不是从请求里传 tokenId**。
- L148-150：`allowedToRenew(tokenInfo, renewer)`：主体等于所有者，或在续期者集合中。
- L152-154：`isEnabled()` 为 `tokenSecretKeyString != null`。静态对照：管理器侧 `DelegationTokenManagerConfigs.tokenAuthEnabled()` 把空串视为禁用，而控制管理器侧这里只判 `null`；`tokenSecretKeyString` 由构建器传入（装配代码未归档，可能在传入前已把空串转为 `null`，也可能以空串启用 HMAC）。仅记录此差异，不推断装配结果。
- L160-231 `createDelegationToken()`：
  - L165-171：`owner` 默认为调用者主体；若请求带非空 `ownerPrincipalName`，则**用请求指定的类型与名称覆盖 owner**。响应里 L172-176 同时写出 owner 与 `tokenRequesterPrincipalName/Type`（调用者）。也就是说该接口允许代申请令牌（例如为服务账号签发）；是否有权限校验（如需要 `User` 上的 `CREATE_TOKENS` 或对目标用户的权限）在请求处理层完成，本类未展示，不能仅凭本类判断。
  - L180-188：未启用 → `DELEGATION_TOKEN_AUTH_DISABLED`；元数据版本不支持委托令牌 → `UNSUPPORTED_VERSION`。
  - L190-196：`maxLifeTime = tokenDefaultMaxLifetimeMs`，若请求 `maxLifetimeMs > 0` 则取较小值（`min(默认, 请求)`，即请求只能缩短不能延长）；`maxTimestamp = now + maxLifeTime`（溢出保护）；`expiryTimestamp = min(maxTimestamp, now + tokenDefaultRenewLifetimeMs)`。
  - L198：`tokenId = Uuid.randomUuid().toString()`。
  - L200-207：续期者列表逐项检查：`principalType` 必须等于 `"User"`（`KafkaPrincipal.USER_TYPE`），否则整个请求返回 `INVALID_PRINCIPAL_TYPE`；通过后加入 `KafkaPrincipal`。
  - L209-214：计算 HMAC；失败时返回对应错误码（不生成记录）。
  - L216-217：构造 `TokenInformation(tokenId, owner, context.principal(), renewers, now, maxTimestamp, expiryTimestamp)`（tokenId、所有者、请求者、续期者、签发时间、最大时间戳、到期时间戳）。
  - L221-229：响应设置 `issueTimestampMs=now`、`expiryTimestampMs`、`maxTimestampMs`、`tokenId`、`hmac`（原始字节），并把 `DelegationTokenRecord`（版本 0）加入记录列表。**hMac 只在响应中返回给调用方**，记录里不保存（第 6.4 节）。
- L233-282 `renewDelegationToken()`：依次检查启用、版本（L242-250）；按 HMAC 查令牌不存在 → `DELEGATION_TOKEN_NOT_FOUND`（L252-256）；`maxTimestamp < now || expiryTimestamp < now` → `DELEGATION_TOKEN_EXPIRED`（L258-260）；不满足 `allowedToRenew` → `DELEGATION_TOKEN_OWNER_MISMATCH`（L262-264）。续期时长 `renewLifeTime = 默认续期时长`，请求 `renewPeriodMs > 0` 时取 `min(默认, 请求)`（L266-269）；新到期时间 `min(maxTimestamp, now + renewLifeTime)`（L270-271）；写入记录仅更新 `expirationTimestamp`（L279-280）。
- L284-334 `expireDelegationToken()`：启用/版本/查令牌同前（L303-307）；不满足 `allowedToRenew` → `OWNER_MISMATCH`（L309-311）。**`expiryTimePeriodMs < 0` 时立即删除**：响应到期时间设为 `now`，写入 `RemoveDelegationTokenRecord(tokenId)`（L313-318）；否则若已过期返回 `DELEGATION_TOKEN_EXPIRED`（L319-320）；否则 `expiryTimestamp = min(maxTimestamp, now + expiryTimePeriodMs)` 并更新记录（L321-331）。注意 `expire` 的权限判定复用了 `allowedToRenew`（所有者或续期者）。
- L336-354 `sweepExpiredDelegationTokens()`：定期遍历缓存中的令牌；`maxTimestamp < now || expiryTimestamp < now` 的视为过期，**记 INFO 日志“Delegation token expired for token: {} for owner: {}”**（tokenId 与 `ownerAsString()`）并加入 `RemoveDelegationTokenRecord`；每累计 1000 条返回 `ControllerResult.of(records, true)` 表示还有剩余待处理，否则返回 `false`。这条 INFO 日志是委托令牌过期在 controller 侧的主要可见记录。
- L356-362：`replay()` 两个重载分别记 INFO 日志“Replayed DelegationTokenRecord for {}.”与“Replayed RemoveDelegationTokenRecord for {}.”，**只打印 tokenId**，不打印所有者、请求者或时间戳。`replay()` 在本类仅打日志，缓存更新由其他组件（`DelegationTokenCache`/元数据加载器）完成，未归档。
- L364-366：`sum(now, duration)` 在 `now > Long.MAX_VALUE - duration` 时返回 `Long.MAX_VALUE`，防止时间戳加法溢出。
- 时间来源：`private final Time time = Time.SYSTEM;`（L65），没有可注入的时钟字段；控制器测试通过别的手段替换，此处静态可见为系统时钟。

### 6.4 `DelegationTokenData`：元数据记录字段（L28-70）

```java
    public DelegationTokenRecord toRecord() {
        return new DelegationTokenRecord()
            .setOwner(tokenInformation.ownerAsString())
            .setRequester(tokenInformation.tokenRequesterAsString())
            .setRenewers(new ArrayList<>(tokenInformation.renewersAsString()))
            .setIssueTimestamp(tokenInformation.issueTimestamp())
            .setMaxTimestamp(tokenInformation.maxTimestamp())
            .setExpirationTimestamp(tokenInformation.expiryTimestamp())
            .setTokenId(tokenInformation.tokenId());
    }
```

- L33：record 只包一个 `TokenInformation`。
- L35-48：`fromRecord()` 解析 `renewers` 列表、`owner`、`requester` 主体字符串，并复原 tokenId、签发/最大/到期时间戳。
- L50-59：`toRecord()` 写出的字段为 owner、requester、renewers、issueTimestamp、maxTimestamp、expirationTimestamp、tokenId。**没有 hmac 字段**（由各节点用共享密钥与 tokenId 重算），也没有除请求者之外的“执行人”字段；requester 即申请主体（可被 `ownerPrincipalName` 覆盖 owner 后的请求者仍保留为调用者）。
- L61-70：`toString()` 把整个 `tokenInformation` 显示为 `[hidden]`；注释说明这是有意隐藏（历史原因未改 `TokenInformation` 隐藏敏感数据）。`TokenInformation` 的 `toString` 是否仍可能出现在其它日志路径未在本专题归档范围内验证。

## 7. 默认日志配置：`config/log4j2.yaml`

### 7.1 格式、appender 与滚动（L16-88）

```yaml
      - name: "logPattern"
        value: "[%d] %p %m (%c)%n"
```

- L16-17 注释：未指定的 logger 与 `additivity=true` 的 logger 输出到 `server.log` 与 stdout；INFO 只对未指定级别的 logger 生效。
- L21-25：`kafka.logs.dir` 默认 `.`（通常由启动脚本设系统属性）；日志格式 `[%d] %p %m (%c)%n`，即 `[时间戳] 级别 消息 (logger名)` 换行。审计行会以 `INFO` + 消息 + `(kafka.authorizer.logger)` 的形式出现。
- L35-88：六个 `RollingFile` appender，文件名分别为 `server.log`、`state-change.log`、`kafka-request.log`、`log-cleaner.log`、`controller.log`、`kafka-authorizer.log`，都位于 `${sys:kafka.logs.dir}/` 下；`filePattern` 按小时滚动（`%d{yyyy-MM-dd-HH}`，`modulate: true`、`interval: 1`），布局同一 `logPattern`。**配置中没有 `DefaultRolloverStrategy` 或按数量/天数删除的触发器**，也就是说滚动日志的保留与清理不在此文件内，需由外部 logrotate/运维策略处理。

### 7.2 logger 与路由（L90-162）

| logger 名 | 级别 | additivity | appender | 说明 |
| --- | --- | --- | --- | --- |
| Root | INFO | — | STDOUT、KafkaAppender | `server.log` + 控制台 |
| `kafka` | INFO | 默认 true | 继承 Root | 无独立 appender |
| `org.apache.kafka` | INFO | 默认 true | 继承 Root | 无独立 appender |
| `kafka.request.logger` | WARN | false | RequestAppender | `kafka-request.log`；默认只在 WARN 及以上才有输出 |
| `kafka.network.RequestChannel$` | WARN | false | RequestAppender | `kafka-request.log`，未启用的 TRACE 示例以注释给出（L111-122） |
| `org.apache.kafka.controller` | INFO | false | ControllerAppender | `controller.log` |
| `org.apache.kafka.storage.internals.log.LogCleaner*`、`Cleaner` | INFO | false | CleanerAppender | `log-cleaner.log` |
| `state.change.logger` | INFO | false | StateChangeAppender | `state-change.log` |
| `kafka.authorizer.logger` | INFO | false | AuthorizerAppender | `kafka-authorizer.log` |

- L105-110：`kafka.request.logger` 默认 WARN 且不向 Root 传播。官方 `security-model.md` L119 也指出请求日志默认不开启。因此默认配置下 `kafka-request.log` 通常很少有条目；要观察请求级明细需要临时或持久调低该 logger 级别（会显著增加日志量）。
- L130-134：`org.apache.kafka.controller` INFO 单独写入 `controller.log`；`DelegationTokenControlManager`、`ScramControlManager` 等控制器类日志都在这个 logger 命名空间下（`log = logContext.logger(...)`，包名 `org.apache.kafka.controller`）。
- L152-156：`state.change.logger` 的 INFO 写入 `state-change.log`；元数据记录的 replay 日志通常经由该 logger（取决于各类实际使用的 `LogContext`，本专题未逐一核对所有类）。
- L157-162：`kafka.authorizer.logger` 为 INFO、`additivity: false`、只写 `AuthorizerAppender`（`kafka-authorizer.log`），不会同时出现在 `server.log` 或 stdout。结合第 2.2 节：**默认只有 `logIfDenied=true` 的拒绝判定会以 INFO 出现在 `kafka-authorizer.log`；允许判定需要把该 logger 调到 DEBUG 才会出现**（DEBUG 会同时受影响 controller 侧其它使用该 logger 的输出，但该 logger 仅审计代码使用）。
- L93-97：Root 为 INFO 且挂 STDOUT 与 `server.log`，因此 `StandardAuthorizer.configure()` 的 INFO（“set super.users=..., default result=...”）、`StandardAuthorizer.completeInitialLoad()` 的 INFO（“Completed initial ACL load process.”）、`copyWithNewAcls()` 的 INFO（“Initialized with N acl(s).”）、`DelegationTokenControlManager` 的 replay/过期 INFO 等都会出现在 `server.log`（或 `controller.log`，取决于该 logger 是否被 `org.apache.kafka.controller` 命中——`StandardAuthorizerData` 的类日志器名为 `org.apache.kafka.metadata.authorizer.StandardAuthorizerData`，归 `org.apache.kafka` 继承 Root，写 `server.log`；`DelegationTokenControlManager` 在 `org.apache.kafka.controller` 下写 `controller.log`）。这两类日志的落点不同，检测与取证时需要分别采集。

## 8. 审计相关事实汇总（供检测映射引用）

1. **审计只写一个 logger**：`kafka.authorizer.logger` → 默认 `kafka-authorizer.log`（additivity=false，不进 `server.log`）。默认级别 INFO。
2. **两条判定日志的级别门槛**：`ALLOWED` 需要 `logIfAllowed && isDebugEnabled()`，否则仅 TRACE；`DENIED` 需要 `logIfDenied` 即写 INFO，否则仅 TRACE。
3. **审计消息的固定字段与顺序**（L253-270）：`Principal = … is Allowed|Denied operation = … from host = … on resource = TYPE:PATTERN:name for request = API_NAME with resourceRefCount = n based on rule …`；规则文本可能为 `SuperUser`、`DefaultAllow`、`DefaultDeny`、`MatchingAcl(acl=StandardAcl[...])`。
4. **允许默认不可见**：默认 INFO 下无法从 `kafka-authorizer.log` 看到成功访问；只能看到被拒访问。若需成功审计必须调 DEBUG 并承担日志量与“允许探测”噪声。
5. **无认证失败的授权日志**：认证失败、TLS 握手失败、SASL 失败不经过 `StandardAuthorizerData`，不会出现在 `kafka-authorizer.log`；它们的日志点见注释 01/03 与主文，落点取决于具体 logger 配置（本专题未归档全部网络层类，检测映射中列为盲区）。
6. **super user 的每次判定**都会走 `logAuditMessage`，规则为 `SuperUser`；默认 INFO 下允许结果同样不落盘（除非该 Action 的 `logIfDenied` 与结果为 DENIED 无关——super user 永远 ALLOWED，因此默认不产生审计行）。
7. **ACL 变更无操作者审计**：`StandardAcl` 七字段无创建者/时间；`AclCache.addAcl/removeAcl`、`StandardAuthorizerData.addAcl/removeAcl` 只有 trace 日志（含 ACL 内容），默认不落盘；`CreateAcls`/`DeleteAcls` 请求自身是否留有其它 INFO 日志取决于请求处理层（未归档）。因此仅靠 Kafka 自身日志难以还原“谁改了 ACL”，需要外部审计通道（如 AdminClient 调用方日志、元数据日志采集或 mTLS/主体上下文日志）。
8. **授权器配置日志**：`StandardAuthorizer.configure()` 在 `server.log` 输出 `set super.users=..., default result=...`；`copyWithNewAcls()` 输出 `Initialized with N acl(s).`。可作为 super users 与默认策略的基线观察点。
9. **委托令牌日志**：签发/续期/过期在 `DelegationTokenControlManager` 中**没有成功审计日志**；只有 `sweepExpiredDelegationTokens()` 的过期 INFO（含 tokenId 与 owner）、两个 `replay()` 的 INFO（仅 tokenId），以及 `ScramControlManager.replay()` 的 INFO（用户名与机制）。`createDelegationToken()` 的响应含 HMAC 字节，但记录与 replay 日志不含 HMAC。
10. **元数据日志**：`UserScramCredentialRecord` 保存 salt、StoredKey、ServerKey、iterations（无明文口令）；`DelegationTokenRecord` 保存 owner、requester、renewers、三个时间戳、tokenId（无 HMAC）；`AccessControlEntryRecord` 保存 ACL 七字段。这些记录在元数据日志中按设计是集群内部数据，其静态存储/传输加密由集群整体安全配置决定，本专题未验证实际部署的磁盘或传输保护。

## 9. 未覆盖范围与静态阅读的边界

- 未归档：`CidrUtils`（CIDR 判定实现）、`SecurityUtils`（`resourceTypeName`、`parseKafkaPrincipal` 等）、`Action`、`AuthorizableRequestContext`、`AclMutator`、`ClusterMetadataAuthorizer`、`DelegationTokenCache`（含 `tokenForHmac` 与 `updateCache` 的实现）、`TokenInformation`、`DelegationTokenRecord`/`RemoveDelegationTokenRecord` 的 schema、以及 `CreateDelegationToken`/`RenewDelegationToken`/`ExpireDelegationToken`/`DescribeDelegationToken` 请求的鉴权与路由代码。本注释只在已归档调用点与文档明确处描述它们。
- 未归档 `OAuthBearer`、`GSSAPI`、`ScramSaslClient`、`SaslClientAuthenticator`；委托令牌的客户端登录流程（`tokenauth` 扩展的客户端侧）与令牌轮换期间在途连接的存活细节只有文档描述（`authentication-using-sasl.md` L790-879），本注释未从客户端源码验证。
- 未执行：未启动集群验证判定行为、未制造 ACL 场景核对 `MatchingAcl`/`DefaultAllow`/`DefaultDeny` 文本、未把 `kafka.authorizer.logger` 调到 DEBUG/TRACE 观察实际输出、未验证 `allow.everyone.if.no.acl.found` 在“资源有他人 ACL”时的行为（本注释的结论来自 `checkSection()` L423 在 `findResult()` 之前置位 `hasResourceAcls` 的静态阅读）、未验证委托令牌的签发/续期/过期/清理全流程、未验证日志轮转后的保留与权限。以上均需在隔离环境实测（检测映射第 6 节给出未执行的验证设计）。
