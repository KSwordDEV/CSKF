# Rego 解析与 AST 编译逐段注释

边界声明：本文仅基于固定提交的静态阅读与源码文本分析；未安装 OPA 或其依赖，未编译、未启动上游程序，未执行任何命令、求值、测试或网络访问，所有结论均未实测。

本文围绕 Rego 版本选择、语法解析、策略 AST 结构、编译流水线、变量安全与错误定位，对 `v1/ast` 下 24 处源码节选逐段说明。所示为固定提交对象库中的原始行，节选范围已避开上游含占位标记的行；行号均按归档文件从 1 开始计数。

节选统一格式为 `原文件` 加反引号包围的仓库相对路径与行号闭区间，后接代码围栏与原文；围栏长度按节选内容中可能出现的反引号串自动加长，保证原文中的反引号不被误判为围栏结束。每处节选后附中文注释。

返回 [专题 README](../README.md) 与 [拆解注释索引](README.md)。

原文件 `v1/ast/rego_version.go` L5-31：
````go
// RegoVersion defines the Rego syntax requirements for a module.
type RegoVersion uint8

const (
	// RegoUndefined represents a Rego version unknown to OPA, like for a policy that has
	// yet to be parsed and a no version information has been provided by other means.
	RegoUndefined RegoVersion = iota
	// RegoV0 is the original Rego syntax, which was used by default in OPA < 1.0.
	RegoV0
	// RegoV0CompatV1 requires modules to comply with both the RegoV0 and RegoV1
	// syntax (requiring Rego v1 imports in a module to use v1 keywords).
	// For more information, see https://www.openpolicyagent.org/docs/v0-compatibility
	RegoV0CompatV1
	// RegoV1 is the Rego syntax enforced by OPA 1.0, including the following changes:
	// - Keywords `in`, `every`, `ìf` and `contains` now part of the default set, and don't require explicit import
	// - Using 'if' and 'contains' now required in rule heads
	// - Most compiler checks previously enabled in "strict mode" now enabled by default
	// For more information, see https://www.openpolicyagent.org/docs/v0-upgrade
	RegoV1
	// RegoV2 adds the `and` and `or` keywords and `not` bodies to RegoV1.
	// In earlier versions, they require the `future.keywords.and`, `future.keywords.or`,
	// and `future.keywords.not` imports.
	RegoV2
)

// DefaultRegoVersion is the default Rego version for this OPA version.
const DefaultRegoVersion = RegoV1
````

注释：`RegoVersion` 枚举定义从 `RegoUndefined`、`RegoV0`、`RegoV0CompatV1`、`RegoV1` 到 `RegoV2` 的语法层级；`DefaultRegoVersion` 固定为 `RegoV1`，说明本版本在未显式指定版本时按 Rego v1 解析（要求 `if`、`contains` 等）。`Int()` 把 v1/v2 映射为 1/2，其余返回 0；`String()` 为日志与错误输出提供短名。

原文件 `v1/ast/rego_version.go` L71-83：
````go
// RegoVersionFromIntStrict returns the RegoVersion for its integer form, as recorded in bundle
// manifests and the store: 0, 1 or 2. Unlike RegoVersionFromInt, any other value is an error.
func RegoVersionFromIntStrict(i int) (RegoVersion, error) {
	switch i {
	case 0:
		return RegoV0, nil
	case 1:
		return RegoV1, nil
	case 2:
		return RegoV2, nil
	}
	return RegoUndefined, fmt.Errorf("unknown rego-version %d", i)
}
````

注释：`RegoVersionFromIntStrict` 只接受清单与存储中记录的整数 0、1、2，并分别映射为 V0、V1、V2；其他整数返回 `unknown rego-version` 错误。它取代会把未知值静默折叠为 V0 的旧函数，使 bundle manifest 与存储中的版本字段在读取时能显式失败。

原文件 `v1/ast/policy.go` L262-293：
````go
	// Rule represents a rule as defined in the language. Rules define the
	// content of documents that represent policy decisions.
	Rule struct {
		Head        *Head          `json:"head"`
		Body        Body           `json:"body"`
		Else        *Rule          `json:"else,omitempty"`
		Location    *Location      `json:"location,omitempty"`
		Annotations []*Annotations `json:"annotations,omitempty"`

		// Module is a pointer to the module containing this rule. If the rule
		// was NOT created while parsing/constructing a module, this should be
		// left unset. The pointer is not included in any standard operations
		// on the rule (e.g., printing, comparison, visiting, etc.)
		Module *Module `json:"-"`

		Default       bool `json:"default,omitempty"`
		generatedBody bool
	}

	// Head represents the head of a rule.
	Head struct {
		Name      Var       `json:"name,omitempty"`
		Reference Ref       `json:"ref,omitempty"`
		Args      Args      `json:"args,omitempty"`
		Key       *Term     `json:"key,omitempty"`
		Value     *Term     `json:"value,omitempty"`
		Location  *Location `json:"location,omitempty"`
		Assign    bool      `json:"assign,omitempty"`

		keywords       ruleHeadKeyword
		generatedValue bool
	}
````

注释：`Rule` 保存规则头 `Head`、规则体 `Body`、可选的 `Else` 链、源码位置、注解和所属模块指针；`Default` 是独立布尔字段，`Module` 不参与打印/比较/访问。`Head` 区分 `Name`/`Reference`、函数参数 `Args`、多值规则的 `Key`、单值规则的 `Value`、`Assign` 标志以及内部关键字标记，后续 `RuleKind` 与冲突检查都以这些字段为依据。

原文件 `v1/ast/policy.go` L832-851：
````go
type RuleKind byte

const (
	SingleValue = iota
	MultiValue
)

// RuleKind returns the type of rule this is
func (head *Head) RuleKind() RuleKind {
	// NOTE(sr): This is bit verbose, since the key is irrelevant for single vs
	//           multi value, but as good a spot as to assert the invariant.
	switch {
	case head.Value != nil:
		return SingleValue
	case head.Key != nil:
		return MultiValue
	default:
		panic("unreachable")
	}
}
````

