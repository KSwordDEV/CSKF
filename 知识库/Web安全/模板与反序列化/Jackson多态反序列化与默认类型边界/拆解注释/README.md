# 拆解注释说明

本目录是专题 [Jackson 多态反序列化与默认类型边界](../README.md) 的五篇逐段注释，对应[机制与源码拆解](../机制与源码拆解.md)的源码证据。所有节选均从固定提交 `b9f9caa8a70a604667a27472725bf513471400f6` 的归档文件按行号直接抽取；文档以静态阅读方式整理，当前环境未安装 Java、Maven 或 jackson-databind，未执行上游构建、测试或任何载荷，也未实测运行时行为。

## 篇目与节选统计

五篇共节选 125 处，覆盖 49 个不同归档文件；每篇 15～28 处，均不超过上限。

| 注释文档 | 节选数 | 覆盖文件数 | 行号范围 | 字节 | 行数 |
| --- | ---: | ---: | --- | ---: | ---: |
| [01-默认类型启用与解析入口注释.md](01-默认类型启用与解析入口注释.md) | 22 | 5 | L11–L1852 | 22,112 | 504 |
| [02-类型校验与类型ID解析注释.md](02-类型校验与类型ID解析注释.md) | 28 | 13 | L9–L687 | 47,707 | 987 |
| [03-对象反序列化与属性注入注释.md](03-对象反序列化与属性注入注释.md) | 28 | 11 | L112–L2013 | 61,897 | 1,323 |
| [04-对象映射器与转换更新边界注释.md](04-对象映射器与转换更新边界注释.md) | 20 | 5 | L68–L2705 | 23,290 | 533 |
| [05-注解内省与原生反序列化边界注释.md](05-注解内省与原生反序列化边界注释.md) | 27 | 15 | L20–L1117 | 30,896 | 712 |
| 合计 | 125 | 49 | — | 185,902 | 4,059 |

## 各篇覆盖内容与主文对应

- [01-默认类型启用与解析入口注释.md](01-默认类型启用与解析入口注释.md)：对应主文“默认类型边界”“DefaultTypeResolverBuilder 与类型解析入口”两章。覆盖 `MapperBuilder`、`DefaultTyping`、`DefaultTypeResolverBuilder`、`BaseSettings` 与 `TypeResolverProvider`：默认关闭、显式开启方法、策略枚举、`useForType` 分支、配置不可变替换、`Id.NONE` 阻断与 `EXTERNAL_PROPERTY` 降级。
- [02-类型校验与类型ID解析注释.md](02-类型校验与类型ID解析注释.md)：对应主文“PolymorphicTypeValidator 调用顺序与判定语义”“默认校验器、黑名单与 3.x 策略收紧”“BasicPolymorphicTypeValidator”“类型 ID 解析器家族”与“多态反序列化器的五种形态”。覆盖校验器契约、默认限制校验器、包私有全放行校验器、废弃黑名单、通用 PTV 构建器、`StdTypeResolverBuilder`、`ClassNameIdResolver`、`MinimalClassNameIdResolver`、`TypeNameIdResolver`、`TypeDeserializerBase`、`AsPropertyTypeDeserializer`、`AsDeductionTypeDeserializer` 与 `DatabindContext` 的子类型校验。
- [03-对象反序列化与属性注入注释.md](03-对象反序列化与属性注入注释.md)：对应主文“BeanDeserializer 属性绑定、setter 与注入”“JsonCreator、属性驱动创建与 creator 冲突裁决”“DeserializerCache”三章。覆盖 Bean 反序列化工厂与构建器、抽象类型回退、属性遍历与更新路径、vanilla 路径、属性驱动 creator、非标准创建、委托创建、属性写入、方法句柄、creator 选择与缓存策略。
- [04-对象映射器与转换更新边界注释.md](04-对象映射器与转换更新边界注释.md)：对应主文“DeserializerCache 与根值/更新路径”一章。覆盖 `ObjectMapper` 的 `readValue`、`convertValue`、`updateValue`、Java 序列化代理方法，`ObjectReader` 的根反序列化器查找与绑定流程，`DeserializationContext` 的根值组装，`DeserializationContextExt` 的根名解包，以及 `TypeWrappedDeserializer` 的委托边界。
- [05-注解内省与原生反序列化边界注释.md](05-注解内省与原生反序列化边界注释.md)：对应主文“JsonTypeInfo 注解内省与子类型注册”“ObjectInputStream：Java 原生反序列化与 Jackson JSON 反序列化的边界”“3.3.1 变更记录与测试文本证据”三章。覆盖 `JacksonAnnotationIntrospector` 的多态注解读取、`NodeSerialization` 与 `PrivateMaxEntriesMap` 的 JDK 反序列化防护、测试辅助中的 `ObjectInputStream`、以及 6496/6563、基础 PTV、严格类型、外部属性容器、Record、错误 token、类型 ID 缓存与推导默认解析器等测试文本。

覆盖文件清单（按字母序，共 49 个）：

