拆解注释 01：解析器入口、AST 构造、内建函数与模板配置

本篇围绕 FreeMarker 标签 `v2.3.35`（轻量标签直接指向提交 `53ca7ae87d536f8a5a6fea6cce74d73f3b549bac`，提交日期 `2026-08-23T21:48:12+02:00`）的 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj`、`freemarker-core/src/main/java/freemarker/template/Template.java`、`freemarker-core/src/main/java/freemarker/core/ParserConfiguration.java`、`freemarker-core/src/main/java/freemarker/template/_TemplateAPI.java`、`freemarker-core/src/main/java/freemarker/core/BuiltIn.java`、`freemarker-core/src/main/java/freemarker/core/TemplateConfiguration.java`、`freemarker-core/src/main/java/freemarker/template/Configuration.java` 与 `freemarker-core/src/main/java/freemarker/core/Configurable.java`，节选 24 处上游文本并逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 FreeMarker、Java、Gradle、测试或任何依赖，未运行模板解析、渲染或测试，结论未执行、未实测。

## 一、解析入口与解析配置

### 1. FMParser 的选项与解析器类声明

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L20-28：
```java
options
{
    STATIC = false;
    UNICODE_INPUT = true;
    // DEBUG_TOKEN_MANAGER = true;
    // DEBUG_PARSER = true;
}

