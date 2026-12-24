# 上游原文说明：FreeMarker 2.3.35

本目录保存从 `apache/freemarker` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 FreeMarker、Java、Gradle 或其任何依赖，未运行任何解析、渲染、构建或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/apache/freemarker>
- 标签：`v2.3.35`（轻量标签，无独立 tag 对象；`git cat-file -t v2.3.35` 返回 `commit`）
- 标签指向提交：`53ca7ae87d536f8a5a6fea6cce74d73f3b549bac`（`git rev-parse v2.3.35`、`git rev-parse "v2.3.35^{}"` 与 `git rev-parse HEAD` 结果一致）
- 提交说明：该提交是合并提交；树对象 `627c131de224148704bfaa6195af9b1121dbe18c`；父提交 `364dd582ffbdb64c8c71d75550f8921df46fc533` 与 `9c3db2c6f1636a7774fa8f2e55261ec87930642b`
- 提交作者与提交者：`ddekany <ddekany@apache.org>`
- 作者时间与提交时间：`2026-08-23T21:48:12+02:00`
- 提交消息：`Merge remote-tracking branch 'origin/2.3-gae' into 2.3`
- 取得与归档日期：2026-12-22
- 许可：Apache License 2.0。根目录 `LICENSE` 为许可正文（218 行、12,033 字节）；`NOTICE` 为归属声明（5 行、171 字节，含 `Apache FreeMarker` 与 `Copyright 2015-2018 The Apache Software Foundation`）；`README.md`（261 行、12,526 字节）声明项目使用 Apache License 2.0 并含商标说明；`SECURITY.md`（48 行、2,895 字节）说明模板信任模型与受约束执行特性的安全回归范围。上游原文全部保留，未改动任何字符。

构建与版本元数据方面，需要特别说明：该标签没有根 `pom.xml`，仓库采用 Gradle 构建。归档保留了 `build.gradle.kts`（756 行、28,637 字节）、`settings.gradle.kts`（38 行、1,260 字节）、`gradle.properties`（46 行、2,266 字节）与 `freemarker-core/src/main/resource-templates/freemarker/version.properties`（96 行、3,622 字节）；后者含 `version=2.3.35`、`mavenVersion=2.3.35`、`versionForOSGi=2.3.35.stable`、`versionForMf=2.3.35` 与 `isGAECompliant=false`。`gradle.properties` 中可见 `freemarker.javaVersion=8`、`freemarker.javaVersionUsedFor.9=9`、`freemarker.javaVersionUsedFor.16=16`、`freemarker.javadoc.javaVersion=16`、`freemarker.test.javaVersion=16` 与 `freemarker.signMethod=none`。本目录只保留这些构建与版本文本，未安装、未执行 Gradle 或 Java。

固定提交下仓库共 1,349 个跟踪文件、9,575,913 字节、234,411 行（行数按 `splitlines()` 口径）。本目录归档其中 90 个文件，共 3,551,357 字节、80,265 行；其余 1,259 个路径仅登记统计未复制，范围见下一节。

## 选取与排除

选取原则是保留“模板解析 → 表达式求值与内建注册表 → 类解析与模板注入边界 → 对象包装/内省/成员访问策略 → 模板加载/名称格式/查找策略/缓存 → 自动转义与输出格式 → 测试文本/手册/安全模型与许可”链条上可直接引用的源码、资源、测试、手册与元数据；同一目录下体量很大的其余测试资源、模板夹具、Jython/Servlet 集成、构建辅助、发布打包与 CI 资产不复制，仅登记统计。本专题按 90 个文件上限精选，未复制整仓、未检出 Git 历史与其它分支。