- `src/main/java/tools/jackson/databind/DatabindContext.java`
- `src/main/java/tools/jackson/databind/DefaultTyping.java`
- `src/main/java/tools/jackson/databind/DeserializationContext.java`
- `src/main/java/tools/jackson/databind/ObjectMapper.java`
- `src/main/java/tools/jackson/databind/ObjectReader.java`
- `src/main/java/tools/jackson/databind/cfg/BaseSettings.java`
- `src/main/java/tools/jackson/databind/cfg/MapperBuilder.java`
- `src/main/java/tools/jackson/databind/deser/AbstractDeserializer.java`
- `src/main/java/tools/jackson/databind/deser/BasicDeserializerFactory.java`
- `src/main/java/tools/jackson/databind/deser/BeanDeserializerBuilder.java`
- `src/main/java/tools/jackson/databind/deser/BeanDeserializerFactory.java`
- `src/main/java/tools/jackson/databind/deser/CreatorProperty.java`
- `src/main/java/tools/jackson/databind/deser/DeserializationContextExt.java`
- `src/main/java/tools/jackson/databind/deser/DeserializerCache.java`
- `src/main/java/tools/jackson/databind/deser/bean/BeanDeserializer.java`
- `src/main/java/tools/jackson/databind/deser/bean/BeanDeserializerBase.java`
- `src/main/java/tools/jackson/databind/deser/bean/CreatorCollector.java`
- `src/main/java/tools/jackson/databind/deser/bean/PropertyBasedCreator.java`
- `src/main/java/tools/jackson/databind/deser/impl/MethodProperty.java`
- `src/main/java/tools/jackson/databind/deser/impl/TypeWrappedDeserializer.java`
- `src/main/java/tools/jackson/databind/introspect/JacksonAnnotationIntrospector.java`
- `src/main/java/tools/jackson/databind/jsontype/BasicPolymorphicTypeValidator.java`
- `src/main/java/tools/jackson/databind/jsontype/DefaultBaseTypeLimitingValidator.java`
- `src/main/java/tools/jackson/databind/jsontype/PolymorphicTypeValidator.java`
- `src/main/java/tools/jackson/databind/jsontype/TypeResolverProvider.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/AsDeductionTypeDeserializer.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/AsPropertyTypeDeserializer.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/ClassNameIdResolver.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/DefaultTypeResolverBuilder.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/LaissezFaireSubTypeValidator.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/MinimalClassNameIdResolver.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/StdTypeResolverBuilder.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/SubTypeValidator.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/TypeDeserializerBase.java`
- `src/main/java/tools/jackson/databind/jsontype/impl/TypeNameIdResolver.java`
- `src/main/java/tools/jackson/databind/node/NodeSerialization.java`
- `src/main/java/tools/jackson/databind/util/internal/PrivateMaxEntriesMap.java`
- `src/test/java/tools/jackson/databind/interop/ExceptionJDKSerializable1195Test.java`
- `src/test/java/tools/jackson/databind/jsontype/PolymorphicErrorToken6091Test.java`
- `src/test/java/tools/jackson/databind/jsontype/StrictJsonTypeInfoHandling3853Test.java`
- `src/test/java/tools/jackson/databind/jsontype/deftyping/DefaultTypeResolver3505Test.java`
- `src/test/java/tools/jackson/databind/jsontype/deftyping/TestDefaultForRecords.java`
- `src/test/java/tools/jackson/databind/jsontype/ext/ExternalTypeIdOnContainer1127Test.java`
- `src/test/java/tools/jackson/databind/jsontype/impl/TypeIdCacheGrowthTest.java`
- `src/test/java/tools/jackson/databind/jsontype/vld/BasicPTVTest.java`
- `src/test/java/tools/jackson/databind/jsontype/vld/DeductionNoTypeIdFromInput6563Test.java`
- `src/test/java/tools/jackson/databind/jsontype/vld/ResolvedContentTypeValidation6496Test.java`
- `src/test/java/tools/jackson/databind/jsontype/vld/ValidatePolymBaseTypeTest.java`
- `src/test/java/tools/jackson/databind/testutil/JacksonTestUtilBase.java`

## 复验方法

1. 先在 `上游原文/` 下按 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验 90 个归档文件，确认归档字节未变。`SHA256SUMS.txt` 自身共 90 行、14,446 字节，其 SHA-256 为 `b6eb65d12edc1b5db4da695b0cd4100c9ad66a9b8d1fe9a96f016a95abe5e80e`。
2. 对每篇注释，用正则 `^原文件 ` + 反引号路径 + 反引号 + ` L(\d+)-(\d+)：$` 提取标记，确认标记数与篇首“节选 N 处”一致，且每篇在 15～28 处之间。
3. 取标记中的路径与起止行，从 `上游原文/jackson-databind-3.3.1/<路径>` 读取文件；按 1-based 闭区间取行（仅去除行尾回退符）与标记下一行开始、长度大于节选内最长连续反引号串的代码围栏内容逐行比较，应完全相等。
4. 确认标记行与代码围栏之间没有空行，代码围栏之后存在空行与中文讲解；同时扫描全部自写 Markdown 的 UTF-8 无 BOM、LF、末尾换行、禁用字面量与不可见字符，结果应为 0 命中。
5. 本页引用的 `SHA256SUMS.txt` 自身哈希来自独立复算；本次构建自检已按上述步骤验证五篇共 125 处节选、49 个覆盖文件全部一致。

## 相关链接

- [专题 README](../README.md)
- [机制与源码拆解](../机制与源码拆解.md)
- [检测映射](../检测映射.md)
- [上游原文说明](../上游原文/README.md)
- [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)

<!-- kb-navigation:start -->

- [01-默认类型启用与解析入口注释.md](01-默认类型启用与解析入口注释.md)
- [02-类型校验与类型ID解析注释.md](02-类型校验与类型ID解析注释.md)
- [03-对象反序列化与属性注入注释.md](03-对象反序列化与属性注入注释.md)
- [04-对象映射器与转换更新边界注释.md](04-对象映射器与转换更新边界注释.md)
- [05-注解内省与原生反序列化边界注释.md](05-注解内省与原生反序列化边界注释.md)

<!-- kb-navigation:end -->