注释：`Head.RuleKind()` 以 `Value != nil` 判为 `SingleValue`，以 `Key != nil` 判为 `MultiValue`，两者皆空则触发 `panic("unreachable")`。前面的 `RuleDocKind` 片段还区分 complete/partial set/partial object 文档形态；这里的种类划分直接影响规则冲突检查与求值路径选择。

原文件 `v1/ast/parser.go` L140-169：
````go
// ParserOptions defines the options for parsing Rego statements.
type ParserOptions struct {
	Capabilities      *Capabilities
	ProcessAnnotation bool
	AllFutureKeywords bool
	FutureKeywords    []string
	SkipRules         bool
	// DropLocations drops locations from parsed modules.
	DropLocations bool
	// RegoVersion is the version of Rego to parse for.
	RegoVersion RegoVersion
}

// EffectiveRegoVersion returns the effective RegoVersion to use for parsing.
func (po *ParserOptions) EffectiveRegoVersion() RegoVersion {
	if po.RegoVersion == RegoUndefined {
		return DefaultRegoVersion
	}
	return po.RegoVersion
}

// NewParser creates and initializes a Parser.
func NewParser() *Parser {
	p := &Parser{
		s:                 &state{},
		po:                ParserOptions{},
		maxRecursionDepth: DefaultMaxParsingRecursionDepth,
	}
	return p
}
````

注释：`ParserOptions` 集中了能力集、注解处理、future 关键字、跳过规则、丢弃位置以及 Rego 版本等解析开关；`EffectiveRegoVersion` 在字段为 `RegoUndefined` 时回落到 `DefaultRegoVersion`（即 v1）。`NewParser` 仅初始化解析状态与默认最大递归深度，具体版本与 future 关键字随后由选项 `With...` 注入。