未归档的 1,259 个路径合计 6,024,556 字节、154,146 行，其中：11 个文件含 CR 字节（合计 195,959 字节），分别是 `freemarker-core/src/main/misc/overloadedNumberRules/prices.ods`、`freemarker-jython25/src/test/resources/freemarker/test/templatesuite/expected/stringliteral.txt`、`freemarker-manual/src/main/docgen/en_US/docgen-originals/figures/model2sketch_with_alpha.png`、`freemarker-manual/src/main/docgen/en_US/docgen-originals/figures/overview.odg`、`freemarker-manual/src/main/docgen/en_US/docgen-originals/figures/tree_with_alpha.png`、`freemarker-manual/src/main/docgen/en_US/favicon.png`、`freemarker-manual/src/main/docgen/en_US/figures/model2sketch.png`、`freemarker-manual/src/main/docgen/en_US/figures/overview.png`、`freemarker-manual/src/main/docgen/en_US/figures/tree.png`、`freemarker-manual/src/main/docgen/en_US/logo.png` 与 `gradle/wrapper/gradle-wrapper.jar`；5 个仅含 LF 但非 UTF-8 或含 NUL 字节的文件（合计 5,426 字节），分别是 `freemarker-core/src/test/resources/freemarker/core/encodingOverride-ISO-8859-1.ftl`、`freemarker-jython25/src/test/resources/freemarker/test/templatesuite/expected/output-encoding2.txt`、`freemarker-jython25/src/test/resources/freemarker/test/templatesuite/templates/charset-in-header.ftl`、`freemarker-jython25/src/test/resources/freemarker/test/templatesuite/templates/charset-in-header_inc1.ftl` 与 `freemarker-jython25/src/test/resources/freemarker/test/templatesuite/templates/charset-in-header_inc2.ftl`；其余 1,243 个路径按主题相关性、重复资源与体积原因未选。

未选路径的顶层分布为：`freemarker-core` 751 个、`freemarker-jython25` 255 个、`freemarker-javax-servlet` 107 个、`freemarker-test-utils` 68 个、`freemarker-jython20` 16 个、`buildSrc` 14 个、`freemarker-manual` 13 个、`src` 8 个、根目录 7 个、`freemarker-test-graalvm-native` 7 个、`freemarker-core16` 5 个、`freemarker-core9` 3 个、`gradle` 3 个、`.github` 1 个、`freemarker-jython22` 1 个。根目录未选的 7 个文件为 `.asf.yaml`、`.gitattributes`、`.gitignore`、`AGENTS.md`、`gradlew`、`gradlew.bat` 与 `rat-excludes`。未归档源码中还包括 `Environment`、`Evaluate`、`TemplateExceptionHandler`、`AttemptExceptionReporter`、`StringUtil`、`_ObjectBuilderSettingEvaluator`、`ClassUtil` 与 `UndefinedOutputFormat` 等辅助类，因此涉及这些类的运行期细节只能依据已归档调用点、手册与测试文本描述，不能从归档文本逐行核对。`SECURITY.md` 提及的 `?eval` 行为、Jython/Servlet 集成、GraalVM Native 适配、其余测试与手册文件也未逐项核对；具体缺口在 [机制与源码拆解](../机制与源码拆解.md) 第 14、16 章与[来源说明](../../../../参考资料/来源说明/红队与对抗/FreeMarker模板渲染与沙箱边界.md) 中说明。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |

| 根目录、构建与版本元数据 | 10 | 66568 | 1543 |
| 解析器、AST、求值与类解析安全 | 27 | 833673 | 19415 |
| 对象包装、内省与成员访问策略 | 20 | 314410 | 6728 |
| 自动转义、输出格式与字符集边界 | 8 | 33479 | 894 |
| 模板加载、缓存与名称边界 | 16 | 161588 | 3913 |
| 测试文本与手册证据 | 9 | 2141639 | 47772 |
| 合计 | 90 | 3551357 | 80265 |

