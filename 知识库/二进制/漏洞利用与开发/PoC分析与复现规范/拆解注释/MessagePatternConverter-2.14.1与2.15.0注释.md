# 逐段注释：MessagePatternConverter 2.14.1 与 2.15.0

注释对象为 Log4j2 `log4j-core` 中处理 `%m`/`%msg` 的 `org.apache.logging.log4j.core.pattern.MessagePatternConverter`。行号来自归档原始文件，未编译或运行。

| 版本 | 归档文件 | 固定提交 | 上游路径 | 行数 |
| --- | --- | --- | --- | --- |
| 2.14.1 | [../上游原文/logging-log4j2/2.14.1/MessagePatternConverter.java](../上游原文/logging-log4j2/2.14.1/MessagePatternConverter.java) | `rel/2.14.1` -> `be881e503e14b267fb8a8f94b6d15eddba7ed8c4` | `log4j-core/src/main/java/org/apache/logging/log4j/core/pattern/MessagePatternConverter.java` | 156 |
| 2.15.0 | [../上游原文/logging-log4j2/2.15.0/MessagePatternConverter.java](../上游原文/logging-log4j2/2.15.0/MessagePatternConverter.java) | `rel/2.15.0` -> `c30a1398a6697fb832c650870c44284d0052103e` | 同上 | 212 |

许可：Apache-2.0，许可见 `../上游原文/logging-log4j2/LICENSE.txt`。本注释只做静态阅读；`${jndi:...}` 是否求值还取决于日志配置、消息类型、JNDI 开关与出站条件。

## 1. 2.14.1：noLookups 选项与两个 format 分支

### 1.1 构造器与默认值（55-62 行）

- 构造器读取 pattern 选项；`59` 行查找 `nolookups` 选项，`60` 行计算：

```java
// 归档 2.14.1 MessagePatternConverter.java:59-60（中文为补写注释）
// noLookupsIdx >= 0 表示 pattern 中显式带了 nolookups；
// FORMAT_MESSAGES_PATTERN_DISABLE_LOOKUPS 对应全局 formatMsgNoLookups 开关。
noLookups = Constants.FORMAT_MESSAGES_PATTERN_DISABLE_LOOKUPS || noLookupsIdx >= 0;
```

- 默认配置下 `FORMAT_MESSAGES_PATTERN_DISABLE_LOOKUPS` 为 false 且没有 `nolookups` 选项，因此 `noLookups` 为 false，消息查找处于启用状态。
- `%m{nolookups}` 是单条 pattern 的转换器选项；`log4j2.formatMsgNoLookups` 是全局属性。二者作用在消息转换层，并不是把整个 JNDI 实现或 `JndiManager` 关掉。

### 1.2 StringBuilderFormattable 分支（112-135 行）

`format` 在 `112-155` 行区分消息形态。第一种是 `msg instanceof StringBuilderFormattable`（`114` 行）：

1. `114-124` 行先把消息格式化到工作缓冲。
2. `127-135` 行在 `config != null && !noLookups` 时扫描缓冲中相邻的 `$` 与 `{`；找到查找起始位置后，取出从该位置到末尾的子串。
3. `132` 行调用 `config.getStrSubstitutor().replace(event, value)`，把文本交给 `StrSubstitutor` 做变量替换；`${jndi:ldap://...}`、嵌套 `${:-...}` 与 `${lower:...}` 都在这一阶段被解析。

这个分支明确检查 `!noLookups`：设置 `%m{nolookups}` 或全局禁用属性后，该分支不会进入替换扫描。

### 1.3 普通 Message 分支（141-153 行）

第二种是普通 `Message` 形态（`141-153` 行）：得到格式化结果 `result` 后，`149-150` 行按 `config != null && result.contains("${")` 决定是否调用 `replace`。

- 归档代码中该条件没有引用 `noLookups` 字段；也就是说，仅凭设置 `formatMsgNoLookups` 或 `%m{nolookups}`，不能从这份源码推断所有消息形态都关闭替换。
- 该分支是否可达、哪些 Log4j2 `Message` 实现走普通分支而非 `StringBuilderFormattable`，属于静态推导；本专题未运行不同消息实现或应用框架来验证实际路径。写检测与缓解结论时必须把消息类型和配置一起记录。

