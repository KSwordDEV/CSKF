# 逐函数注释：JndiManager 2.14.1 与 2.15.0

注释对象为 Log4j2 `log4j-core` 中 `org.apache.logging.log4j.core.net.JndiManager` 的两个固定版本，并附带 `JndiLookup` 进入 JNDI 管理器前的关键行。所有行号来自归档标签的原始文件，未运行编译或测试。

| 版本 | 归档文件 | 固定提交 | 上游路径 | 行数 |
| --- | --- | --- | --- | --- |
| 2.14.1 | [../上游原文/logging-log4j2/2.14.1/JndiManager.java](../上游原文/logging-log4j2/2.14.1/JndiManager.java) | `rel/2.14.1` -> `be881e503e14b267fb8a8f94b6d15eddba7ed8c4` | `log4j-core/src/main/java/org/apache/logging/log4j/core/net/JndiManager.java` | 193 |
| 2.15.0 | [../上游原文/logging-log4j2/2.15.0/JndiManager.java](../上游原文/logging-log4j2/2.15.0/JndiManager.java) | `rel/2.15.0` -> `c30a1398a6697fb832c650870c44284d0052103e` | 同上 | 302 |

许可：Apache-2.0，许可见 `../上游原文/logging-log4j2/LICENSE.txt`。本注释是静态阅读笔记，证据分为来源原文、来源报告与静态推导；没有启动 LDAP/RMI 服务或运行 PoC。

## 1. 2.14.1：管理器创建与 lookup 都没有白名单

### 1.1 获取默认管理器与 InitialContext

- `JndiManager.getDefaultManager()` 在 `52-53` 行通过 `JndiManagerFactory` 取得管理器；工厂的 `createManager` 在 `178-184` 行构造 JNDI 上下文，其中 `180` 行直接执行 `new InitialContext(data)`。
- 归档的 2.14.1 代码在创建上下文前没有读取允许的协议、LDAP 主机、Java 类或引用属性列表；`data` 来自 Log4j2 的管理器配置与 JNDI 环境属性。
- 这意味着攻击者可控的 `ldap://主机/路径` 一旦走到 `JndiManager.lookup`，中间没有协议/主机过滤分支；是否继续加载对象由 JDK JNDI/LDAP 提供者、返回对象和 `trustURLCodebase` 等运行条件决定，这些不在本文件归档范围内。

### 1.2 lookup 只有一次 Context.lookup 转发

`JndiManager.lookup(String name)` 的实质逻辑在 `171-173` 行：

```java
// 归档 2.14.1 JndiManager.java:171-173（注释为中文补写，非上游原文）
public <T> T lookup(final String name) throws NamingException {
    return (T) this.context.lookup(name);
}
```

- 方法把名字直接交给 `javax.naming.Context.lookup`，没有 URI 解析后的 scheme 检查、主机成员匹配或返回属性检查。
- 上游 `JndiLookup.lookup`（`../上游原文/logging-log4j2/2.14.1/JndiLookup.java:50-61`）先判空，`54` 行调用 `convertJndiName`，`55` 行取默认 `JndiManager`，`56` 行调用其 `lookup` 并把结果转为字符串；捕获 `NamingException` 后记录告警并返回 `null`（`57-60` 行）。
- `convertJndiName`（同文件 `70-75` 行）只在名字不含 `:` 且不带 `java:comp/env/` 前缀时补容器前缀；带 scheme 的 `ldap://...` 原样传给 JNDI。
- 失败现象在这一层主要是 `NamingException` 被捕获并告警；告警落到哪个 appender、是否被上层 `Interpolator` 再次处理，归档片段没有完整初始化代码，不能仅凭静态文件确定。

## 2. 2.15.0：白名单字段、永久项与 lookup 分支

### 2.1 三组白名单与永久允许项

2.15.0 在 `JndiManager` 中引入三组列表字段（`52-54` 行）：`allowedLdapHosts`、`allowedLdapClasses`、`allowedJndiProtocols`。

- 永久项在 `61-65` 行加入：LDAP 主机永久项来自 `NetUtils.getLocalIps()` 的返回值；协议永久项为 `java`、`ldap`、`ldaps`；类永久项是 `Boolean`、`Byte`、`Character`、`Double`、`Float`、`Integer`、`Long`、`Short`、`String` 等基础类型名。
- 工厂在 `264-281` 行把永久项与管理器数据属性合并，`283-294` 行的 `addAll` 还会读取 `log4j2.allowedLdapHosts`、`log4j2.allowedLdapClasses`、`log4j2.allowedJndiProtocols` 等系统属性/配置输入。
- 列表是精确成员匹配，不是“关闭 LDAP”：默认永久主机与本机 IP 相关，协议仍包含 `ldap`/`ldaps`，类列表只限制序列化/引用相关的允许类。`NetUtils.getLocalIps()` 的具体取值、配置覆盖优先级和 URI 主机归一化未在本专题运行核对。