六个分组合计 90 个文件、3,551,357 字节、80,265 行；单文件最大为 `book.xml`（2,046,382 字节、45,487 行），其次为 `Configuration.java`（197,905 字节、3,851 行）、`Configurable.java`（174,958 字节、3,414 行）与 `FTL.jj`（155,113 字节、4,853 行），全部小于 5 MB。归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件（工作区检出因 `core.autocrlf=true` 会转换成 CRLF）。全部 90 个文件无 CR、非空；其中 7 个文件上游本身不含末尾换行（`build.gradle.kts`、`settings.gradle.kts`、`BeansWrapperBuilder.java`、`ClassIntrospectorBuilder.java`、`ClassTemplateLoader.java`、`MruCacheStorage.java`、`SoftCacheStorage.java`），其余 83 个文件以 LF 结尾。归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、13,588 字节，自身 SHA-256 为 `7d4960970805526f7f94cb195eebb6b40cca8f139830a155f0ca6d7fba4a221d`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `freemarker-2.3.35/LICENSE`，按 Python 字符串 `sorted` 码点排序；首行为 `2c80896d4d2f346181138025b2f3c38d471e1c96fcb297ab9fe972d68d0a628b  freemarker-2.3.35/LICENSE`，末行为 `97e70abcb72ac9deaff8a2cd0d2475ec57a8152d0d5a3925726d8163cc4eb029  freemarker-2.3.35/settings.gradle.kts`。清单 UTF-8 无 BOM、LF 换行、末尾有换行；不包含 `上游原文/README.md` 与校验文件自身。写出后已用 Python `hashlib.sha256` 逐项复算，90 个文件全部一致（90/90）、0 个不匹配。校验时可在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较；校验清单自身时需单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `freemarker-2.3.35/`）、字节数与行数；行数按 `splitlines()` 口径统计，7 个不含末尾换行的文件按其行数正常计入。


### 根目录、构建与版本元数据（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 12033 | 218 |
| `NOTICE` | 171 | 5 |
| `README.md` | 12526 | 261 |
| `SECURITY.md` | 2895 | 48 |
| `RELEASE-NOTES` | 259 | 8 |
| `build.gradle.kts` | 28637 | 756 |
| `gradle.properties` | 2266 | 46 |
| `settings.gradle.kts` | 1260 | 38 |
| `osgi.bnd` | 2899 | 67 |
| `freemarker-core/src/main/resource-templates/freemarker/version.properties` | 3622 | 96 |


### 解析器、AST、求值与类解析安全（27 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` | 155113 | 4853 |
| `freemarker-core/src/main/java/freemarker/template/Template.java` | 47983 | 1090 |
| `freemarker-core/src/main/java/freemarker/core/ParserConfiguration.java` | 2612 | 92 |
| `freemarker-core/src/main/java/freemarker/core/TemplateObject.java` | 10123 | 262 |
| `freemarker-core/src/main/java/freemarker/core/TemplateElement.java` | 19070 | 539 |
| `freemarker-core/src/main/java/freemarker/core/Expression.java` | 10659 | 252 |
| `freemarker-core/src/main/java/freemarker/core/EvalUtil.java` | 30246 | 629 |
| `freemarker-core/src/main/java/freemarker/core/Interpolation.java` | 1635 | 48 |
| `freemarker-core/src/main/java/freemarker/core/TextBlock.java` | 14227 | 410 |
| `freemarker-core/src/main/java/freemarker/core/DollarVariable.java` | 5686 | 158 |
| `freemarker-core/src/main/java/freemarker/core/MixedContent.java` | 3140 | 118 |
| `freemarker-core/src/main/java/freemarker/core/BuiltIn.java` | 29674 | 563 |
| `freemarker-core/src/main/java/freemarker/core/UnifiedCall.java` | 13555 | 343 |
| `freemarker-core/src/main/java/freemarker/core/MethodCall.java` | 4495 | 138 |
| `freemarker-core/src/main/java/freemarker/core/PropertySetting.java` | 8338 | 205 |
| `freemarker-core/src/main/java/freemarker/core/NewBI.java` | 3372 | 86 |
| `freemarker-core/src/main/java/freemarker/core/Interpret.java` | 6868 | 159 |
| `freemarker-core/src/main/java/freemarker/core/TemplateClassResolver.java` | 4083 | 109 |
| `freemarker-core/src/main/java/freemarker/core/OptInTemplateClassResolver.java` | 8994 | 201 |
| `freemarker-core/src/main/java/freemarker/core/Configurable.java` | 174958 | 3414 |
| `freemarker-core/src/main/java/freemarker/core/TemplateConfiguration.java` | 30392 | 736 |
| `freemarker-core/src/main/java/freemarker/template/Configuration.java` | 197905 | 3851 |
| `freemarker-core/src/main/java/freemarker/template/_TemplateAPI.java` | 9548 | 204 |
| `freemarker-core/src/main/java/freemarker/template/utility/SecurityUtilities.java` | 2849 | 80 |
| `freemarker-core/src/main/java/freemarker/core/BuiltInsForMultipleTypes.java` | 33004 | 762 |
| `freemarker-core/src/main/java/freemarker/core/APINotSupportedTemplateException.java` | 3812 | 76 |
| `freemarker-core/src/main/java/freemarker/template/TemplateModelWithAPISupport.java` | 1332 | 37 |