PARSER_BEGIN(FMParser)
```

`FTL.jj` 顶部的 `options` 把生成解析器设为 `STATIC = false` 并启用 `UNICODE_INPUT = true`，同时注释掉 token manager 与 parser 的调试开关；这决定 JavaCC 生成的 `FMParser` 以 Unicode 字符流处理模板，且不启用静态成员形式。紧接着的 `PARSER_BEGIN(FMParser)` 声明生成类名为 `FMParser`，其后的包与导入声明把解析器放进 `freemarker.core` 并引用 `freemarker.template` 的配置与模型类型；模板语法、指令与内建函数分支都在这个生成类里进入解析。

### 2. 构造器如何决定初始输出格式与自动转义策略

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L204-241：
```java
    public FMParser(Template template, boolean newTemplate, FMParserTokenManager tkMan, ParserConfiguration pCfg) {
        this(tkMan);

        NullArgumentException.check(pCfg);
        this.pCfg = pCfg;

        NullArgumentException.check(template);
        this.template = template;

        // Hack due to legacy public constructors (removed in 2.4):
        if (pCfg instanceof LegacyConstructorParserConfiguration) {
            LegacyConstructorParserConfiguration lpCfg = (LegacyConstructorParserConfiguration) pCfg;
            lpCfg.setArithmeticEngineIfNotSet(template.getArithmeticEngine());
            lpCfg.setAutoEscapingPolicyIfNotSet(template.getConfiguration().getAutoEscapingPolicy());
            lpCfg.setOutputFormatIfNotSet(template.getOutputFormat());
            lpCfg.setRecognizeStandardFileExtensionsIfNotSet(
                    template.getParserConfiguration().getRecognizeStandardFileExtensions());
            lpCfg.setTabSizeIfNotSet(
                    template.getParserConfiguration().getTabSize());
        }

        int incompatibleImprovements = pCfg.getIncompatibleImprovements().intValue();
        token_source.incompatibleImprovements = incompatibleImprovements;
        this.incompatibleImprovements = incompatibleImprovements;

        {
            OutputFormat outputFormatFromExt;
            if (!pCfg.getRecognizeStandardFileExtensions()
                    || (outputFormatFromExt = getFormatFromStdFileExt()) == null) {
                autoEscapingPolicy = pCfg.getAutoEscapingPolicy();
                outputFormat = pCfg.getOutputFormat();
            } else {
                // Override it
                autoEscapingPolicy = Configuration.ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY;
                outputFormat = outputFormatFromExt;
            }
        }
        recalculateAutoEscapingField();
```

主构造器先保存 `pCfg` 与 `template`，对遗留构造器配置 `LegacyConstructorParserConfiguration` 补上算术引擎、自动转义策略、输出格式、标准扩展名识别与制表宽度；L225-227 把 `incompatibleImprovements` 传入 token manager 与解析器。L229-240 决定初始 `outputFormat` 与 `autoEscapingPolicy`：若未启用 `recognizeStandardFileExtensions`，或源文件名不能从标准扩展名得到格式，就直接继承 `pCfg` 的值；否则按扩展名得到格式，把策略设为 `ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY` 并覆盖输出格式。最后 L241 调用 `recalculateAutoEscapingField()` 把策略折算成布尔值，因此 `.ftlh`、`.ftlx` 触发的覆盖发生在 `TemplateConfiguration` 之后。

### 3. 自动转义布尔值的折算规则

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L358-373：
```java
    private void recalculateAutoEscapingField() {
        if (outputFormat instanceof MarkupOutputFormat) {
            if (autoEscapingPolicy == Configuration.ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY) {
                autoEscaping = ((MarkupOutputFormat) outputFormat).isAutoEscapedByDefault();
            } else if (autoEscapingPolicy == Configuration.ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY
	        || autoEscapingPolicy == Configuration.FORCE_AUTO_ESCAPING_POLICY) {
                autoEscaping = true;
            } else if (autoEscapingPolicy == Configuration.DISABLE_AUTO_ESCAPING_POLICY) {
                autoEscaping = false;
            } else {
                throw new IllegalStateException("Unhandled autoEscaping enum: " + autoEscapingPolicy);
            }
        } else {
            autoEscaping = false;
        }
    }
```

`recalculateAutoEscapingField()` 只在 `outputFormat` 是 `MarkupOutputFormat` 时可能把 `autoEscaping` 设为真：策略为 21（默认启用）时取该格式的 `isAutoEscapedByDefault()`；策略为 22（支持时启用）或 23（强制）时直接为真；策略为 20（禁用）时为假；其他数值抛 `IllegalStateException`。若当前格式不是 markup 输出格式，`autoEscaping` 恒为假。解析期据此决定 `${...}` 生成的 `DollarVariable` 是否启用自动转义，运行期不会再重新判定格式。

### 4. Template 构造与解析管线

原文件 `freemarker-core/src/main/java/freemarker/template/Template.java` L228-281：
```java
    public Template(
           String name, String sourceName, Reader reader,
           Configuration cfg, ParserConfiguration customParserConfiguration,
           String encoding) throws IOException {
        this(name, sourceName, cfg, customParserConfiguration);
        
        this.setEncoding(encoding);
        LineTableBuilder ltbReader;
        try {
            ParserConfiguration actualParserConfiguration = getParserConfiguration();
            
            if (!(reader instanceof BufferedReader) && !(reader instanceof StringReader)) {
                reader = new BufferedReader(reader, READER_BUFFER_SIZE);
            }
            ltbReader = new LineTableBuilder(reader, actualParserConfiguration);
            reader = ltbReader;
            
            try {
                FMParser parser = new FMParser(this, reader, actualParserConfiguration);
                if (cfg != null) {
                    _CoreAPI.setPreventStrippings(parser, cfg.getPreventStrippings());
                }
                try {
                    this.rootElement = parser.Root();
                } catch (IndexOutOfBoundsException exc) {
                    // There's a JavaCC bug where the Reader throws a RuntimeExcepton and then JavaCC fails with
                    // IndexOutOfBoundsException. If that wasn't the case, we just rethrow. Otherwise we suppress the
                    // IndexOutOfBoundsException and let the real cause to be thrown later. 
                    if (!ltbReader.hasFailure()) {
                        throw exc;
                    }
                    rootElement = null;
                }
                this.actualTagSyntax = parser._getLastTagSyntax();
                this.interpolationSyntax = actualParserConfiguration.getInterpolationSyntax();
                this.actualNamingConvention = parser._getLastNamingConvention();
            } catch (TokenMgrError exc) {
                // TokenMgrError VS ParseException is not an interesting difference for the user, so we just convert it
                // to ParseException
                throw exc.toParseException(this);
            }
        } catch (ParseException e) {
            e.setTemplateName(getSourceName());
            throw e;
        } finally {
            reader.close();
        }
        
        // Throws any exception that JavaCC has silently treated as EOF:
        ltbReader.throwFailure();
        
        namespaceURIToPrefixLookup = Collections.unmodifiableMap(namespaceURIToPrefixLookup);
        prefixToNamespaceURILookup = Collections.unmodifiableMap(prefixToNamespaceURILookup);
    }
```

该构造器接收名称、源名、`Reader`、`Configuration`、可选的 `ParserConfiguration` 与编码：先设置编码，再把输入包成 `BufferedReader` 与记录行表的 `LineTableBuilder`，然后 `new FMParser(this, reader, actualParserConfiguration)` 并调用 `parser.Root()` 得到根 AST。解析过程记录 `actualTagSyntax`、`interpolationSyntax` 与 `actualNamingConvention`；`TokenMgrError` 被转成 `ParseException`，`ParseException` 补上源名后重抛。`finally` 关闭 reader，随后 `ltbReader.throwFailure()` 把 JavaCC 静默当成 EOF 的读取失败抛出；末尾把命名空间前缀映射改为不可变。这段是模板文本进入语法树、解析配置生效的分界点。

### 5. ParserConfiguration 接口覆盖的解析项

原文件 `freemarker-core/src/main/java/freemarker/core/ParserConfiguration.java` L31-92：
```java
public interface ParserConfiguration {

    /**
     * See {@link Configuration#getTagSyntax()}.
     */
    int getTagSyntax();

    /**
     * See {@link Configuration#getInterpolationSyntax()}.
     *
     * @since 2.3.28
     */
    int getInterpolationSyntax();
    
    /**
     * See {@link Configuration#getNamingConvention()}.
     */
    int getNamingConvention();

    /**
     * See {@link Configuration#getWhitespaceStripping()}.
     */
    boolean getWhitespaceStripping();

    /**
     * Overlaps with {@link Configurable#getArithmeticEngine()}; the parser needs this for creating numerical literals.
     */
    ArithmeticEngine getArithmeticEngine();
    
    /**
     * See {@link Configuration#getStrictSyntaxMode()}.
     */
    boolean getStrictSyntaxMode();
    
    /**
     * See {@link Configuration#getAutoEscapingPolicy()}.
     */
    int getAutoEscapingPolicy();
    
    /**
     * See {@link Configuration#getOutputEncoding()}.
     */
    OutputFormat getOutputFormat();
    
    /**
     * See {@link Configuration#getRecognizeStandardFileExtensions()}.
     */
    boolean getRecognizeStandardFileExtensions();
    
    /**
     * See {@link Configuration#getIncompatibleImprovements()}.
     */
    Version getIncompatibleImprovements();
    
    /**
     * See {@link Configuration#getTabSize()}.
     * 
     * @since 2.3.25
     */
    int getTabSize();

}
```

`ParserConfiguration` 定义了影响解析的全部设置：标签语法、插值语法、命名约定、空白剥离、算术引擎、严格语法模式、自动转义策略、输出格式、标准扩展名识别、`incompatibleImprovements` 与制表宽度。类注释提醒不要在外部自行实现该接口，因为新版本可能继续增加方法；`Configuration` 与 `TemplateConfiguration` 都实现了它，所以模板级配置可以在 `Template` 构造时直接影响解析器，而不是等到运行期才生效。这意味着同一个 `Configuration` 下不同模板可拥有不同的输出格式与自动转义策略。

### 6. incompatibleImprovements 的版本范围检查

原文件 `freemarker-core/src/main/java/freemarker/template/_TemplateAPI.java` L46-57：
```java
    public static void checkVersionNotNullAndSupported(Version incompatibleImprovements) {
        NullArgumentException.check("incompatibleImprovements", incompatibleImprovements);
        int iciV = incompatibleImprovements.intValue();
        if (iciV > Configuration.getVersion().intValue()) {
            throw new IllegalArgumentException("The FreeMarker version requested by \"incompatibleImprovements\" was "
                    + incompatibleImprovements + ", but the installed FreeMarker version is only "
                    + Configuration.getVersion() + ". You may need to upgrade FreeMarker in your project.");
        }
        if (iciV < _VersionInts.V_2_3_0) {
            throw new IllegalArgumentException("\"incompatibleImprovements\" must be at least 2.3.0.");
        }
    }
```

`checkVersionNotNullAndSupported` 先拒绝空值，再把传入版本与当前 `Configuration.getVersion()` 比较：高于当前安装版本时抛出说明需要升级 FreeMarker 的 `IllegalArgumentException`，低于 `2.3.0` 时也拒绝。该检查是版本断点的统一入口，解析器、包装器、类内省器与设置解析都以它确认 `incompatibleImprovements` 不越界；它只检查版本号的数值范围，不推断具体行为，具体断点由各配置类按版本常量分支。

### 7. 自动转义策略取值的校验文本

原文件 `freemarker-core/src/main/java/freemarker/template/_TemplateAPI.java` L140-151：
```java
    public static void validateAutoEscapingPolicyValue(int autoEscaping) {
        if (autoEscaping != Configuration.ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY
                && autoEscaping != Configuration.ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY
                && autoEscaping != Configuration.FORCE_AUTO_ESCAPING_POLICY
                && autoEscaping != Configuration.DISABLE_AUTO_ESCAPING_POLICY) {
            throw new IllegalArgumentException("\"auto_escaping\" can only be set to one of these: "
                    + "Configuration.ENABLE_AUTO_ESCAPING_IF_DEFAULT, "
                    + "or Configuration.ENABLE_AUTO_ESCAPING_IF_SUPPORTED"
                    + "or Configuration.FORCE_AUTO_ESCAPING_POLICY"
                    + "or Configuration.DISABLE_AUTO_ESCAPING");
        }
    }
```

`validateAutoEscapingPolicyValue` 只允许 20、21、22、23 四个常量，其他值抛 `IllegalArgumentException`。异常文本列出的名称包含 `ENABLE_AUTO_ESCAPING_IF_DEFAULT` 与 `ENABLE_AUTO_ESCAPING_IF_SUPPORTED`，与同方法实际比较的 `ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY`、`ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY` 名称并不完全一致；这是上游静态文本里的既有写法，阅读时应以 L141-143 的比较条件和 `Configuration` 中常量声明为准。`Configuration.setAutoEscapingPolicy` 在赋值前调用此校验，非法值不会写入配置。

## 二、解析期的输出格式固定与内建约束

### 8. 启用自动转义时的内建拦截与格式绑定

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L2238-2272：
```java
        if (result instanceof BuiltInBannedWhenAutoEscaping) {
	    if (outputFormat instanceof MarkupOutputFormat && autoEscaping) {
	        throw new ParseException(
	                "Using ?" + t.image + " (legacy escaping) is not allowed when auto-escaping is on with "
	                + "a markup output format (" + outputFormat.getName() + "), to avoid double-escaping mistakes.",
	                template, t);
	    }
            
            return result;
        }

        if (result instanceof BuiltInBannedWhenForcedAutoEscaping) {
            if (autoEscapingPolicy == Configuration.FORCE_AUTO_ESCAPING_POLICY) {
                throw new ParseException(
                        forcedAutoEscapingPolicyExceptionMessage("The ?" + t.image + " expression"),
                        template, t);
            }
        }

        if (result instanceof MarkupOutputFormatBoundBuiltIn) {
            if (!(outputFormat instanceof MarkupOutputFormat)) {
                throw new ParseException(
                        "?" + t.image + " can't be used here, as the current output format isn't a markup (escaping) "
                        + "format: " + outputFormat, template, t);
            }
            ((MarkupOutputFormatBoundBuiltIn) result).bindToMarkupOutputFormat((MarkupOutputFormat) outputFormat);
            
            return result;
        }

        if (result instanceof OutputFormatBoundBuiltIn) {
            ((OutputFormatBoundBuiltIn) result).bindToOutputFormat(outputFormat, autoEscapingPolicy);
            
            return result;
        }
```

解析器为内建函数创建对象后做类型检查：若结果实现 `BuiltInBannedWhenAutoEscaping`，且当前输出格式是 markup 并开启了自动转义，则抛 `ParseException`，文本说明 `?html` 等旧转义内建在 markup 输出格式与自动转义同时开启时被禁用，以避免双重转义；若实现 `BuiltInBannedWhenForcedAutoEscaping` 且策略为强制自动转义（23），则拒绝 `?no_esc` 一类内建。`MarkupOutputFormatBoundBuiltIn` 要求当前格式必须是 markup，并绑定到该 `MarkupOutputFormat`；`OutputFormatBoundBuiltIn` 则绑定输出格式与自动转义策略。这些判断发生在语法树构造期，后续修改配置需要重新解析或清理模板缓存。

### 9. #autoesc 与 #noautoesc 的解析期策略切换

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L4172-4227：
```java
AutoEscBlock AutoEsc() :
{
    Token start, end;
    TemplateElements children;
    int lastAutoEscapingPolicy;
}
{
    start = <AUTOESC>
    {
        checkCurrentOutputFormatCanEscape(start);
        lastAutoEscapingPolicy = autoEscapingPolicy;
        autoEscapingPolicy = Configuration.ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY;
        recalculateAutoEscapingField();
    }
    children = MixedContentElements()
    end = <END_AUTOESC>
    {
        AutoEscBlock result = new AutoEscBlock(children);
        result.setLocation(template, start, end);
        
        autoEscapingPolicy = lastAutoEscapingPolicy; 
        recalculateAutoEscapingField();
        return result;
    }
}

NoAutoEscBlock NoAutoEsc() :
{
    Token start, end;
    TemplateElements children;
    int lastAutoEscapingPolicy;
}
{
    start = <NOAUTOESC>
    {
        if (autoEscapingPolicy == Configuration.FORCE_AUTO_ESCAPING_POLICY) {
            throw new ParseException(
                    forcedAutoEscapingPolicyExceptionMessage(
                            "<#" + (token_source.namingConvention == Configuration.CAMEL_CASE_NAMING_CONVENTION ? "noAutoEsc" : "noautoesc") + ">"),
                    template, start);
        }
        lastAutoEscapingPolicy = autoEscapingPolicy;
        autoEscapingPolicy = Configuration.DISABLE_AUTO_ESCAPING_POLICY;
        recalculateAutoEscapingField();
    }
    children = MixedContentElements()
    end = <END_NOAUTOESC>
    {
        NoAutoEscBlock result = new NoAutoEscBlock(children);
        result.setLocation(template, start, end);
        
        autoEscapingPolicy = lastAutoEscapingPolicy;
        recalculateAutoEscapingField(); 
        return result;
    }
}
```

解析 `AutoEsc()` 时先调用 `checkCurrentOutputFormatCanEscape` 确认当前输出格式可转义，保存原策略，临时设为 `ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY`，折算布尔值并解析子内容，结束时恢复原策略并再次折算。`NoAutoEsc()` 若遇到 `FORCE_AUTO_ESCAPING_POLICY` 直接在解析期抛 `ParseException`；否则保存策略、临时设为 `DISABLE_AUTO_ESCAPING_POLICY`，解析子内容后恢复。两个产生式都只生成 `AutoEscBlock` 或 `NoAutoEscBlock` 子元素，策略切换完全发生在解析阶段，运行期没有再次切换状态的分支。

### 10. #ftl 头 encoding 的校验与冲突异常

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L4633-4640：
```java
                        if (ks.equalsIgnoreCase("encoding")) {
                            if (vs == null) {
                                throw new ParseException("Expected a string constant for \"" + ks + "\".", exp);
                            }
                            String encoding = template.getEncoding();
                            if (encoding != null && !encoding.equalsIgnoreCase(vs)) {
                                throw new Template.WrongEncodingException(vs, encoding);
                            }
```

处理 `#ftl` 头部键值对时，`encoding` 键要求值能解析为字符串常量，否则抛 `ParseException`；随后读取 `template.getEncoding()`，若模板已由外部指定编码且与头部声明忽略大小写比较不相等，则抛 `Template.WrongEncodingException`。该异常由 `TemplateCache` 的加载流程捕获，用模板头部声明的编码重新从加载器读取字节，再重新构造成 `Template`；因此 `#ftl encoding` 既是一次声明，也是编码不一致时触发二次读取的信号。

### 11. #ftl 头 auto_esc 与 output_format 的模板级覆盖

原文件 `freemarker-core/src/main/javacc/freemarker/core/FTL.jj` L4647-4674：
```java
                        } else if (ks.equalsIgnoreCase("auto_esc") || ks.equals("autoEsc")) {
                            if (getBoolean(exp, false)) {
                                autoEscRequester = key;
                                autoEscapingPolicy = Configuration.ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY;
                            } else {
                                if (autoEscapingPolicy == Configuration.FORCE_AUTO_ESCAPING_POLICY) {
                                    throw new ParseException(
                                            forcedAutoEscapingPolicyExceptionMessage(ks + "=false"),
                                            exp);
                                }
                                autoEscapingPolicy = Configuration.DISABLE_AUTO_ESCAPING_POLICY;
                            }
                            recalculateAutoEscapingField();
                            _TemplateAPI.setAutoEscaping(template, autoEscaping);
                        } else if (ks.equalsIgnoreCase("output_format") || ks.equals("outputFormat")) {
                            if (vs == null) {
                                throw new ParseException("Expected a string constant for \"" + ks + "\".", exp);
                            }
                            try {
                                outputFormat = template.getConfiguration().getOutputFormat(vs);
					        } catch (IllegalArgumentException e) {
					            throw new ParseException("Invalid format name: " + e.getMessage(), exp, e.getCause());
					        } catch (UnregisteredOutputFormatException e) {
					            throw new ParseException(e.getMessage(), exp, e.getCause());
					        }
                            recalculateAutoEscapingField();                                
                            _TemplateAPI.setOutputFormat(template, outputFormat);
                            _TemplateAPI.setAutoEscaping(template, autoEscaping);
```

`auto_esc` 为真时把策略设为 `ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY`；为假时若当前是强制策略则报错，否则设为 `DISABLE_AUTO_ESCAPING_POLICY`，折算后回写 `Template` 的 `autoEscaping`。`output_format` 通过 `template.getConfiguration().getOutputFormat(vs)` 按名称取格式，未知或未注册格式转成 `ParseException`，随后折算自动转义并把 `outputFormat` 与 `autoEscaping` 都回写到 `Template`。这构成输出格式与自动转义的第三层来源（高于全局配置与 `TemplateConfiguration`），但覆盖只在当前模板解析阶段生效。

## 三、内建函数注册表

### 12. 内建注册表的容量、映射与 api 项

原文件 `freemarker-core/src/main/java/freemarker/core/BuiltIn.java` L82-103：
```java
abstract class BuiltIn extends Expression implements Cloneable {
    
    protected Expression target;
    protected String key;

    static final Set<String> CAMEL_CASE_NAMES = new TreeSet<>();
    static final Set<String> SNAKE_CASE_NAMES = new TreeSet<>();
    static final int NUMBER_OF_BIS = 308;
    static final HashMap<String, BuiltIn> BUILT_INS_BY_NAME = new HashMap<>(NUMBER_OF_BIS * 3 / 2 + 1, 1f);

    static final String BI_NAME_SNAKE_CASE_WITH_ARGS = "with_args";
    static final String BI_NAME_CAMEL_CASE_WITH_ARGS = "withArgs";
    static final String BI_NAME_SNAKE_CASE_WITH_ARGS_LAST = "with_args_last";
    static final String BI_NAME_CAMEL_CASE_WITH_ARGS_LAST = "withArgsLast";

    static {
        // Note that you must update NUMBER_OF_BIS if you add new items here!
        
        putBI("abs", new absBI());
        putBI("absolute_template_name", "absoluteTemplateName", new BuiltInsForStringsMisc.absolute_template_nameBI());
        putBI("ancestors", new ancestorsBI());
        putBI("api", new BuiltInsForMultipleTypes.apiBI());
```

`BuiltIn` 抽象类声明后续 `?` 运算符使用的内建基类；静态字段维护蛇形与驼峰名称集合，`NUMBER_OF_BIS` 固定为 308，`BUILT_INS_BY_NAME` 以 `NUMBER_OF_BIS * 3 / 2 + 1` 的容量和 1.0 装载因子建立映射。静态块按名称注册每个内建实例，L103 把 `api` 注册到 `BuiltInsForMultipleTypes.apiBI`，同页还能看到 `abs`、`ancestors` 等条目；注释强调新增条目必须同步更新 `NUMBER_OF_BIS`。整个注册表在建类时一次构造，运行期不做动态注册。

### 13. 旧转义内建、双名注册与一致性断言

原文件 `freemarker-core/src/main/java/freemarker/core/BuiltIn.java` L313-332：
```java
        putBI("url", new BuiltInsForStringsEncoding.urlBI());
        putBI("url_path", "urlPath", new BuiltInsForStringsEncoding.urlPathBI());
        putBI("values", new BuiltInsForHashes.valuesBI());
        putBI("web_safe", "webSafe", BUILT_INS_BY_NAME.get("html"));  // deprecated; use ?html instead
        putBI(BI_NAME_SNAKE_CASE_WITH_ARGS, BI_NAME_CAMEL_CASE_WITH_ARGS,
                new BuiltInsForCallables.with_argsBI());
        putBI(BI_NAME_SNAKE_CASE_WITH_ARGS_LAST, BI_NAME_CAMEL_CASE_WITH_ARGS_LAST,
                new BuiltInsForCallables.with_args_lastBI());
        putBI("word_list", "wordList", new BuiltInsForStringsBasic.word_listBI());
        putBI("wrap", new BuiltInsForStringsBasic.wrapBI());
        putBI("xhtml", new BuiltInsForStringsEncoding.xhtmlBI());
        putBI("xml", new BuiltInsForStringsEncoding.xmlBI());
        putBI("matches", new BuiltInsForStringsRegexp.matchesBI());
        putBI("groups", new BuiltInsForStringsRegexp.groupsBI());
        putBI("replace", new BuiltInsForStringsRegexp.replace_reBI());

        
        if (NUMBER_OF_BIS < BUILT_INS_BY_NAME.size()) {
            throw new AssertionError("Update NUMBER_OF_BIS! Should be: " + BUILT_INS_BY_NAME.size());
        }
```

静态初始化末段注册了 `url`、`url_path`（驼峰 `urlPath`）、`values`、已标记过时的 `web_safe`（复用 `html` 实例）、带参数内建、`xhtml`、`xml` 以及正则相关内建。L330-332 在 `NUMBER_OF_BIS < BUILT_INS_BY_NAME.size()` 时抛出 `AssertionError`，提示更新计数。这里能看出旧转义内建（`html`、`xhtml`、`xml`）与 URL 编码内建都在全局命名空间中，且 snake_case 与 camelCase 名称共享同一实现对象；解析器在创建内建后才会依据输出格式与策略做禁用或绑定判断。

### 14. 内建名称登记与未知名称失败路径

原文件 `freemarker-core/src/main/java/freemarker/core/BuiltIn.java` L335-360：
```java
    private static void putBI(String name, BuiltIn bi) {
        BUILT_INS_BY_NAME.put(name, bi);
        SNAKE_CASE_NAMES.add(name);
        CAMEL_CASE_NAMES.add(name);
    }

    private static void putBI(String nameSnakeCase, String nameCamelCase, BuiltIn bi) {
        BUILT_INS_BY_NAME.put(nameSnakeCase, bi);
        BUILT_INS_BY_NAME.put(nameCamelCase, bi);
        SNAKE_CASE_NAMES.add(nameSnakeCase);
        CAMEL_CASE_NAMES.add(nameCamelCase);
    }
    
    /**
     * @param target
     *            Left-hand-operand expression
     * @param keyTk
     *            Built-in name token
     */
    static BuiltIn newBuiltIn(int incompatibleImprovements, Expression target, Token keyTk,
            FMParserTokenManager tokenManager) throws ParseException {
        String key = keyTk.image;
        BuiltIn bi = BUILT_INS_BY_NAME.get(key);
        if (bi == null) {
            StringBuilder buf = new StringBuilder("Unknown built-in: ").append(StringUtil.jQuote(key)).append(". ");
            
```

两个 `putBI` 重载分别把单名或双名写入 `BUILT_INS_BY_NAME`，并维护 `SNAKE_CASE_NAMES` 与 `CAMEL_CASE_NAMES` 供命名约定检查；`newBuiltIn` 以 token 的 `keyTk.image` 查表，若得到空对象就构造以 `Unknown built-in: ` 开头的 `ParseException`。因此未知内建在解析期即失败，而不是等到模板执行；注册表条目名称与 token 词法分析器接受的标识符形式必须一致。

## 四、模板级配置与继承覆盖

### 15. TemplateConfiguration.apply 的只填未设置项语义

原文件 `freemarker-core/src/main/java/freemarker/core/TemplateConfiguration.java` L50-78：
```java
 * <p>
 * Note that the result value of the reader methods (getter and "is" methods) is usually not useful unless the value of
 * that setting was already set on this object. Otherwise you will get the value from the parent {@link Configuration},
 * or an {@link IllegalStateException} before this object is associated to a {@link Configuration}.
 * 
 * <p>
 * If you are using this class for your own template loading and caching solution, rather than with the standard one,
 * you should be aware of a few more details:
 * 
 * <ul>
 * <li>This class implements both {@link Configurable} and {@link ParserConfiguration}. This means that it can influence
 * both the template parsing phase and the runtime settings. For both aspects (i.e., {@link ParserConfiguration} and
 * {@link Configurable}) to take effect, you have first pass this object to the {@link Template} constructor
 * (this is where the {@link ParserConfiguration} interface is used), and then you have to call {@link #apply(Template)}
 * on the resulting {@link Template} object (this is where the {@link Configurable} aspect is used).
 * 
 * <li>{@link #apply(Template)} only change the settings that weren't yet set on the {@link Template} (but are inherited
 * from the {@link Configuration}). This is primarily because if the template configures itself via the {@code #ftl}
 * header, those values should have precedence. A consequence of this is that if you want to configure the same
 * {@link Template} with multiple {@link TemplateConfiguration}-s, you either should merge them to a single one before
 * that (with {@link #merge(TemplateConfiguration)}), or you have to apply them in reverse order of their intended
 * precedence.
 * </ul>
 * 
 * @see Template#Template(String, String, Reader, Configuration, ParserConfiguration, String)
 * 
 * @since 2.3.24
 */
public final class TemplateConfiguration extends Configurable implements ParserConfiguration {
```

类文档说明 `TemplateConfiguration` 同时实现 `ParserConfiguration` 与 `Configurable`：要完整生效，既要把对象传给 `Template` 构造器（影响解析），又要在解析后调用 `apply(Template)`（影响运行期设置）。`apply` 只修改尚未设置在 `Template` 上的项（即仍继承自 `Configuration` 的值），因为 `#ftl` 头应具有更高优先级；若想把同一个模板依次应用多个 `TemplateConfiguration`，需要先用 `merge` 合并，或按目标优先级的逆序调用。

### 16. apply 对 API 开关与配置归属的检查

原文件 `freemarker-core/src/main/java/freemarker/core/TemplateConfiguration.java` L302-312：
```java
    public void apply(Template template) {
        Configuration cfg = getNonNullParentConfiguration();
        if (template.getConfiguration() != cfg) {
            // This is actually not a problem right now, but for future BC we enforce this.
            throw new IllegalArgumentException(
                    "The argument Template doesn't belong to the same Configuration as the TemplateConfiguration");
        }

        if (isAPIBuiltinEnabledSet() && !template.isAPIBuiltinEnabledSet()) {
            template.setAPIBuiltinEnabled(isAPIBuiltinEnabled());
        }
```

`apply` 开头检查模板所属的 `Configuration` 必须与本对象父配置相同，不同则抛 `IllegalArgumentException`，以防跨配置混用。随后处理 `apiBuiltinEnabled`：只有当本对象显式设置过该值且模板自身尚未设置该值时，才把 `isAPIBuiltinEnabled()` 复制到模板；这保证 `#ftl` 头或模板级显式值不会被 `TemplateConfiguration` 反向覆盖。同样的 `isXxxSet() && !template.isXxxSet()` 模式在后续几十个设置项上重复。

### 17. apply 对类解析器、对象包装与输出编码的覆盖

原文件 `freemarker-core/src/main/java/freemarker/core/TemplateConfiguration.java` L354-368：
```java
        if (isNewBuiltinClassResolverSet() && !template.isNewBuiltinClassResolverSet()) {
            template.setNewBuiltinClassResolver(getNewBuiltinClassResolver());
        }
        if (isTruncateBuiltinAlgorithmSet() && !template.isTruncateBuiltinAlgorithmSet()) {
            template.setTruncateBuiltinAlgorithm(getTruncateBuiltinAlgorithm());
        }
        if (isNumberFormatSet() && !template.isNumberFormatSet()) {
            template.setNumberFormat(getNumberFormat());
        }
        if (isObjectWrapperSet() && !template.isObjectWrapperSet()) {
            template.setObjectWrapper(getObjectWrapper());
        }
        if (isOutputEncodingSet() && !template.isOutputEncodingSet()) {
            template.setOutputEncoding(getOutputEncoding());
        }
```

此段显示三个与安全边界直接相关的模板级设置复制规则：`newBuiltinClassResolver` 只有在 `TemplateConfiguration` 设置过且模板未设置时才复制；`objectWrapper` 与 `outputEncoding` 同样只在模板未设置时复制。这样 `Configuration` 的全局设置可以被单模板覆盖，但模板解析时 `#ftl` 头给出的值优先，`TemplateConfiguration` 不会改写已显式设置的模板状态。理解这一顺序对分析“模板能否绕过全局类解析器或对象包装器限制”很关键：覆盖必须来自拥有配置权限的嵌入代码，而不是任意模板作者。

### 18. 自动转义策略常量与强制模式语义

原文件 `freemarker-core/src/main/java/freemarker/template/Configuration.java` L375-391：
```java
    public static final int DISABLE_AUTO_ESCAPING_POLICY = 20;
    /**
     * Enable auto-escaping if the output format supports it and {@link MarkupOutputFormat#isAutoEscapedByDefault()} is
     * {@code true}.
     */
    public static final int ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY = 21;
    /** Enable auto-escaping if the {@link OutputFormat} supports it. */
    public static final int ENABLE_IF_SUPPORTED_AUTO_ESCAPING_POLICY = 22;
    /**
     * This policy is to always require auto-escaping, to avoid accidents where because of misconfiguration, or a
     * mistake of the template author it's disabled. With this policy, using output formats that don't support escaping
     * will not be allowed. Using built-ins, and directives that disable auto-escaping (like {@code ?no_esc}) will also
     * be errors (on parse-time). Note that if markup (like HTML) comers from the data model, then with this policy you
     * will have to ensure that they come as {@link TemplateMarkupOutputModel}-s (which won't be auto-escaped even with
     * this policy), not as {@link String}-s, because the template authors can't disable escaping for the value anymore.
     */
    public static final int FORCE_AUTO_ESCAPING_POLICY = 23;
```

`Configuration` 定义四个自动转义策略常量：20 表示无论输出格式如何都禁用，模板里的 `#ftl auto_esc=true` 可覆盖；21 表示仅当输出格式是 markup 且 `isAutoEscapedByDefault()` 为真时启用；22 表示只要输出格式支持转义就启用；23 表示强制要求自动转义，此时非 markup 的输出格式、禁用转义的内建（如 `?no_esc`）与禁用转义的指令都会在解析期报错。注释还提醒在强制模式下，数据模型中的 markup 必须以 `TemplateMarkupOutputModel` 提供而不能以字符串提供，否则模板无法再关闭转义。

### 19. 解析相关默认值

原文件 `freemarker-core/src/main/java/freemarker/template/Configuration.java` L497-511：
```java
    private boolean strictSyntax = true;
    private volatile boolean localizedLookup = true;
    private boolean whitespaceStripping = true;
    private int autoEscapingPolicy = ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY;
    private OutputFormat outputFormat = UndefinedOutputFormat.INSTANCE;
    private boolean outputFormatExplicitlySet;
    private Boolean recognizeStandardFileExtensions;
    private Map<String, ? extends OutputFormat> registeredCustomOutputFormats = Collections.emptyMap(); 
    private Version incompatibleImprovements;
    private int tagSyntax = ANGLE_BRACKET_TAG_SYNTAX;
    private int interpolationSyntax = LEGACY_INTERPOLATION_SYNTAX;
    private int namingConvention = AUTO_DETECT_NAMING_CONVENTION;
    private int tabSize = 8;  // Default from JavaCC 3.x
    private boolean fallbackOnNullLoopVariable = true;  // Default for backward compatibility
    private boolean preventStrippings;
```

默认字段显示：严格语法开启、本地化查找开启、空白剥离开启、自动转义策略为 21（默认启用）、默认输出格式为 `UndefinedOutputFormat.INSTANCE`、标准扩展名识别尚未显式赋值（按版本默认）、标签语法为尖括号、插值语法为旧式、命名约定为自动检测、制表宽度 8、空循环变量回退为真。这些默认值共同决定未显式配置时的解析行为：例如没有输出格式与扩展名关联时，21 策略下自动转义仍为关闭；只有通过 `.ftlh`/`.ftlx`、`TemplateConfiguration` 或 `#ftl` 指定 markup 格式后才可能开启。

### 20. 默认模板加载器的版本断点与风险注释

原文件 `freemarker-core/src/main/java/freemarker/template/Configuration.java` L1048-1064：
```java
    private static TemplateLoader createDefaultTemplateLoader(
            Version incompatibleImprovements, TemplateLoader existingTemplateLoader) {
        if (incompatibleImprovements.intValue() < _VersionInts.V_2_3_21) {
            if (existingTemplateLoader instanceof LegacyDefaultFileTemplateLoader) {
                return existingTemplateLoader;
            }
            try {
                return new LegacyDefaultFileTemplateLoader();
            } catch (Exception e) {
                CACHE_LOG.warn("Couldn't create legacy default TemplateLoader which accesses the current directory. "
                        + "(Use new Configuration(Configuration.VERSION_2_3_21) or higher to avoid this.)", e);
                return null;
            }
        } else {
            return null;
        }
    }
```

创建默认加载器时，若 `incompatibleImprovements` 小于 2.3.21，会返回一个以当前目录为根的 `LegacyDefaultFileTemplateLoader`（内部继承 `FileTemplateLoader` 的无参构造），失败时记录警告并返回 null；从 2.3.21 起默认返回 null。`setTemplateLoader` 的文档进一步说明旧默认加载器“not very useful and dangerous”，因为当前目录难以预期，建议始终显式设置加载器；因此新配置即使没有加载器，`TemplateCache.getTemplate` 也只会返回缺失原因 `"The TemplateLoader was null."`，而不是暗中读取工作目录。

### 21. setTemplateLoader 的默认值警告与缓存重建

原文件 `freemarker-core/src/main/java/freemarker/template/Configuration.java` L1338-1353：
```java
     * <p>Default value: You should always set the template loader instead of relying on the default value.
     * (But if you still care what it is, before "incompatible improvements" 2.3.21 it's a {@link FileTemplateLoader}
     * that uses the current directory as its root; as it's hard tell what that directory will be, it's not very useful
     * and dangerous. Starting with "incompatible improvements" 2.3.21 the default is {@code null}.)   
     */
    public void setTemplateLoader(TemplateLoader templateLoader) {
        // "synchronized" is removed from the API as it's not safe to set anything after publishing the Configuration
        synchronized (this) {
            if (cache.getTemplateLoader() != templateLoader) {
                recreateTemplateCacheWith(templateLoader, cache.getCacheStorage(),
                        cache.getTemplateLookupStrategy(), cache.getTemplateNameFormat(),
                        cache.getTemplateConfigurations());
            }
            templateLoaderExplicitlySet = true;
        }
    }
```

文档明确指出应总是显式设置模板加载器，旧版本默认的当前目录 `FileTemplateLoader` 危险，2.3.21 起默认值为 null。setter 在同步块内比较新旧加载器，若不同则调用 `recreateTemplateCacheWith` 同时保留原缓存存储、查找策略、名称格式与模板配置工厂，再标记 `templateLoaderExplicitlySet`。这意味着更换加载器会重建缓存对象并可能丢失已有缓存条目，分析配置热切换时需注意模板缓存与加载器实例的绑定关系。

### 22. 自动转义策略变更清理模板缓存

原文件 `freemarker-core/src/main/java/freemarker/template/Configuration.java` L2214-2222：
```java
    public void setAutoEscapingPolicy(int autoEscapingPolicy) {
        _TemplateAPI.validateAutoEscapingPolicyValue(autoEscapingPolicy);
        
        int prevAutoEscaping = getAutoEscapingPolicy();
        this.autoEscapingPolicy = autoEscapingPolicy;
        if (prevAutoEscaping != autoEscapingPolicy) {
            clearTemplateCache();
        }
    }
```

`setAutoEscapingPolicy` 先校验值，再记录变更前的有效策略，赋值后若值发生变化就调用 `clearTemplateCache()`。原因在解析管线中：自动转义布尔值与策略在模板解析期确定并写入 AST 节点，缓存里的已解析模板不会自动重算，只能清理缓存以强制重新解析。`setOutputFormat`（L2259-2271）也采用同样的清缓存逻辑，说明输出格式与自动转义策略属于解析期配置，不能靠运行期设置覆盖。

### 23. 标准扩展名识别规则与覆盖优先级

原文件 `freemarker-core/src/main/java/freemarker/template/Configuration.java` L2471-2494：
```java
     * Sets if the "file" extension part of the source name ({@link Template#getSourceName()}) will influence certain
     * parsing settings. For backward compatibility, it defaults to {@code false} if
     * {@link #getIncompatibleImprovements()} is less than 2.3.24. Starting from {@code incompatibleImprovements}
     * 2.3.24, it defaults to {@code true}, so the following standard file extensions take their effect:
     * 
     * <ul>
     *   <li>{@code ftlh}: Sets {@link TemplateConfiguration#setOutputFormat(OutputFormat) outputFormat} to
     *       {@code "HTML"} (i.e., {@link HTMLOutputFormat#INSTANCE}, unless the {@code "HTML"} name is overridden by
     *       {@link #setRegisteredCustomOutputFormats(Collection)}) and
     *       {@link TemplateConfiguration#setAutoEscapingPolicy(int) autoEscapingPolicy} to
     *       {@link #ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY}.
     *   <li>{@code ftlx}: Sets {@link TemplateConfiguration#setOutputFormat(OutputFormat) outputFormat} to
     *       {@code "XML"} (i.e., {@link XMLOutputFormat#INSTANCE}, unless the {@code "XML"} name is overridden by
     *       {@link #setRegisteredCustomOutputFormats(Collection)}) and
     *       {@link TemplateConfiguration#setAutoEscapingPolicy(int) autoEscapingPolicy} to
     *       {@link #ENABLE_IF_DEFAULT_AUTO_ESCAPING_POLICY}.
     * </ul>
     * 
     * <p>These file extensions are not case sensitive. The file extension is the part after the last dot in the source
     * name. If the source name contains no dot, then it has no file extension.
     * 
     * <p>The settings activated by these file extensions override the setting values dictated by
     * {@link #setTemplateConfigurations(TemplateConfigurationFactory)}.
     */
```

文档说明 `recognizeStandardFileExtensions` 在 `incompatibleImprovements` 小于 2.3.24 时默认为假，从 2.3.24 起默认为真：源文件名以 `.ftlh` 结尾把输出格式设为 HTML 且自动转义策略设为 21，以 `.ftlx` 结尾设为 XML 且策略设为 21；扩展名不区分大小写，取最后一个点之后的部分，无点则没有扩展名。该文档特别指出，由这些标准扩展名激活的设置会覆盖 `TemplateConfigurationFactory` 给出的值；结合 `FTL.jj` L229-240，可确认扩展名判定在解析器构造时优先于 `TemplateConfiguration`。

### 24. Configurable 的两个默认安全相关值

原文件 `freemarker-core/src/main/java/freemarker/core/Configurable.java` L477-486：
```java
        newBuiltinClassResolver = TemplateClassResolver.UNRESTRICTED_RESOLVER;
        properties.setProperty(NEW_BUILTIN_CLASS_RESOLVER_KEY, newBuiltinClassResolver.getClass().getName());

        truncateBuiltinAlgorithm = DefaultTruncateBuiltinAlgorithm.ASCII_INSTANCE;

        showErrorTips = Boolean.TRUE;
        properties.setProperty(SHOW_ERROR_TIPS_KEY, showErrorTips.toString());
        
        apiBuiltinEnabled = Boolean.FALSE;
        properties.setProperty(API_BUILTIN_ENABLED_KEY, apiBuiltinEnabled.toString());
```

`Configurable` 构造末尾把 `newBuiltinClassResolver` 设为 `TemplateClassResolver.UNRESTRICTED_RESOLVER`，并把 `apiBuiltinEnabled` 设为假；两者同时写入内部 properties。于是 2.3.x 的默认配置下，只要模板能调用 `?new` 且目标类实现 `TemplateModel`，类解析本身不做白名单限制；而 `?api` 默认直接关闭。后续文档与安全指南都要求面向不可信模板作者时显式替换类解析器并设置成员访问策略；默认值本身只是为兼容既有应用，而不是安全基线。
