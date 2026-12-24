# 上游原文说明：jackson-databind 3.3.1

本目录是专题 [Jackson 多态反序列化与默认类型边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `FasterXML/jackson-databind` 标签 `jackson-databind-3.3.1`（标签对象 `799798634c1eafe05c9bc0ea057840c357f29177`，解引用提交 `b9f9caa8a70a604667a27472725bf513471400f6`）的 90 个选定文件，按仓库相对路径原样保存在 `jackson-databind-3.3.1/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 Java、Maven、jackson-databind 或任何测试，未执行任何载荷，未实测。

## 固定版本与许可

- 上游：<https://github.com/FasterXML/jackson-databind>，标签 `jackson-databind-3.3.1`，标签对象 `799798634c1eafe05c9bc0ea057840c357f29177`，解引用提交 `b9f9caa8a70a604667a27472725bf513471400f6`，提交时间 `2026-12-13T15:33:26-08:00`，提交作者与提交者均为 `Tatu Saloranta <tatu.saloranta@iki.fi>`，提交消息 `[maven-release-plugin] prepare release jackson-databind-3.3.1`。取得克隆的 `git rev-parse HEAD` 为 `b9f9caa8a70a604667a27472725bf513471400f6`，`git rev-parse "jackson-databind-3.3.1^{}"` 返回同一提交；标签对象内容说明 `object b9f9caa8a70a604667a27472725bf513471400f6`、`type commit`、`tag jackson-databind-3.3.1`、`tagger Tatu Saloranta <tatu.saloranta@iki.fi> 1797204808 -0800` 与消息 `[maven-release-plugin] copy for tag jackson-databind-3.3.1`。

- 根目录许可：Apache License Version 2.0。归档随附 `jackson-databind-3.3.1/LICENSE`（11,358 字节、202 行，包含 Apache License 2.0 全文条款）；所选源文件、发布说明、测试与构建元数据未改动任何字符。

- 归档同时保留 `jackson-databind-3.3.1/README.md`、`SECURITY.md`、`pom.xml` 与 `release-notes/VERSION`，用于核对项目定位、安全报告入口、依赖与构建元数据，以及 3.3.1 与 3.3.0 的变更记录。

- 上游代码、发布说明与元数据保持原样；本专题补写的 11 个 Markdown 文档另页保存，不改动上游文件。上游 Apache-2.0 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Jackson多态反序列化与默认类型边界.md)。

## 选取与排除

- 选取原则：围绕“默认类型配置 → 注解内省与子类型注册 → 类型校验器 → 类型 ID 解析器 → 多态反序列化器 → Bean 属性绑定与 creator → 根值读取、转换与更新边界 → Java 原生反序列化边界对比 → 3.3.1 变更记录与回归测试”这条主线，选取直接参与上述机制的主源码、发布说明、许可、构建元数据与测试源码，共 90 个文件（专题归档规模上限），全部小于 5 MB。

- 已选并归档（90 个，分组如下）：
- 项目元数据与许可（5 个，133,268 字节、2,949 行）
- 多态类型与校验器主源码（23 个，215,896 字节、5,149 行）
- 核心绑定与默认类型配置源码（32 个，1,167,420 字节、29,081 行）
- 专项测试与测试支撑源码（30 个，276,685 字节、7,548 行）。

- 未选、仅登记未复制：固定提交树共 1,513 个文件，未选 1,423 个、12,642,307 字节。按顶层目录聚合：根目录文件 9 个 / 40,880 字节；`.github` 15 个 / 29,147 字节；`.mvn` 2 个 / 208 字节；`attic` 2 个 / 1,853 字节；`docs` 35 个 / 20,655 字节（含 javadoc 静态页）；`release-notes` 其余 3 个 / 285,665 字节（`CREDITS`、`VERSION-2.x`、`CREDITS-2.x`）；`src` 其余 1,357 个 / 12,263,899 字节（其余主源码、资源与绝大多数测试）。未选原因详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Jackson多态反序列化与默认类型边界.md)。

- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置改变原始字节；归档后逐文件计算 SHA-256 并与固定提交对象比对一致；90 个文件全部无 CR、全部小于 5 MB。

## 分组体量

共 4 个分组、90 个文件、1,793,269 字节、44,727 行；单文件最大为 `src/main/java/tools/jackson/databind/ObjectMapper.java`（118,463 字节，2,905 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 项目元数据与许可 | 5 | 133,268 | 2,949 |
| 多态类型与校验器主源码 | 23 | 215,896 | 5,149 |
| 核心绑定与默认类型配置源码 | 32 | 1,167,420 | 29,081 |
| 专项测试与测试支撑源码 | 30 | 276,685 | 7,548 |
| 合计 | 90 | 1,793,269 | 44,727 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>jackson-databind-3.3.1/<相对路径>`，按路径码点排序；它列出 `jackson-databind-3.3.1/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。

- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行、末尾换行，共 14,446 字节，其 SHA-256 为 `b6eb65d12edc1b5db4da695b0cd4100c9ad66a9b8d1fe9a96f016a95abe5e80e`（校验清单自身时请单独复算，不要把该值写入清单本身）。首行为 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30  jackson-databind-3.3.1/LICENSE`，末行为 `1421dc1092e1a6b8cce75ea4793a877a6a9c873b6acb1f4aff1ca285135084bd  jackson-databind-3.3.1/src/test/java/tools/jackson/databind/testutil/NoCheckSubTypeValidator.java`。

- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Java、Maven 或 jackson-databind。

- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；临时浅克隆、草稿与构建/自检脚本位于仓库外工作目录，不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `jackson-databind-3.3.1/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 项目元数据与许可（5 个）

- `jackson-databind-3.3.1/LICENSE` — 11,358 字节 / 202 行
- `jackson-databind-3.3.1/README.md` — 29,319 字节 / 717 行
- `jackson-databind-3.3.1/SECURITY.md` — 986 字节 / 21 行
- `jackson-databind-3.3.1/pom.xml` — 20,125 字节 / 473 行
- `jackson-databind-3.3.1/release-notes/VERSION` — 71,480 字节 / 1,536 行

### 多态类型与校验器主源码（23 个）

- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/BasicPolymorphicTypeValidator.java` — 28,829 字节 / 688 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/DefaultBaseTypeLimitingValidator.java` — 5,668 字节 / 138 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/PolymorphicTypeValidator.java` — 12,107 字节 / 242 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/TypeDeserializer.java` — 8,507 字节 / 222 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/TypeIdResolver.java` — 3,653 字节 / 94 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/TypeResolverBuilder.java` — 4,602 字节 / 120 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/TypeResolverProvider.java` — 17,237 字节 / 355 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/ApprovedBaseTypeValidator.java` — 1,930 字节 / 57 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/AsArrayTypeDeserializer.java` — 7,990 字节 / 194 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/AsDeductionTypeDeserializer.java` — 10,173 字节 / 228 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/AsExternalTypeDeserializer.java` — 1,656 字节 / 47 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/AsPropertyTypeDeserializer.java` — 10,094 字节 / 229 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/AsWrapperTypeDeserializer.java` — 4,886 字节 / 123 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/ClassNameIdResolver.java` — 6,832 字节 / 159 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/DefaultTypeResolverBuilder.java` — 7,048 字节 / 190 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/LaissezFaireSubTypeValidator.java` — 1,493 字节 / 42 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/MinimalClassNameIdResolver.java` — 3,382 字节 / 98 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/SimpleNameIdResolver.java` — 8,035 字节 / 210 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/StdSubtypeResolver.java` — 13,279 字节 / 336 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/StdTypeResolverBuilder.java` — 20,179 字节 / 489 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/SubTypeValidator.java` — 15,314 字节 / 328 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/TypeDeserializerBase.java` — 14,756 字节 / 349 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/jsontype/impl/TypeNameIdResolver.java` — 8,246 字节 / 211 行

### 核心绑定与默认类型配置源码（32 个）

- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/ObjectMapper.java` — 118,463 字节 / 2,905 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/ObjectReader.java` — 83,787 字节 / 2,206 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/DeserializationContext.java` — 97,313 字节 / 2,370 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/DatabindContext.java` — 41,677 字节 / 943 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/DeserializationConfig.java` — 25,421 字节 / 696 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/DefaultTyping.java` — 1,956 字节 / 61 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/cfg/MapperBuilder.java` — 66,473 字节 / 1,872 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/cfg/MapperBuilderState.java` — 8,964 字节 / 242 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/cfg/MapperConfigBase.java` — 25,347 字节 / 759 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/cfg/BaseSettings.java` — 15,893 字节 / 426 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/DeserializationContextExt.java` — 16,686 字节 / 417 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/DeserializerCache.java` — 25,932 字节 / 608 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/BeanDeserializerFactory.java` — 58,186 字节 / 1,190 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/BeanDeserializerBuilder.java` — 23,917 字节 / 649 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/BasicDeserializerFactory.java` — 87,119 字节 / 1,887 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/AbstractDeserializer.java` — 13,399 字节 / 321 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/CreatorProperty.java` — 15,987 字节 / 404 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/SettableBeanProperty.java` — 30,647 字节 / 850 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/ValueInstantiator.java` — 23,974 字节 / 592 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/bean/BeanDeserializer.java` — 75,348 字节 / 1,709 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/bean/BeanDeserializerBase.java` — 100,441 字节 / 2,315 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/bean/CreatorCollector.java` — 14,217 字节 / 354 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/bean/PropertyBasedCreator.java` — 19,600 字节 / 508 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/impl/MethodProperty.java` — 8,604 字节 / 250 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/impl/TypeWrappedDeserializer.java` — 2,928 字节 / 93 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/deser/impl/ExternalTypeHandler.java` — 26,861 字节 / 619 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/introspect/JacksonAnnotationIntrospector.java` — 61,913 字节 / 1,580 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/introspect/BasicBeanDescription.java` — 22,621 字节 / 626 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/introspect/PotentialCreator.java` — 7,177 字节 / 235 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/exc/InvalidTypeIdException.java` — 1,490 字节 / 55 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/node/NodeSerialization.java` — 3,785 字节 / 108 行
- `jackson-databind-3.3.1/src/main/java/tools/jackson/databind/util/internal/PrivateMaxEntriesMap.java` — 41,294 字节 / 1,231 行

### 专项测试与测试支撑源码（30 个）

- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/testutil/NoCheckSubTypeValidator.java` — 1,051 字节 / 37 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/testutil/JacksonTestUtilBase.java` — 7,216 字节 / 218 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/interop/ExceptionJDKSerializable1195Test.java` — 3,048 字节 / 91 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/interop/TestExternalizable.java` — 7,096 字节 / 250 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/ResolvedContentTypeValidation6496Test.java` — 15,473 字节 / 317 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/DeductionNoTypeIdFromInput6563Test.java` — 3,791 字节 / 96 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/BasicPTVTest.java` — 15,343 字节 / 370 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/BasicPTVWithArraysTest.java` — 4,955 字节 / 126 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/BasicPTVArrayComponentBypassTest.java` — 10,384 字节 / 225 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/BasicPTVGenericParameterBypassTest.java` — 13,543 字节 / 293 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/ValidatePolymBaseTypeTest.java` — 5,075 字节 / 148 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/vld/ValidatePolymSubTypeTest.java` — 12,503 字节 / 360 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deftyping/DefaultTypeResolver3505Test.java` — 3,573 字节 / 86 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deftyping/TestDefaultForObject.java` — 23,823 字节 / 623 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deftyping/TestDefaultForRecords.java` — 2,979 字节 / 82 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deftyping/TestDefaultForScalars.java` — 6,888 字节 / 173 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deftyping/TestDefaultWithCreators.java` — 3,099 字节 / 107 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/TestTypedDeserialization.java` — 11,774 字节 / 365 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/TestSubtypes.java` — 13,335 字节 / 397 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/TestTypeNames.java` — 6,276 字节 / 208 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/StrictJsonTypeInfoHandling3853Test.java` — 10,171 字节 / 208 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/TestPolymorphicWithDefaultImpl.java` — 15,208 字节 / 443 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/PolymorphicErrorToken6091Test.java` — 2,791 字节 / 92 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/impl/TypeIdCacheGrowthTest.java` — 8,399 字节 / 203 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/ext/ExternalTypeIdTest.java` — 30,360 字节 / 899 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/ext/ExternalTypeIdOnContainer1127Test.java` — 5,132 字节 / 140 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deduct/BasicPolymorphicDeductionTest.java` — 11,761 字节 / 339 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/jsontype/deduct/SealedTypesWithPolymorphicDeductionTest.java` — 11,412 字节 / 329 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/convert/UpdateValueTest.java` — 3,464 字节 / 110 行
- `jackson-databind-3.3.1/src/test/java/tools/jackson/databind/convert/ConvertFromTokenBufferTest.java` — 6,762 字节 / 213 行

## 相关链接

- [专题 README](../README.md)
- [机制与源码拆解](../机制与源码拆解.md)
- [检测映射](../检测映射.md)
- [拆解注释索引](../拆解注释/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [来源说明](../../../../参考资料/来源说明/红队与对抗/Jackson多态反序列化与默认类型边界.md)

<!-- kb-navigation:start -->

- [jackson-databind-3.3.1/](jackson-databind-3.3.1/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