### 对象包装、内省与成员访问策略（20 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `freemarker-core/src/main/java/freemarker/template/ObjectWrapper.java` | 5011 | 98 |
| `freemarker-core/src/main/java/freemarker/template/ObjectWrapperAndUnwrapper.java` | 4266 | 92 |
| `freemarker-core/src/main/java/freemarker/template/DefaultObjectWrapper.java` | 21682 | 481 |
| `freemarker-core/src/main/java/freemarker/template/DefaultObjectWrapperConfiguration.java` | 5327 | 133 |
| `freemarker-core/src/main/java/freemarker/template/SimpleObjectWrapper.java` | 2421 | 65 |
| `freemarker-core/src/main/java/freemarker/ext/beans/BeansWrapper.java` | 98987 | 2083 |
| `freemarker-core/src/main/java/freemarker/ext/beans/BeansWrapperConfiguration.java` | 13791 | 324 |
| `freemarker-core/src/main/java/freemarker/ext/beans/BeansWrapperBuilder.java` | 8058 | 162 |
| `freemarker-core/src/main/java/freemarker/ext/beans/ClassIntrospector.java` | 57178 | 1212 |
| `freemarker-core/src/main/java/freemarker/ext/beans/ClassIntrospectorBuilder.java` | 14943 | 330 |
| `freemarker-core/src/main/java/freemarker/ext/beans/MemberAccessPolicy.java` | 5264 | 92 |
| `freemarker-core/src/main/java/freemarker/ext/beans/ClassMemberAccessPolicy.java` | 1555 | 38 |
| `freemarker-core/src/main/java/freemarker/ext/beans/DefaultMemberAccessPolicy.java` | 9549 | 202 |
| `freemarker-core/src/main/java/freemarker/ext/beans/LegacyDefaultMemberAccessPolicy.java` | 4357 | 117 |
| `freemarker-core/src/main/java/freemarker/ext/beans/WhitelistMemberAccessPolicy.java` | 2971 | 72 |
| `freemarker-core/src/main/java/freemarker/ext/beans/BlacklistMemberAccessPolicy.java` | 2857 | 68 |
| `freemarker-core/src/main/java/freemarker/ext/beans/MemberSelectorListMemberAccessPolicy.java` | 19334 | 411 |
| `freemarker-core/src/main/java/freemarker/ext/beans/AllowAllMemberAccessPolicy.java` | 1836 | 58 |
| `freemarker-core/src/main/resources/freemarker/ext/beans/DefaultMemberAccessPolicy-rules` | 30509 | 582 |
| `freemarker-core/src/main/resources/freemarker/ext/beans/unsafeMethods.properties` | 4514 | 108 |