### 2.2 lookup 的分支顺序（209-258 行）

2.15.0 的 `lookup(name)` 不再直接转发，而是按以下顺序提前返回：

1. `211` 行 `new URI(name)`；`212` 行只在 scheme 非空时检查。scheme 转小写后不在 `allowedProtocols` 中，`214` 行记录 `Log4j JNDI does not allow protocol {}`，`215` 行返回 `null`。
2. 当 scheme 为 `ldap` 或 `ldaps`（`217` 行）时，若主机不在 `allowedHosts`，`219` 行记录 `Attempt to access ldap server not in allowed list`，`220` 行返回 `null`。协议为 `java` 或其他已允许 scheme 时不走 LDAP 主机分支。
3. 主机检查通过后，`222` 行调用 `getAttributes(name)`。若返回属性非空，`235-245` 行要求存在 `javaSerializedData` 时必须同时有 `javaClassName`，且类名在 `allowedClasses` 中；`246-250` 行对 `javaReferenceAddress` 或 `javaFactory` 等引用/工厂属性直接拒绝；相关告警分别在 `239`、`243`、`248` 行。
4. `new URI(name)` 抛出 `URISyntaxException` 时，`254-256` 行记录 `Invalid JNDI URI - {}` 并返回 `null`；所有检查通过后，`258` 行才执行 `context.lookup(name)`。

关键告警字符串与分支对应如下：

| 告警/现象 | 2.15.0 行号 | 触发条件 | 返回 |
| --- | --- | --- | --- |
| `Log4j JNDI does not allow protocol {}` | `211-216` | scheme 不在允许协议集合 | `null` |
| `Attempt to access ldap server not in allowed list` | `217-221` | `ldap`/`ldaps` 主机不在精确允许列表 | `null` |
| 反序列化/引用类不允许相关告警 | `222-250` | LDAP 属性含受限 `javaSerializedData`、`javaClassName`、`javaReferenceAddress`、`javaFactory` | `null` 或拒绝分支 |
| `Invalid JNDI URI - {name}` | `254-257` | URI 语法不合法 | `null` |
| 实际 JNDI 查找 | `258` | 协议、主机、属性、URI 均通过 | `context.lookup(name)` |

## 3. 对照结论与检测意义

| 维度 | 2.14.1 | 2.15.0 |
| --- | --- | --- |
| 上下文创建 | 工厂直接 `new InitialContext(data)`，无白名单 | 仍创建上下文，但 lookup 前增加协议/主机/属性检查 |
| lookup 主体 | `context.lookup(name)` 直接转发 | URI、协议、LDAP 主机、序列化/引用属性任一不合规即告警并返回 `null` |
| 消息开关 | `%m` 默认启用查找；`nolookups`/`formatMsgNoLookups` 只覆盖检查 `noLookups` 的分支 | 默认消息查找关闭；显式 `%m{lookups}` 重新启用替换，但仍受 JNDI 白名单约束 |
| 失败可见性 | `NamingException` 告警；无白名单拒绝告警 | 协议、主机、类、引用、URI 各有独立告警文本，不能笼统写成“加载失败” |

检测映射应把“默认不查找”“白名单拦截”“上下文为空”“构造器拒绝”分开：2.15.0 默认消息转换器不调用替换，直接套 2.14.1 的 payload 得到阴性时，不能误判为白名单拦截；需要先验证默认阴性，再单独加 `{lookups}` 观察白名单告警。完整观测点、Sigma/YARA/Suricata 方向与隔离实验设计见 [../检测映射.md](../检测映射.md)，版本差异总表见 [../机制与源码拆解.md](../机制与源码拆解.md) 第 3 节。

## 4. 已知未知

- 未运行 Log4j2 或 LDAP 服务，告警实际写入的 appender、日志格式与异常堆栈位置需在固定版本隔离环境确认。
- `NetUtils.getLocalIps()` 的枚举范围、`log4j2.allowed*` 属性与永久项的合并/覆盖优先级、URI 主机归一化和大小写处理未实测。
- 2.16.0 的 `JndiManager` 默认不创建上下文、2.17.1 的子开关与 `java` scheme 收窄不在本注释逐行范围内；相关结论以机制文档第 3.2、3.3 节和对应归档文件为准。

## 出处与许可

上游代码为 Apache Log4j2 固定标签提交，Apache-2.0；本中文注释为项目原创，采用 MIT。引用行号与代码片段仅用于离线源码阅读，未运行目标或发起网络请求。固定提交、校验值与选取范围见 [../上游原文/README.md](../上游原文/README.md) 与 [../上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。