下游替换链可概括为：`MessagePatternConverter` 调用 `StrSubstitutor.replace` -> `StrSubstitutor.substitute` 处理 `${`、嵌套与 `:-` 默认值 -> `Interpolator.lookup` 按前缀取 `jndi` 查找器 -> `JndiLookup`/`JndiManager` 进入 JNDI。`StrSubstitutor` 与 `Interpolator` 的行号细节见 [../机制与源码拆解.md](../机制与源码拆解.md) 第 2.3、2.4 节。

## 2. 2.15.0：默认不替换，显式 lookups 才包一层

### 2.1 转换器拆分与选项（49-115 行）

2.15.0 把 `%m` 的实现拆成三个内部转换器（`88-102` 行）：无选项的简单转换器、有格式选项的格式化转换器，以及需要查找时才包装的 `LookupMessagePatternConverter`。

- `loadLookups`（`49-58` 行）只有在选项中找到 `lookups` 时才返回 true；`withoutLookupOptions`（`104-115` 行）会从选项中移除 `lookups` 与 `nolookups`，用于把查找开关与普通格式选项分开。
- `newInstance` 先在 `92-94` 行构造普通转换器；仅当 `lookups && config != null` 时，才在 `95-97` 行用 `LookupMessagePatternConverter` 包装。
- 基类 `format`（`117-120` 行）故意抛出 `UnsupportedOperationException`，提示实际实例是三个内部子类之一；阅读堆栈时看到基类方法不应误认为存在一条可直接替换的默认实现。

### 2.2 LookupMessagePatternConverter.format（181-188 行）

包装转换器的 `format` 先在 `181-182` 行调用被包装转换器得到结果，再从结果中查找 `${`；找到后在 `183-187` 行调用 `replaceIn` 执行替换。

- 因此 2.15.0 默认不对消息做查找替换；只有显式 `%m{lookups}` 且存在配置时，才重新启用这层包装。
- `nolookups` 仍被识别并从选项中移除（`104-115` 行），主要用于兼容旧写法；它不是重新打开查找的开关。
- 显式 `{lookups}` 只恢复消息替换层，不绕过 `JndiManager` 的协议、主机、类与属性白名单；JNDI 侧行为见 [JndiManager 注释](JndiManager-2.14.1与2.15.0注释.md)。

## 3. 版本对照与复现/检测含义

| 维度 | 2.14.1 | 2.15.0 |
| --- | --- | --- |
| 默认 `%m` 行为 | 启用消息查找，扫描 `${` 并替换 | 默认不包装查找转换器，不做消息替换 |
| 关闭/开启选项 | `nolookups` 与 `formatMsgNoLookups` 令 `noLookups` 为真，但普通 Message 分支未检查该字段 | `lookups` 显式启用；`nolookups` 被识别并从选项移除 |
| 替换后 JNDI | 无白名单，直接 `Context.lookup` | 消息层启用后仍受 `JndiManager` 白名单约束 |
| 阴性实验解释 | 需确认消息类型、配置与出站条件 | 默认配置无回调可能是“未查找”，不能与“白名单拦截”混为一组 |

隔离复现应先验证 2.14.1 默认入口，再单独验证 `%m{nolookups}`/`formatMsgNoLookups`；对 2.15.0 先记录默认阴性，再显式加 `{lookups}` 观察白名单告警。一次只变一个变量，预期现象与失败分支见 [../机制与源码拆解.md](../机制与源码拆解.md) 第 1.4、3.1、5.2 节，检测字段与日志方向见 [../检测映射.md](../检测映射.md)。

## 4. 已知未知

- 2.14.1 普通 `Message` 分支不检查 `noLookups` 是归档源码中的静态观察；实际 `Message` 实现、应用日志调用、序列化/异步日志与配置交互未运行验证。
- 2.16.0 的 `MessagePatternConverter` 未归档；不能用 2.15.0 或 2.17.1 的相似结构直接替代 2.16.0 结论。
- 选项字符串、系统属性与 Log4j2 配置文件的覆盖优先级需在固定版本隔离环境中核对；本文件不声称已实测任何规则或修复有效性。

## 出处与许可

上游代码为 Apache Log4j2 固定标签提交，Apache-2.0；本中文注释为项目原创，采用 MIT。引用行号与代码片段仅用于离线源码阅读。固定提交、校验值、选取文件与排除范围见 [../上游原文/README.md](../上游原文/README.md) 与 [../上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。