### 自动转义、输出格式与字符集边界（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `freemarker-core/src/main/java/freemarker/core/OutputFormat.java` | 3947 | 90 |
| `freemarker-core/src/main/java/freemarker/core/MarkupOutputFormat.java` | 6957 | 144 |
| `freemarker-core/src/main/java/freemarker/core/CommonMarkupOutputFormat.java` | 4758 | 134 |
| `freemarker-core/src/main/java/freemarker/core/HTMLOutputFormat.java` | 2626 | 80 |
| `freemarker-core/src/main/java/freemarker/core/BuiltInsForOutputFormatRelated.java` | 3721 | 83 |
| `freemarker-core/src/main/java/freemarker/core/BuiltInsForStringsEncoding.java` | 7308 | 205 |
| `freemarker-core/src/main/java/freemarker/core/AutoEscBlock.java` | 2077 | 79 |
| `freemarker-core/src/main/java/freemarker/core/NoAutoEscBlock.java` | 2085 | 79 |


### 模板加载、缓存与名称边界（16 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `freemarker-core/src/main/java/freemarker/cache/TemplateLoader.java` | 10965 | 165 |
| `freemarker-core/src/main/java/freemarker/cache/FileTemplateLoader.java` | 14885 | 342 |
| `freemarker-core/src/main/java/freemarker/cache/URLTemplateLoader.java` | 5512 | 136 |
| `freemarker-core/src/main/java/freemarker/cache/ClassTemplateLoader.java` | 10263 | 240 |
| `freemarker-core/src/main/java/freemarker/cache/StringTemplateLoader.java` | 8029 | 222 |
| `freemarker-core/src/main/java/freemarker/cache/ByteArrayTemplateLoader.java` | 5432 | 162 |
| `freemarker-core/src/main/java/freemarker/cache/MultiTemplateLoader.java` | 7833 | 238 |
| `freemarker-core/src/main/java/freemarker/cache/TemplateNameFormat.java` | 21865 | 482 |
| `freemarker-core/src/main/java/freemarker/cache/_TemplatePathUtils.java` | 3144 | 71 |
| `freemarker-core/src/main/java/freemarker/cache/TemplateCache.java` | 42994 | 1014 |
| `freemarker-core/src/main/java/freemarker/cache/MruCacheStorage.java` | 10814 | 327 |
| `freemarker-core/src/main/java/freemarker/cache/SoftCacheStorage.java` | 4554 | 145 |
| `freemarker-core/src/main/java/freemarker/cache/StrongCacheStorage.java` | 2137 | 73 |
| `freemarker-core/src/main/java/freemarker/cache/NullCacheStorage.java` | 1783 | 72 |
| `freemarker-core/src/main/java/freemarker/cache/TemplateLookupStrategy.java` | 6442 | 115 |
| `freemarker-core/src/main/java/freemarker/cache/TemplateLookupContext.java` | 4936 | 109 |


### 测试文本与手册证据（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `freemarker-manual/src/main/docgen/en_US/book.xml` | 2046382 | 45487 |
| `freemarker-core/src/test/java/freemarker/core/OptInTemplateClassResolverTest.java` | 8754 | 219 |
| `freemarker-core/src/test/java/freemarker/core/OptInTemplateClassResolverNameValidationTest.java` | 3092 | 85 |
| `freemarker-core/src/test/java/freemarker/ext/beans/DefaultMemberAccessPolicyTest.java` | 6973 | 154 |
| `freemarker-core/src/test/java/freemarker/ext/beans/MemberSelectorListMemberAccessPolicyTest.java` | 29106 | 665 |
| `freemarker-core/src/test/java/freemarker/ext/beans/BeansWrapperMiscTest.java` | 9014 | 230 |
| `freemarker-core/src/test/java/freemarker/cache/FileTemplateLoaderTest.java` | 4242 | 121 |
| `freemarker-core/src/test/java/freemarker/cache/TemplateNameFormatTest.java` | 15377 | 346 |
| `freemarker-core/src/test/java/freemarker/cache/TemplateCacheTest.java` | 18699 | 465 |

<!-- kb-navigation:start -->

- [freemarker-2.3.35/](freemarker-2.3.35/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