原文件 `v1/ast/parser.go` L890-934：
````go
func (p *Parser) parseRules() []*Rule {

	var rule Rule
	rule.SetLoc(p.s.Loc())

	// This allows keywords in the first var term of the ref
	_ = scanAheadRef(p)

	if p.s.tok == tokens.Default {
		p.scan()
		rule.Default = true
		_ = scanAheadRef(p)
	}

	if p.s.tok != tokens.Ident {
		if rule.Default {
			p.errKeywordRuleName(true)
		}
		return nil
	}

	usesContains := false
	if rule.Head, usesContains = p.parseHead(rule.Default); rule.Head == nil {
		return nil
	}

	if usesContains {
		rule.Head.keywords |= ruleHeadKeywordContains
	}

	if rule.Default {
		if !p.validateDefaultRuleValue(&rule) {
			return nil
		}

		if len(rule.Head.Args) > 0 {
			if !p.validateDefaultRuleArgs(&rule) {
				return nil
			}
		}

		rule.Location.Text = p.s.Text(rule.Location.Offset, p.s.lastEnd)
		rule.Body = implicitTrueBody(rule.Location)
		return []*Rule{&rule}
	}
````

注释：`parseRules` 在词法 token 为 `default` 时先置 `rule.Default = true` 再解析规则头；非 `default` 的非标识符规则名会报错。`parseHead` 返回 `usesContains` 后，普通规则继续处理 `if` 或 `{...}` 规则体；`default` 规则则校验取值与参数是否满足默认规则约束，把规则体设为隐式 `true` 并立即返回。默认规则的 `Body` 因此总是隐式真，不执行用户规则体。

原文件 `v1/ast/parser.go` L936-973：
````go
	// back-compat with `p[x] { ... }``
	hasIf := p.s.tok == tokens.If

	// p[x] if ...  becomes a single-value rule p[x]
	if hasIf && !usesContains && len(rule.Head.Ref()) == 2 {
		v := rule.Head.Ref()[1]
		_, isRef := v.Value.(Ref)
		if (!v.IsGround() || isRef) && len(rule.Head.Args) == 0 {
			rule.Head.Key = rule.Head.Ref()[1]
		}

		if rule.Head.Value == nil {
			rule.Head.generatedValue = true
			rule.Head.Value = BooleanTerm(true).SetLocation(rule.Head.Location)
		} else {
			// p[x] = y if  becomes a single-value rule p[x] with value y, but needs name for compat
			v, ok := rule.Head.Ref()[0].Value.(Var)
			if !ok {
				return nil
			}
			rule.Head.Name = v
		}
	}

	// p[x]         becomes a multi-value rule p
	if !hasIf && !usesContains &&
		len(rule.Head.Args) == 0 && // not a function
		len(rule.Head.Ref()) == 2 { // ref like 'p[x]'
		v, ok := rule.Head.Ref()[0].Value.(Var)
		if !ok {
			return nil
		}
		rule.Head.Name = v
		rule.Head.Key = rule.Head.Ref()[1]
		if rule.Head.Value == nil {
			rule.Head.SetRef(rule.Head.Ref()[:len(rule.Head.Ref())-1])
		}
	}
````

注释：这段兼容逻辑处理旧式 `p[x] if ...` 与 `p[x] { ... }`：带 `if` 且规则头引用长度为 2、键非 ground 时，把第二段提升为 `Head.Key` 并补一个生成的 `true` 值，从而归为单值规则；不带 `if` 且无参数时则把 `p[x]` 改写为多值规则并回退引用。它解释了 v0 写法在 v1 解析器下如何仍被规范化，同时保留旧有 `Name`/`Ref` 语义。

原文件 `v1/ast/parser.go` L975-1023：
````go
	switch {
	case hasIf:
		rule.Head.keywords |= ruleHeadKeywordIf
		p.scan()
		s := p.save()

		// Only a set term with a leading '{' is ambiguous with a body;
		// e.g.: 'not {...}' and 'set()' parses to a set literal, but have no ambiguous leading '{'
		leadingBrace := p.s.tok == tokens.LBrace

		if expr := p.parseLiteral(); expr != nil {
			// NOTE(sr): set literals are never false or undefined, so parsing this as
			//  p if { true }
			//       ^^^^^^^^ set of one element, `true`
			// isn't valid.
			isSetLiteral := false
			if t, ok := expr.Terms.(*Term); ok && leadingBrace {
				_, isSetLiteral = t.Value.(Set)
			}
			// expr.Term is []*Term or Every
			if !isSetLiteral {
				rule.Body.Append(expr)
				break
			}
		}

		if !leadingBrace {
			// Without a leading '{' there is no '{ BODY }' rule body to fall back to,
			// so the literal's own error is the useful one; restoring would drop it.
			return nil
		}

		// parsing as literal didn't work out, expect '{ BODY }'
		p.restore(s)
		fallthrough

	case p.s.tok == tokens.LBrace:
		p.scan()
		if rule.Body = p.parseBody(tokens.RBrace); rule.Body == nil {
			return nil
		}
		p.scan()

	case usesContains:
		rule.Body = implicitTrueBody(rule.Location)
		rule.generatedBody = true
		rule.Location = rule.Head.Location

		return []*Rule{&rule}
````

注释：`if` 分支先尝试把后续内容解析为字面量，借此区分 `{...}` 集合字面量与规则体；必要时恢复状态并按 `{ BODY }` 解析。`contains` 分支使用隐式 `true` 规则体并标记 `generatedBody`，设置规则位置后提前返回。没有合法后续 token 的规则在 `default` 分支返回 `nil`，由上层记录解析错误。

原文件 `v1/ast/parser.go` L1212-1228：
````go
	name := head.Ref().String()

	switch p.s.tok {
	case tokens.Contains: // NOTE: no Value for `contains` heads, we return here
		// Catch error case of using 'contains' with a function definition rule head.
		if head.Args != nil {
			p.illegal("the contains keyword can only be used with multi-value rule definitions (e.g., %s contains <VALUE> { ... })", name)
		}
		p.scan()
		head.Key = p.parseTermInfixCall()
		if head.Key == nil {
			p.illegal("expected rule key term (e.g., %s contains <VALUE> { ... })", name)
		}
		return head, true

	case tokens.Unify:
		p.scan()
````

注释：规则头读取完成后遇到 `contains` 时，要求规则头没有函数参数，随后解析集合元素并写入 `Head.Key`，返回 `usesContains = true`；若 `contains` 后缺少合法键项则报错。该分支没有设置 `Head.Value`，因此后续按 `MultiValue`/集合规则处理。

原文件 `v1/ast/parser.go` L1234-1258：
````go
	case tokens.Assign:
		p.scan()
		head.Assign = true
		head.Value = p.parseTermInfixCall()
		if head.Value == nil {
			switch {
			case len(head.Args) > 0:
				p.illegal("expected function value term (e.g., %s(...) := <VALUE> { ... })", name)
			case head.Key != nil:
				p.illegal("expected partial rule value term (e.g., %s[...] := <VALUE> { ... })", name)
			case defaultRule:
				p.illegal("expected default rule value term (e.g., default %s := <VALUE>)", name)
			default:
				p.illegal("expected rule value term (e.g., %s := <VALUE> { ... })", name)
			}
		}
	}

	if head.Value == nil && head.Key == nil {
		if len(head.Ref()) != 2 || len(head.Args) > 0 {
			head.generatedValue = true
			head.Value = BooleanTerm(true).SetLocation(head.Location)
		}
	}
	return head, false
````

注释：遇到 `:=` 时把 `Head.Assign` 置真并解析规则值；若缺少值，则按函数、部分规则、默认规则、普通规则四种上下文给出不同的语法提示。最后当 `Value` 与 `Key` 都为空且规则头不是二段引用或带有参数时，补上生成的 `true` 值与 `generatedValue` 标记，使 `allow if ...` 这类布尔规则获得确定值。

原文件 `v1/ast/parser.go` L1429-1489：
````go
func (p *Parser) parseLiteralExpr(negated bool, notLoc *Location) *Expr {
	s := p.save()

	// Negated parenthesized group: `not (a or b)`. The parens are an operand of
	// `not`, so any `{...}` inside is a body.
	if negated && p.notBodies && p.s.tok == tokens.LParen {
		if body, explicit, _, committed := p.parseLogicalGroup(true, "not "); committed {
			if body == nil {
				return nil
			}

			spanned := p.extendLoc(notLoc)
			not := NewExpr(&Not{Body: body, ExplicitBody: explicit, Location: spanned}).SetLocation(spanned)

			return p.foldLogicalTail(NewBody(not), false, spanned)
		}
	}

	expr := p.parseExpr()
	if expr != nil {
		var withLoc *Location
		if p.s.tok == tokens.With {
			withLoc = p.s.Loc()
			if expr.With = p.parseWith(); expr.With == nil {
				return nil
			}
		}

		if p.isFutureKeyword("every") {
			// If we find a plain `every` identifier, attempt to parse an every expression,
			// add hint if it succeeds.
			if term, ok := expr.Terms.(*Term); ok && Var("every").Equal(term.Value) {
				var hint bool
				t := p.save()
				p.restore(s)
				if expr := p.futureParser().parseEvery(); expr != nil {
					_, hint = expr.Terms.(*Every)
				}
				p.restore(t)
				if hint {
					p.hint("`import future.keywords.every` for `every x in xs { ... }` expressions")
				}
			}
		}

		if negated && p.notBodies {
			// Move 'with' statement to outer not expr
			w := expr.With
			expr.With = nil

			var spanned *Location
			if notLoc != nil {
				// Extend the location to also include the 'not ' prefix
				spanned = p.extendLoc(notLoc)
			}

			expr = NewExpr(&Not{Body: NewBody(expr), Location: spanned}).SetLocation(spanned)
			expr.With = w
		} else {
			expr.Negated = negated
		}
````

注释：`parseLiteralExpr` 处理 `not` 与 `with`：明确启用 `notBodies` 时，`not (...)` 会被解析成带独立规则体的 `Not` 表达式；普通表达式解析后先吸收 `with` 修饰，再为 `every` 标识符探测 future 解析器并给出导入提示。若处于 `notBodies` 且外层为否定，则把 `with` 提升到新的 `Not` 节点外层；否则设置 `Negated` 标记。末尾对 `and`/`or` 逻辑链做错误拦截与解析。

原文件 `v1/ast/parser_ext.go` L471-498：
````go
// ParseModule returns a parsed Module object.
// For details on Module objects and their fields, see policy.go.
// Empty input will return nil, nil.
func ParseModule(filename, input string) (*Module, error) {
	return ParseModuleWithOpts(filename, input, ParserOptions{})
}

// ParseModuleWithOpts returns a parsed Module object, and has an additional input ParserOptions
// For details on Module objects and their fields, see policy.go.
// Empty input will return nil, nil.
func ParseModuleWithOpts(filename, input string, popts ParserOptions) (*Module, error) {
	stmts, comments, err := ParseStatementsWithOpts(filename, input, popts)
	if err != nil {
		return nil, err
	}
	mod, err := parseModule(filename, stmts, comments, popts.RegoVersion)
	// Without annotations, a compile may still attach some, changing the keys.
	if err == nil && popts.ProcessAnnotation {
		setSourceKeys(mod, popts.DropLocations)
	}
	if err == nil && popts.DropLocations {
		if len(mod.Annotations) == 0 { // attached later, by the statements recorded now
			recordMetadata(mod)
		}
		dropLocations(mod)
	}
	return mod, err
}
````

注释：`ParseModule` 是使用默认选项解析模块的便捷入口；`ParseModuleWithOpts` 先解析语句与注释，再按 `RegoVersion` 组装模块。启用 `ProcessAnnotation` 时设置源码键；启用 `DropLocations` 时可能在丢弃位置前记录元数据，最后执行位置清理。该入口是 loader 与 bundle 编译模块时使用的公共解析边界。

原文件 `v1/ast/compile.go` L200-280：
````go
const (
	StageResolveRefs                StageID = "ResolveRefs"
	StageCheckUnusedImports         StageID = "CheckUnusedImports"
	StageInitLocalVarGen            StageID = "InitLocalVarGen"
	StageRewriteRuleHeadRefs        StageID = "RewriteRuleHeadRefs"
	StageCheckKeywordOverrides      StageID = "CheckKeywordOverrides"
	StageCheckDuplicateImports      StageID = "CheckDuplicateImports"
	StageRemoveImports              StageID = "RemoveImports"
	StageSetModuleTree              StageID = "SetModuleTree"
	StageSetRuleTree                StageID = "SetRuleTree"
	StageRewriteLocalVars           StageID = "RewriteLocalVars"
	StageRewriteTemplateStrings     StageID = "RewriteTemplateStrings"
	StageCheckVoidCalls             StageID = "CheckVoidCalls"
	StageRewritePrintCalls          StageID = "RewritePrintCalls"
	StageRewriteExprTerms           StageID = "RewriteExprTerms"
	StageParseMetadataBlocks        StageID = "ParseMetadataBlocks"
	StageSetAnnotationSet           StageID = "SetAnnotationSet"
	StageRewriteRegoMetadataCalls   StageID = "RewriteRegoMetadataCalls"
	StageSetGraph                   StageID = "SetGraph"
	StageRewriteComprehensionTerms  StageID = "RewriteComprehensionTerms"
	StageRewriteRefsInHead          StageID = "RewriteRefsInHead"
	StageRewriteWithValues          StageID = "RewriteWithValues"
	StageCheckRuleConflicts         StageID = "CheckRuleConflicts"
	StageCheckUndefinedFuncs        StageID = "CheckUndefinedFuncs"
	StageCheckSafetyRuleHeads       StageID = "CheckSafetyRuleHeads"
	StageCheckSafetyRuleBodies      StageID = "CheckSafetyRuleBodies"
	StageRewriteEquals              StageID = "RewriteEquals"
	StageRewriteDynamicTerms        StageID = "RewriteDynamicTerms"
	StageRewriteTestRulesForTracing StageID = "RewriteTestRulesForTracing"
	StageCheckRecursion             StageID = "CheckRecursion"
	StageCheckTypes                 StageID = "CheckTypes"
	StageCheckUnsafeBuiltins        StageID = "CheckUnsafeBuiltins"
	StageCheckDeprecatedBuiltins    StageID = "CheckDeprecatedBuiltins"
	StageBuildRuleIndices           StageID = "BuildRuleIndices"
	StageBuildComprehensionIndices  StageID = "BuildComprehensionIndices"
	StageBuildRequiredCapabilities  StageID = "BuildRequiredCapabilities"

	// These only exist in the [ast.QueryCompiler]:
	StageCheckSafety StageID = "CheckSafety"
)

// AllStages returns the complete list of compiler stages in execution order.
func AllStages() []StageID {
	return []StageID{
		StageResolveRefs,
		StageCheckUnusedImports,
		StageInitLocalVarGen,
		StageRewriteRuleHeadRefs,
		StageCheckKeywordOverrides,
		StageCheckDuplicateImports,
		StageRemoveImports,
		StageSetModuleTree,
		StageSetRuleTree,
		StageRewriteLocalVars,
		StageRewriteTemplateStrings,
		StageCheckVoidCalls,
		StageRewritePrintCalls,
		StageRewriteExprTerms,
		StageParseMetadataBlocks,
		StageSetAnnotationSet,
		StageRewriteRegoMetadataCalls,
		StageSetGraph,
		StageRewriteComprehensionTerms,
		StageRewriteRefsInHead,
		StageRewriteWithValues,
		StageCheckRuleConflicts,
		StageCheckUndefinedFuncs,
		StageCheckSafetyRuleHeads,
		StageCheckSafetyRuleBodies,
		StageRewriteEquals,
		StageRewriteDynamicTerms,
		StageRewriteTestRulesForTracing,
		StageCheckRecursion,
		StageCheckTypes,
		StageCheckUnsafeBuiltins,
		StageCheckDeprecatedBuiltins,
		StageBuildRuleIndices,
		StageBuildComprehensionIndices,
		StageBuildRequiredCapabilities,
	}
}
````

注释：常量区列出编译流水线的全部 `StageID`，`AllStages()` 按执行顺序返回它们：从解析引用、导入检查、局部变量与模板字符串改写，到注解、图、冲突与安全检查，再到类型检查、不安全/弃用内置检查、规则与推导索引、所需能力构建。源码注释提醒这些标识不保证跨版本稳定，但顺序决定编译错误的出现层次与索引构建时机。

原文件 `v1/ast/compile.go` L687-715：
````go
// Compile runs the compilation process on the input modules. The compiled
// version of the modules and associated data structures are stored on the
// compiler. If the compilation process fails for any reason, the compiler will
// contain a slice of errors.
func (c *Compiler) Compile(modules map[string]*Module) {

	c.init()
	c.compileModules(modules)
}

func (c *Compiler) compileModules(modules map[string]*Module) {
	c.Modules = make(map[string]*Module, len(modules))
	c.sorted = util.KeysSorted(modules)

	if c.keepModules {
		c.parsedModules = make(map[string]*Module, len(modules))
	} else {
		c.parsedModules = nil
	}

	for k, v := range modules {
		c.Modules[k] = v.Copy()
		if c.parsedModules != nil {
			c.parsedModules[k] = v
		}
	}

	c.compile()
}
````

注释：`Compile` 先调用 `init` 初始化能力、内置函数表、类型环境与阶段跳过策略，再进入 `compileModules`。后者为每个输入模块调用 `Copy()` 存入 `c.Modules`，并仅在 `keepModules` 时保留原始模块到 `parsedModules`；因此编译器内部修改不会反向污染调用方传入的模块，排序后的文件名用于确定性遍历。

原文件 `v1/ast/compile.go` L1701-1734：
````go
func (c *Compiler) checkRuleConflicts() {
	rw := rewriteVarsInRef(c.RewrittenVars)

	c.RuleTree.DepthFirst(func(node *TreeNode) bool {
		if len(node.Values) == 0 {
			return false // go deeper
		}

		rules := node.Values
		if len(rules) == 0 {
			return true // ?? right
		}
		kinds := make(map[RuleKind]struct{}, len(rules))
		completeRules := 0
		partialRules := 0
		// `p contains x` (set) vs `p[k] contains v` (object of sets): a mix is a conflict.
		var hasMultiValueSet bool
		var hasMultiValueObject bool
		arities := make(map[int]struct{}, len(rules))
		name := ""
		var conflicts []ruleRef
		defaultRules := make([]*Rule, 0)

		for _, rule := range rules {
			r := rule
			ref := r.Ref()
			name = rw(ref.CopyNonGround()).String() // varRewriter operates in-place
			kind := r.Head.RuleKind()
			kinds[kind] = struct{}{}
			arities[len(r.Head.Args)] = struct{}{}
			if r.Default {
				defaultRules = append(defaultRules, r)
			}

````

注释：`checkRuleConflicts` 按 `RuleTree` 深度优先遍历，为同一路径下的规则聚合名称、`RuleKind`、参数个数、默认规则列表以及单值/多值 ground 规则计数；它把同一节点上混用规则种类、参数个数、complete 与 partial、集合与对象多值形态的情况交由后面的分支报错。这里先收集 `defaultRules`，供随后检查多个默认规则或默认规则与其他规则冲突使用。

原文件 `v1/ast/compile.go` L1919-1951：
````go
func (c *Compiler) checkSafetyRuleBodies() {
	vis := varVisitorPool.Get()

	for _, name := range c.sorted {
		scopes := ruleScopes{module: c.Modules[name]}
		for _, rule := range c.Modules[name].Rules {
			WalkRules(rule, func(r *Rule) bool {
				vis = vis.Clear()
				// vis.vars == safe
				vis.vars.Update(ReservedVars)
				if len(r.Head.Args) > 0 {
					vis.WithParams(VarVisitorParams{SkipWildcardVars: true}).WalkArgs(r.Head.Args)
				}
				r.Body = c.checkBodySafety(vis.vars, r.Body, r, &scopes)
				return false
			})
		}
	}

	varVisitorPool.Put(vis)
}

func (c *Compiler) checkBodySafety(safe VarSet, b Body, r *Rule, scopes *ruleScopes) Body {
	reordered, unsafe := reorderBodyForSafety(c.builtins, c.GetArity, safe, b)
	if len(unsafe) == 0 {
		return reordered
	}
	if errs := safetyErrorSlice(unsafe, c.RewrittenVars, scopes.scope(r)); len(errs) > 0 {
		c.err(errs...)
		return b
	}
	return reordered
}
````

注释：`checkSafetyRuleBodies` 对每个模块的每条规则先以 `ReservedVars` 和规则头参数初始化安全变量集合，再调用 `reorderBodyForSafety` 在保持语义的前提下重排表达式，尽可能把未绑定变量变为可绑定；若仍存在不安全变量，则通过 `safetyErrorSlice` 记录错误并保留原规则体。该阶段保证编译通过后按从左到右求值时变量能安全绑定。

原文件 `v1/ast/compile.go` L1953-1993：
````go
// checkSafetyRuleHeads ensures that variables appearing in the head of a
// rule also appear in the body.
func (c *Compiler) checkSafetyRuleHeads() {
	vis, hvs := varVisitorPool.Get(), varVisitorPool.Get()

	for _, name := range c.sorted {
		m := c.Modules[name]
		scopes := ruleScopes{module: m}
		WalkRules(m, func(r *Rule) bool {
			if headMayHaveVars(r.Head) {
				vis.Clear().WithParams(SafetyCheckVisitorParams).WalkBody(r.Body)
				if len(r.Head.Args) > 0 {
					vis.WithParams(VarVisitorParams{}).WalkArgs(r.Head.Args)
				}

				hvs.Clear().WithParams(VarVisitorParams{SkipRefHead: true}).Walk(r.Head)

				if hvs.vars.DiffCount(vis.vars) > 0 {
					unsafe := hvs.vars.Diff(vis.vars)
					for v := range unsafe {
						// vars is keyed by the original name, so the location must be
						// read before v is replaced with the rewritten one -- otherwise
						// the lookup misses and the error is reported without a location.
						loc := hvs.vars[v].Location
						if w, ok := c.RewrittenVars[v]; ok {
							v = w
						}
						if !v.IsGenerated() {
							if !c.err(NewError(UnsafeVarErr, loc, "var %v is unsafe%v", v, scopes.scope(r))) {
								return true
							}
						}
					}
				}
			}
			return false
		})
	}

	varVisitorPool.Put(vis, hvs)
}
````

注释：`checkSafetyRuleHeads` 只检查规则头可能出现变量的规则：它收集规则体与参数中出现的变量作为安全集，再收集规则头中的变量（跳过引用头），用差集找出未在规则体绑定的变量，并报告 `rego_unsafe_var_error`（消息含 `var ... is unsafe`）。生成变量被忽略，重写后的变量名映射回原始位置后再报错。

原文件 `v1/ast/compile.go` L2402-2474：
````go
func (c *Compiler) init() {
	if c.initialized {
		return
	}

	if defaultModuleLoader != nil {
		if c.moduleLoader == nil {
			c.moduleLoader = defaultModuleLoader
		} else {
			first := c.moduleLoader
			c.moduleLoader = func(res map[string]*Module) (map[string]*Module, error) {
				res0, err := first(res)
				if err != nil {
					return nil, err
				}
				res1, err := defaultModuleLoader(res)
				if err != nil {
					return nil, err
				}
				// merge res1 into res0, based on module "file" names, to avoid clashes
				for k, v := range res1 {
					if _, ok := res0[k]; !ok {
						res0[k] = v
					}
				}
				return res0, nil
			}
		}
	}

	if c.capabilities == nil {
		c.capabilities = CapabilitiesForThisVersion()
	}

	c.builtins = make(map[string]*Builtin, len(c.capabilities.Builtins)+len(c.customBuiltins))
	for _, bi := range c.capabilities.Builtins {
		c.builtins[bi.Name] = bi
		if bi.IsDeprecated() {
			c.deprecatedBuiltinsMap[bi.Name] = struct{}{}
		}
	}

	maps.Copy(c.builtins, c.customBuiltins)

	// Load the global input schema if one was provided.
	if c.schemaSet != nil {
		if schema := c.schemaSet.Get(SchemaRootRef); schema != nil {
			tpe, err := loadSchema(schema, c.capabilities.AllowNet)
			if err != nil {
				if !c.err(newErrorString(TypeErr, nil, err.Error())) {
					return
				}
			} else {
				c.inputType = tpe
			}
		}
	}

	c.TypeEnv = newTypeChecker().
		WithSchemaSet(c.schemaSet).
		WithInputType(c.inputType).
		Env(c.builtins)

	// Configure default stage skips based on existing configuration
	if c.evalMode == EvalModeIR {
		c.WithSkipStages(StageBuildRuleIndices, StageBuildComprehensionIndices)
	}
	if c.allowUndefinedFuncCalls {
		c.WithSkipStages(StageCheckUndefinedFuncs, StageCheckSafetyRuleBodies)
	}

	c.initialized = true
}
````

注释：`Compiler.init` 负责一次性初始化：合并默认与自定义模块加载器，在未指定时采用 `CapabilitiesForThisVersion()`，构建内置函数表并记录弃用内置，加载全局 input schema 到类型系统，最后用 `newTypeChecker()` 配置 schema、input 类型和内置函数生成 `TypeEnv`。IR 求值模式跳过规则与推导索引阶段；允许未定义函数调用时跳过未定义函数与规则体安全检查，这两个开关会改变后续阶段集合。

原文件 `v1/ast/compile.go` L2646-2705：
````go
func (c *Compiler) resolveAllRefs() {
	exports := c.getExports()
	c.unusedImports = nil

	globals := make(map[Var]*usedRef, 32)

	for _, name := range c.sorted {
		mod := c.Modules[name]
		ruleExports, _ := exports.Get(mod.Package.Path)

		clear(globals)
		storeGlobals(mod.Package, ruleExports, mod.Imports, globals)

		WalkRules(mod, func(rule *Rule) bool {
			err := resolveRefsInRule(globals, rule)
			if err != nil {
				return c.err(newErrorString(CompileErr, rule.Location, err.Error()))
			}
			return false
		})

		if c.strict { // collect unused imports, reported by the CheckUnusedImports stage
			for _, imp := range mod.Imports {
				path := imp.Path.Value.(Ref)
				if FutureRootDocument.Equal(path[0]) || RegoRootDocument.Equal(path[0]) {
					continue // ignore future and rego imports
				}

				for v, u := range globals {
					if v == imp.Name() && !u.used {
						c.unusedImports = append(c.unusedImports, imp)
					}
				}
			}
		}
	}

	if c.moduleLoader != nil {
		parsed, err := c.moduleLoader(c.Modules)
		if err != nil {
			c.err(newErrorString(CompileErr, nil, err.Error()))
			return
		}

		if len(parsed) == 0 {
			return
		}

		for id, module := range parsed {
			c.Modules[id] = module.Copy()
			c.sorted = append(c.sorted, id)
			if c.parsedModules != nil {
				c.parsedModules[id] = module
			}
		}

		slices.Sort(c.sorted)
		c.resolveAllRefs()
	}
}
````

注释：`resolveAllRefs` 计算各包导出，逐模块建立全局符号表（包本身、规则导出、导入别名），再遍历规则解析引用；strict 模式会收集未被使用且不属于 `future`/`rego` 根的导入，供后续 `CheckUnusedImports` 报告。若存在 `moduleLoader`，它可在解析后追加模块并递归重新解析；错误附带规则位置并转为 `CompileErr`。

原文件 `v1/ast/term.go` L52-137：
````go
// Value declares the common interface for all Term values. Every kind of Term value
// in the language is represented as a type that implements this interface:
//
// - Null, Boolean, Number, String
// - Object, Array, Set
// - Variables, References
// - Array, Set, and Object Comprehensions
// - Calls
// - Template Strings
type Value interface {
	Compare(other Value) int      // Compare returns <0, 0, or >0 if this Value is less than, equal to, or greater than other, respectively.
	Find(path Ref) (Value, error) // Find returns value referred to by path or an error if path is not found.
	Hash() int                    // Returns hash code of the value.
	IsGround() bool               // IsGround returns true if this value is not a variable or contains no variables.
	String() string               // String returns a human readable string representation of the value.

	StringLengther // All Values must be able to report their string length during optimization.
}

// InterfaceToValue converts a native Go value x to a Value.
func InterfaceToValue(x any) (Value, error) {
	switch x := x.(type) {
	case Value:
		return x, nil
	case nil:
		return NullValue, nil
	case bool:
		return internedBooleanValue(x), nil
	case json.Number:
		if interned := InternedIntNumberTermFromString(string(x)); interned != nil {
			return interned.Value, nil
		}
		return NumberChecked(string(x))
	case int:
		return InternedValueOr(x, newIntNumberValue), nil
	case int64:
		return InternedValueOr(x, newInt64NumberValue), nil
	case uint64:
		return InternedValueOr(x, newUint64NumberValue), nil
	case float64:
		return floatNumber(x), nil
	case string:
		return internedStringValue(x), nil
	case []any:
		r := util.NewPtrSlice[Term](len(x))
		for i, e := range x {
			e, err := InterfaceToValue(e)
			if err != nil {
				return nil, err
			}
			r[i].Value = e
		}
		return NewArray(r...), nil
	case []string:
		r := util.NewPtrSlice[Term](len(x))
		for i, e := range x {
			r[i].Value = internedStringValue(e)
		}
		return NewArray(r...), nil
	case map[string]any:
		kvs := util.NewPtrSlice[Term](len(x) * 2)
		idx := 0
		for k, v := range x {
			kvs[idx].Value = internedStringValue(k)
			v, err := InterfaceToValue(v)
			if err != nil {
				return nil, err
			}
			kvs[idx+1].Value = v
			idx += 2
		}
		tuples := make([][2]*Term, len(kvs)/2)
		for i := 0; i < len(kvs); i += 2 {
			tuples[i/2] = *(*[2]*Term)(kvs[i : i+2])
		}
		return NewObject(tuples...), nil
	case map[string]string:
		return MapToObject(x, nil, InternedTerm), nil
	default:
		ptr := util.Reference(x)
		if err := util.RoundTrip(ptr); err != nil {
			return nil, fmt.Errorf("ast: interface conversion: %w", err)
		}
		return InterfaceToValue(*ptr)
	}
}
````

注释：`Value` 接口约束所有 AST 值的共同能力：比较、按引用查找、哈希、判断 ground 与格式化；`InterfaceToValue` 把 Go 原生值转换为 AST 值，对已有 `Value` 直接返回，对 nil、布尔、数字、字符串使用内部驻留优化，对切片与映射递归构造数组/对象，其他类型先经 JSON 往返转为通用结构后重试。它说明外部 input 在进入求值前会被规范化为 AST 值，且失败会返回 JSON 转换错误。

原文件 `v1/ast/unify.go` L31-101：
````go
// Unify returns a set of variables that will be unified when the equality expression defined by
// terms a and b is evaluated. The unifier assumes that variables in the VarSet safe are already
// unified.
func Unify(safe VarSet, a *Term, b *Term) VarSet {
	u := &unifier{
		safe:    safe,
		unified: VarSet{},
		unknown: map[Var]VarSet{},
	}
	u.unify(a, b)
	return u.unified
}

type unifier struct {
	safe    VarSet
	unified VarSet
	unknown map[Var]VarSet
}

func (u *unifier) isSafe(x Var) bool {
	return u.safe.Contains(x) || u.unified.Contains(x)
}

func (u *unifier) unify(a *Term, b *Term) {

	switch a := a.Value.(type) {

	case Var:
		switch b := b.Value.(type) {
		case Var:
			if u.isSafe(b) {
				u.markSafe(a)
			} else if u.isSafe(a) {
				u.markSafe(b)
			} else {
				u.markUnknown(a, b)
				u.markUnknown(b, a)
			}
		case *Array, Object:
			u.unifyAll(a, b)
		case Ref:
			if isRefSafe(b, u.safe) {
				u.markSafe(a)
			}
		case Call:
			if isCallSafe(b, u.safe) {
				u.markSafe(a)
			}
		default:
			u.markSafe(a)
		}

	case Ref:
		if isRefSafe(a, u.safe) {
			switch b := b.Value.(type) {
			case Var:
				u.markSafe(b)
			case *Array, Object:
				u.markAllSafe(b)
			}
		}

	case Call:
		if isCallSafe(a, u.safe) {
			switch b := b.Value.(type) {
			case Var:
				u.markSafe(b)
			case *Array, Object:
				u.markAllSafe(b)
			}
		}
````

注释：`Unify` 在安全集 `safe` 基础上计算等式两侧会合并的变量集：若一侧是变量且另一侧已安全或常量，就把变量标为安全；若两侧均未定则记录相互依赖；对数组、对象、推导式、引用和调用只在可判定安全时批量标记内部变量，并且仅当两侧集合长度一致时递归元素。它是编译期变量安全分析与重排使用的一致性工具，不等同于运行期 topdown 的合一循环。

原文件 `v1/ast/check.go` L23-84：
````go
// typeChecker implements type checking on queries and rules. Errors are
// accumulated on the typeChecker so that a single run can report multiple
// issues.
type typeChecker struct {
	builtins            map[string]*Builtin
	required            *Capabilities
	errs                Errors
	varRewriter         varRewriter
	ss                  *SchemaSet
	allowNet            []string
	input               types.Type
	allowUndefinedFuncs bool
	schemaTypes         map[string]types.Type
	dependentsResolver  dependentsResolver
	withTrees           map[string]*typeTreeNode
	replacedRules       func() map[*Rule]struct{}
	replaced            map[*Rule]struct{}
}

// newTypeChecker returns a new typeChecker object that has no errors.
func newTypeChecker() *typeChecker {
	return &typeChecker{}
}

func (tc *typeChecker) newEnv(exist *TypeEnv) *TypeEnv {
	if exist != nil {
		env := exist.wrap()
		// The wrapped environment would otherwise inherit exist's checker
		// factory, which may have been built with a different configuration
		// than tc -- the compiler seeds Compiler.TypeEnv from a bare checker,
		// for one. Comprehension bodies are typed lazily through this factory,
		// so it has to reflect the checker that is running now.
		env.newChecker = tc.copyForEnv
		return env
	}
	env := newTypeEnv(tc.copy)
	if tc.input != nil {
		env.tree.Put(InputRootRef, tc.input)
	}
	return env
}

// copyForEnv returns a checker for typing the closures an environment is asked
// about. It drops the required-capabilities accumulator: environments outlive
// the compilation that produced them, and the builtins in those closures are
// already recorded by checkClosures.
func (tc *typeChecker) copyForEnv() *typeChecker {
	return tc.copy().WithRequiredCapabilities(nil)
}

func (tc *typeChecker) copy() *typeChecker {
	return newTypeChecker().
		WithVarRewriter(tc.varRewriter).
		WithSchemaSet(tc.ss).
		WithSchemaTypes(tc.schemaTypes).
		WithAllowNet(tc.allowNet).
		WithInputType(tc.input).
		WithAllowUndefinedFunctionCalls(tc.allowUndefinedFuncs).
		WithBuiltins(tc.builtins).
		WithDependentsResolver(tc.dependentsResolver).
		WithRequiredCapabilities(tc.required)
}
````

注释：`typeChecker` 汇总内置函数表、所需能力、错误切片、变量重写器、schema、网络许可、input 类型与 `with` 替换规则等状态；`newEnv` 在已有 `TypeEnv` 时包装它，并把闭包类型检查器替换为当前检查器的副本，同时把 input 根类型写入新环境；`copyForEnv` 复制的检查器丢弃所需能力累积器，避免环境长期持有编译期累积状态。

原文件 `v1/ast/errors.go` L43-111：
````go
const (
	// ParseErr indicates an unclassified parse error occurred.
	ParseErr = "rego_parse_error"

	// CompileErr indicates an unclassified compile error occurred.
	CompileErr = "rego_compile_error"

	// TypeErr indicates a type error was caught.
	TypeErr = "rego_type_error"

	// UnsafeVarErr indicates an unsafe variable was found during compilation.
	UnsafeVarErr = "rego_unsafe_var_error"

	// RecursionErr indicates recursion was found during compilation.
	RecursionErr = "rego_recursion_error"

	// FormatErr indicates an error occurred during formatting.
	FormatErr = "rego_format_error"
)

// IsError returns true if err is an AST error with code.
func IsError(code string, err error) bool {
	e, ok := err.(*Error)
	return ok && e.Code == code
}

// ErrorDetails defines the interface for detailed error messages.
type ErrorDetails interface {
	Lines() []string
}

// Error represents a single error caught during parsing, compiling, etc.
type Error struct {
	Code     string       `json:"code"`
	Message  string       `json:"message"`
	Location *Location    `json:"location,omitempty"`
	Details  ErrorDetails `json:"details,omitempty"`
}

func (e *Error) Error() string {
	var prefix string

	if e.Location != nil {
		if len(e.Location.File) > 0 {
			prefix += e.Location.File + ":" + strconv.Itoa(e.Location.Row)
		} else {
			prefix += strconv.Itoa(e.Location.Row) + ":" + strconv.Itoa(e.Location.Col)
		}
	}

	sb := strings.Builder{}
	if len(prefix) > 0 {
		sb.WriteString(prefix)
		sb.WriteString(": ")
	}

	sb.WriteString(e.Code)
	sb.WriteString(": ")
	sb.WriteString(e.Message)

	if e.Details != nil {
		for _, line := range e.Details.Lines() {
			sb.WriteString("\n\t")
			sb.WriteString(line)
		}
	}

	return sb.String()
}
````

注释：`ast` 包把错误码分为解析、编译、类型、不安全变量、递归与格式化六类，`IsError` 按 `*Error.Code` 精确匹配。`Error` 的 JSON 字段为 `code`、`message`、`location`、`details`；`Error()` 依次拼接位置、错误码、消息和详细行。`Errors` 切片在只有一个错误时输出单数文本，多错误时按数量拼接并支持按位置与消息排序。

原文件 `v1/ast/location/location.go` L13-60：
````go
// Location records a position in source code
type Location struct {
	Text   []byte `json:"-"`    // The original text fragment from the source.
	File   string `json:"file"` // The name of the source file (which may be empty).
	Row    int    `json:"row"`  // The line in the source.
	Col    int    `json:"col"`  // The column in the row.
	Offset int    `json:"-"`    // The byte offset for the location in the source.

	Tabs []int `json:"-"` // The column offsets of tabs in the source.
}

// NewLocation returns a new Location object.
func NewLocation(text []byte, file string, row int, col int) *Location {
	return &Location{Text: text, File: file, Row: row, Col: col}
}

// Equal checks if two locations are equal to each other.
func (loc *Location) Equal(other *Location) bool {
	if loc == nil || other == nil {
		return loc == other
	}
	return loc.File == other.File &&
		loc.Row == other.Row &&
		loc.Col == other.Col &&
		bytes.Equal(loc.Text, other.Text)
}

// Errorf returns a new error value with a message formatted to include the location
// info (e.g., line, column, filename, etc.)
func (loc *Location) Errorf(f string, a ...any) error {
	return errors.New(loc.Format(f, a...))
}

// Wrapf returns a new error value that wraps an existing error with a message formatted
// to include the location info (e.g., line, column, filename, etc.)
func (loc *Location) Wrapf(err error, f string, a ...any) error {
	return fmt.Errorf(loc.Format(f, a...)+": %w", err)
}

// Format returns a formatted string prefixed with the location information.
func (loc *Location) Format(f string, a ...any) string {
	if len(loc.File) > 0 {
		f = fmt.Sprintf("%v:%v: %v", loc.File, loc.Row, f)
	} else {
		f = fmt.Sprintf("%v:%v: %v", loc.Row, loc.Col, f)
	}
	return fmt.Sprintf(f, a...)
}
````

注释：`Location` 记录源码文本片段、文件名、行列、字节偏移与制表符列偏移；`Text`、`Offset` 与 `Tabs` 不序列化到 JSON。`Equal` 比较文件、行、列与文本；`Errorf`/`Wrapf` 与 `Format` 在文件名非空时输出 `file:row:`，否则输出 `row:col:`，因此同一位置对象同时服务于报错、trace 与注解定位。

