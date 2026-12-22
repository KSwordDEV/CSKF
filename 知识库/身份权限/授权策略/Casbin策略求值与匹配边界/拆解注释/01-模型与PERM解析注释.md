# 模型与 PERM 解析逐段注释

边界声明：本文仅基于固定提交的静态阅读与源码文本分析；未安装 Casbin 或其依赖，未编译、未启动上游程序，未执行任何命令、求值、测试或网络访问，所有结论均未实测。

本文围绕 PERM 元模型、断言构建、策略排序与约束校验，对 `model/`、`config/config.go`、`constant/constants.go` 与 `model/model_test.go` 下节选 26 处上游源码并逐段说明；按主题分为 6 个二级小节，每处节选使用从 1 连续编号的三级标题，标题下先给出原文标记行与代码围栏，再以中文段落讲解。所示为固定提交对象库中的原始行，节选范围已避开上游含占位标记的行；行号均按归档文件从 1 开始计数。

每个主题使用 `## 一、…` 形式的二级标题；每处节选使用 `### N. …` 三级标题并全篇连续编号，标题下为 `原文件` 加反引号包围的仓库相对路径与行号闭区间，下一行紧接代码围栏与原文，围栏后空一行附中文注释。围栏长度按节选内容中可能出现的反引号串自动加长，保证原文中的反引号不被误判为围栏结束。

返回 [专题 README](../README.md) 与 [拆解注释索引](README.md)。

## 一、模型定义、断言加载与效果配置

### 1. 模型类型、节名映射与必需节

原文件 `model/model.go` L34-55：
```go
// Model represents the whole access control model.
type Model map[string]AssertionMap

// AssertionMap is the collection of assertions, can be "r", "p", "g", "e", "m".
type AssertionMap map[string]*Assertion

const (
	defaultDomain    string = ""
	defaultSeparator string = "::"
)

var sectionNameMap = map[string]string{
	"r": "request_definition",
	"p": "policy_definition",
	"g": "role_definition",
	"e": "policy_effect",
	"m": "matchers",
	"c": "constraint_definition",
}

// Minimal required sections for a model to be valid.
var requiredSections = []string{"r", "p", "e", "m"}
```

这里给出模型与断言映射的类型定义，并把六个节短名映射为配置文件节名；`requiredSections` 只把 `r`、`p`、`e`、`m` 列为必需项，`g` 和 `c` 属于可选节，因此没有角色定义或约束定义的模型仍可加载。

### 2. loadAssertion 与 AddDef 的 token 及转义处理

原文件 `model/model.go` L57-116：
```go
func loadAssertion(model Model, cfg config.ConfigInterface, sec string, key string) bool {
	value := cfg.String(sectionNameMap[sec] + "::" + key)
	return model.AddDef(sec, key, value)
}

var paramsRegex = regexp.MustCompile(`\((.*?)\)`)

// getParamsToken Get ParamsToken from Assertion.Value.
func getParamsToken(value string) []string {
	paramsString := paramsRegex.FindString(value)
	if paramsString == "" {
		return nil
	}
	paramsString = strings.TrimSuffix(strings.TrimPrefix(paramsString, "("), ")")
	return strings.Split(paramsString, ",")
}

// AddDef adds an assertion to the model.
func (model Model) AddDef(sec string, key string, value string) bool {
	if value == "" {
		return false
	}

	ast := Assertion{}
	ast.Key = key
	ast.Value = value
	ast.PolicyMap = make(map[string]int)
	ast.FieldIndexMap = make(map[string]int)

	switch sec {
	case "r", "p":
		ast.Tokens = strings.Split(ast.Value, ",")
		for i := range ast.Tokens {
			ast.Tokens[i] = key + "_" + strings.TrimSpace(ast.Tokens[i])
		}
	case "g":
		ast.ParamsTokens = getParamsToken(ast.Value)
		ast.Tokens = strings.Split(ast.Value, ",")
		ast.Tokens = ast.Tokens[:len(ast.Tokens)-len(ast.ParamsTokens)]
	default:
		ast.Value = util.RemoveComments(util.EscapeAssertion(ast.Value))
	}

	if sec == "m" {
		// Escape backslashes in string literals to match CSV parsing behavior
		ast.Value = util.EscapeStringLiterals(ast.Value)

		if strings.Contains(ast.Value, "in") {
			ast.Value = strings.ReplaceAll(strings.ReplaceAll(ast.Value, "[", "("), "]", ")")
		}
	}

	_, ok := model[sec]
	if !ok {
		model[sec] = make(AssertionMap)
	}

	model[sec][key] = &ast
	return true
}
```

`loadAssertion` 从配置按 `节::键` 取值后交给 `AddDef`。`AddDef` 对 `r`、`p` 将逗号分隔字段加上 `键_` 前缀；对 `g` 用非贪婪括号正则提取括号内参数并截去尾部参数 token；对 `e`、`m`、`c` 做去注释与断言转义，matcher 还会对字符串字面量中的反斜杠双写，并把包含 `in` 的 matcher 中方括号替换为圆括号。

### 3. loadSection 的多类型循环加载

原文件 `model/model.go` L126-135：
```go
func loadSection(model Model, cfg config.ConfigInterface, sec string) {
	i := 1
	for {
		if !loadAssertion(model, cfg, sec, sec+getKeySuffix(i)) {
			break
		} else {
			i++
		}
	}
}
```

`loadSection` 从 `r`、`p` 等短名循环尝试 `r`、`r2`、`r3` 等定义，直到配置取值为空导致 `AddDef` 返回假为止；因此命名策略和命名请求类型由定义是否存在决定，不存在显式的数量上限检查。

### 4. 模型加载、必需节校验与 GetAssertion

原文件 `model/model.go` L190-229：
```go
// If constraint_definition section exists, it validates all constraints against the current policy.
// Note: Constraint validation is performed during model loading, which may affect loading performance
// and can cause model loading to fail if constraints are violated or invalid.
func (model Model) loadModelFromConfig(cfg config.ConfigInterface) error {
	for s := range sectionNameMap {
		loadSection(model, cfg, s)
	}
	ms := make([]string, 0)
	for _, rs := range requiredSections {
		if !model.hasSection(rs) {
			ms = append(ms, sectionNameMap[rs])
		}
	}
	if len(ms) > 0 {
		return fmt.Errorf("missing required sections: %s", strings.Join(ms, ","))
	}

	// Validate constraints after model is loaded
	if err := model.ValidateConstraints(); err != nil {
		return err
	}

	return nil
}

func (model Model) hasSection(sec string) bool {
	section := model[sec]
	return section != nil
}

func (model Model) GetAssertion(sec string, ptype string) (*Assertion, error) {
	if model[sec] == nil {
		return nil, fmt.Errorf("missing required section %s", sec)
	}
	if model[sec][ptype] == nil {
		return nil, fmt.Errorf("missing required definition %s in section %s", ptype, sec)
	}
	return model[sec][ptype], nil
}

```

`loadModelFromConfig` 遍历全部节加载断言，然后检查四个必需节，缺失时以 `missing required sections: ...` 汇总报错，并在返回前调用 `ValidateConstraints()`。`GetAssertion` 对缺失节或缺失定义分别返回独立错误文本，后续策略读写都通过它取断言。

## 二、策略排序、文本还原与字段索引

### 5. 效果类型选择与主体层级排序

原文件 `model/model.go` L237-290：
```go
func (model Model) effectForPolicyType(ptype string) string {
	if ast, ok := model["e"]["e"+strings.TrimPrefix(ptype, "p")]; ok {
		return ast.Value
	}
	if ast, ok := model["e"]["e"]; ok {
		return ast.Value
	}
	return ""
}

func (model Model) SortPoliciesBySubjectHierarchy() error {
	var ptypes []string
	for ptype := range model["p"] {
		if model.effectForPolicyType(ptype) == constant.SubjectPriorityEffect {
			ptypes = append(ptypes, ptype)
		}
	}
	if len(ptypes) == 0 {
		return nil
	}
	g, err := model.GetAssertion("g", "g")
	if err != nil {
		return err
	}
	subIndex := 0
	for _, ptype := range ptypes {
		assertion := model["p"][ptype]
		domainIndex, err := model.GetFieldIndex(ptype, constant.DomainIndex)
		if err != nil {
			domainIndex = -1
		}
		policies := assertion.Policy
		subjectHierarchyMap, err := getSubjectHierarchyMap(g.Policy)
		if err != nil {
			return err
		}
		sort.SliceStable(policies, func(i, j int) bool {
			domain1, domain2 := defaultDomain, defaultDomain
			if domainIndex != -1 {
				domain1 = policies[i][domainIndex]
				domain2 = policies[j][domainIndex]
			}
			name1, name2 := getNameWithDomain(domain1, policies[i][subIndex]), getNameWithDomain(domain2, policies[j][subIndex])
			p1 := subjectHierarchyMap[name1]
			p2 := subjectHierarchyMap[name2]
			return p1 > p2
		})
		for i, policy := range assertion.Policy {
			assertion.PolicyMap[strings.Join(policy, ",")] = i
		}
		assertion.PolicyVersion++
	}
	return nil
}
```

`effectForPolicyType` 先找 `e` 加 `p` 后缀的命名效果，不存在才回退到 `e/e`。`SortPoliciesBySubjectHierarchy` 只处理效果为 `subjectPriority(p_eft) || deny` 的策略类型，从 `g` 构建主体层级映射后按层级值降序稳定排序，并重建 `PolicyMap`、递增 `PolicyVersion`；`e` 缺失时会返回 `GetAssertion` 的错误。

### 6. 优先级排序与解析失败分支

原文件 `model/model.go` L347-371：
```go
func (model Model) SortPoliciesByPriority() error {
	for ptype, assertion := range model["p"] {
		priorityIndex, err := model.GetFieldIndex(ptype, constant.PriorityIndex)
		if err != nil {
			continue
		}
		policies := assertion.Policy
		sort.SliceStable(policies, func(i, j int) bool {
			p1, err := strconv.Atoi(policies[i][priorityIndex])
			if err != nil {
				return true
			}
			p2, err := strconv.Atoi(policies[j][priorityIndex])
			if err != nil {
				return true
			}
			return p1 < p2
		})
		for i, policy := range assertion.Policy {
			assertion.PolicyMap[strings.Join(policy, ",")] = i
		}
		assertion.PolicyVersion++
	}
	return nil
}
```

`SortPoliciesByPriority` 只在 `priority` 字段索引可解析时排序，逐个用 `strconv.Atoi` 转成整数做稳定升序；任一数值解析失败时比较函数返回真，可能破坏严格排序，这是静态阅读时应留意的异常分支。排序完成后同步重建 `PolicyMap` 并递增版本号。

### 7. 模型文本还原与深拷贝入口

原文件 `model/model.go` L378-434：
```go
func (model Model) ToText() string {
	tokenPatterns := make(map[string]string)

	for _, ptype := range []string{"r", "p"} {
		for _, token := range model[ptype][ptype].Tokens {
			tokenPatterns[token] = rPattern.ReplaceAllString(pPattern.ReplaceAllString(token, "p."), "r.")
		}
	}
	if strings.Contains(model["e"]["e"].Value, "p_eft") {
		tokenPatterns["p_eft"] = "p.eft"
	}
	s := strings.Builder{}
	writeString := func(sec string) {
		for ptype := range model[sec] {
			value := model[sec][ptype].Value
			for tokenPattern, newToken := range tokenPatterns {
				value = strings.ReplaceAll(value, tokenPattern, newToken)
			}
			fmt.Fprintf(&s, "%s = %s\n", sec, value)
		}
	}
	s.WriteString("[request_definition]\n")
	writeString("r")
	s.WriteString("[policy_definition]\n")
	writeString("p")
	if _, ok := model["g"]; ok {
		s.WriteString("[role_definition]\n")
		for ptype := range model["g"] {
			fmt.Fprintf(&s, "%s = %s\n", ptype, model["g"][ptype].Value)
		}
	}
	if _, ok := model["c"]; ok {
		s.WriteString("[constraint_definition]\n")
		for ptype := range model["c"] {
			fmt.Fprintf(&s, "%s = %s\n", ptype, model["c"][ptype].Value)
		}
	}
	s.WriteString("[policy_effect]\n")
	writeString("e")
	s.WriteString("[matchers]\n")
	writeString("m")
	return s.String()
}

func (model Model) Copy() Model {
	newModel := NewModel()

	for sec, m := range model {
		newAstMap := make(AssertionMap)
		for ptype, ast := range m {
			newAstMap[ptype] = ast.copy()
		}
		newModel[sec] = newAstMap
	}

	return newModel
}
```

`ToText` 反向把断言 token 中的 `p_`、`r_` 前缀还原为 `p.`、`r.` 后输出各节文本，`p_eft` 只在效果表达式包含它时替换。`Copy` 遍历各节逐个调用 `Assertion.copy`，构成加载策略时使用的深拷贝基础。

### 8. 字段索引缓存与缺失错误

原文件 `model/model.go` L436-463：
```go
func (model Model) GetFieldIndex(ptype string, field string) (int, error) {
	assertion := model["p"][ptype]

	assertion.FieldIndexMutex.RLock()
	if index, ok := assertion.FieldIndexMap[field]; ok {
		assertion.FieldIndexMutex.RUnlock()
		return index, nil
	}
	assertion.FieldIndexMutex.RUnlock()

	pattern := fmt.Sprintf("%s_"+field, ptype)
	index := -1
	for i, token := range assertion.Tokens {
		if token == pattern {
			index = i
			break
		}
	}
	if index == -1 {
		return index, fmt.Errorf(field + " index is not set, please use enforcer.SetFieldIndex() to set index")
	}

	assertion.FieldIndexMutex.Lock()
	assertion.FieldIndexMap[field] = index
	assertion.FieldIndexMutex.Unlock()

	return index, nil
}
```

`GetFieldIndex` 先读 `FieldIndexMap`，未命中时按 `ptype_field` 在 token 列表中查找并写入缓存；找不到时返回包含 `SetFieldIndex()` 提示的错误。字段索引读写由 `FieldIndexMutex` 保护，`SetFieldIndex` 可以覆盖自动推导结果。

## 三、断言结构与角色链接构建

### 9. Assertion 字段与策略版本

原文件 `model/assertion.go` L28-43：
```go
// Assertion represents an expression in a section of the model.
// For example: r = sub, obj, act.
type Assertion struct {
	Key             string
	Value           string
	Tokens          []string
	ParamsTokens    []string
	Policy          [][]string
	PolicyMap       map[string]int
	PolicyVersion   uint64
	RM              rbac.RoleManager
	CondRM          rbac.ConditionalRoleManager
	FieldIndexMap   map[string]int
	FieldIndexMutex sync.RWMutex
}

```

`Assertion` 同时保存定义文本、token、参数 token、策略切片、策略键到下标映射、策略版本、普通/条件角色管理器和字段索引缓存。`PolicyVersion` 为后续决策缓存、策略索引与 `deny` 预判提供版本依据。

### 10. 普通角色链接的构建与增量更新

原文件 `model/assertion.go` L44-95：
```go
func (ast *Assertion) buildIncrementalRoleLinks(rm rbac.RoleManager, op PolicyOp, rules [][]string) error {
	ast.RM = rm
	count := strings.Count(ast.Value, "_")
	if count < 2 {
		return errors.New("the number of \"_\" in role definition should be at least 2")
	}

	for _, rule := range rules {
		if len(rule) < count {
			return errors.New("grouping policy elements do not meet role definition")
		}
		if len(rule) > count {
			rule = rule[:count]
		}
		switch op {
		case PolicyAdd:
			err := rm.AddLink(rule[0], rule[1], rule[2:]...)
			if err != nil {
				return err
			}
		case PolicyRemove:
			err := rm.DeleteLink(rule[0], rule[1], rule[2:]...)
			if err != nil {
				return err
			}
		}
	}
	return nil
}

func (ast *Assertion) buildRoleLinks(rm rbac.RoleManager) error {
	ast.RM = rm
	count := strings.Count(ast.Value, "_")
	if count < 2 {
		return errors.New("the number of \"_\" in role definition should be at least 2")
	}
	for _, rule := range ast.Policy {
		if len(rule) < count {
			return errors.New("grouping policy elements do not meet role definition")
		}
		if len(rule) > count {
			rule = rule[:count]
		}
		err := ast.RM.AddLink(rule[0], rule[1], rule[2:]...)
		if err != nil {
			return err
		}
	}

	return nil
}

```

普通角色链接的构建要求角色定义中下划线数量至少为 2，否则返回 `the number of "_" in role definition should be at least 2`；分组策略长度不足同样报错，超长则截断到定义所需列数。增量版本按 `PolicyAdd`/`PolicyRemove` 调用 `AddLink`/`DeleteLink`，把第 3 列起作为域参数。

### 11. 条件角色链接与参数列拆分

原文件 `model/assertion.go` L128-170：
```go
func (ast *Assertion) buildConditionalRoleLinks(condRM rbac.ConditionalRoleManager) error {
	ast.CondRM = condRM
	count := strings.Count(ast.Value, "_")
	if count < 2 {
		return errors.New("the number of \"_\" in role definition should be at least 2")
	}
	for _, rule := range ast.Policy {
		if len(rule) < count {
			return errors.New("grouping policy elements do not meet role definition")
		}
		if len(rule) > count {
			rule = rule[:count]
		}

		domainRule := rule[2:len(ast.Tokens)]

		err := ast.addConditionalRoleLink(rule, domainRule)
		if err != nil {
			return err
		}
	}

	return nil
}

// addConditionalRoleLink adds Link to rbac.ConditionalRoleManager and sets the parameters for LinkConditionFunc.
func (ast *Assertion) addConditionalRoleLink(rule []string, domainRule []string) error {
	var err error
	if len(domainRule) == 0 {
		err = ast.CondRM.AddLink(rule[0], rule[1])
		if err == nil {
			ast.CondRM.SetLinkConditionFuncParams(rule[0], rule[1], rule[len(ast.Tokens):]...)
		}
	} else {
		domain := domainRule[0]
		err = ast.CondRM.AddLink(rule[0], rule[1], domain)
		if err == nil {
			ast.CondRM.SetDomainLinkConditionFuncParams(rule[0], rule[1], domain, rule[len(ast.Tokens):]...)
		}
	}
	return err
}

```

条件角色链接使用 `ParamsTokens` 与 `Tokens` 区分域列和条件参数列：`domainRule` 取 `rule[2:len(ast.Tokens)]`，实际角色的域参数仅取 `domainRule[0]`；剩余 `rule[len(ast.Tokens):]` 经 `SetLinkConditionFuncParams` 或域版本写入，供条件函数在遍历时读取。

### 12. Assertion.copy 的深拷贝与角色管理器共享

原文件 `model/assertion.go` L171-204：
```go
func (ast *Assertion) copy() *Assertion {
	tokens := append([]string(nil), ast.Tokens...)
	policy := make([][]string, len(ast.Policy))

	for i, p := range ast.Policy {
		policy[i] = append(policy[i], p...)
	}
	policyMap := make(map[string]int)
	for k, v := range ast.PolicyMap {
		policyMap[k] = v
	}

	ast.FieldIndexMutex.RLock()
	fieldIndexMap := make(map[string]int)
	for k, v := range ast.FieldIndexMap {
		fieldIndexMap[k] = v
	}
	ast.FieldIndexMutex.RUnlock()

	newAst := &Assertion{
		Key:           ast.Key,
		Value:         ast.Value,
		PolicyMap:     policyMap,
		PolicyVersion: ast.PolicyVersion,
		Tokens:        tokens,
		Policy:        policy,
		FieldIndexMap: fieldIndexMap,
		ParamsTokens:  append([]string(nil), ast.ParamsTokens...),
		RM:            ast.RM,
		CondRM:        ast.CondRM,
	}

	return newAst
}
```

`copy` 深拷贝 token、策略行、`PolicyMap` 和字段索引映射，但把 `RM`/`CondRM` 指针共享给副本；因此模型复制不复制角色图，加载失败后重建链接以及替换模型时，角色管理器仍绑定在 Enforcer 的映射中。

## 四、策略增删改查与约束校验

### 13. 模型策略清空与版本递增

原文件 `model/policy.go` L100-114：
```go
// ClearPolicy clears all current policy.
func (model Model) ClearPolicy() {
	for _, ast := range model["p"] {
		ast.Policy = nil
		ast.PolicyMap = map[string]int{}
		ast.PolicyVersion++
	}

	for _, ast := range model["g"] {
		ast.Policy = nil
		ast.PolicyMap = map[string]int{}
		ast.PolicyVersion++
	}
}

```

`ClearPolicy` 把 `p` 与 `g` 各断言的策略切片置空、重建空的 `PolicyMap`，并递增每个断言的 `PolicyVersion`；它不清空 `rmMap`，角色图由上层 `ClearPolicy` 另行清理。

### 14. 策略查询与规则长度约束

原文件 `model/policy.go` L149-185：
```go
// HasPolicyEx determines whether a model has the specified policy rule with error.
func (model Model) HasPolicyEx(sec string, ptype string, rule []string) (bool, error) {
	assertion, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return false, err
	}
	switch sec {
	case "p":
		if len(rule) != len(assertion.Tokens) {
			return false, fmt.Errorf(
				"invalid policy rule size: expected %d, got %d, rule: %v",
				len(model["p"][ptype].Tokens),
				len(rule),
				rule)
		}
	case "g":
		if len(rule) < len(assertion.Tokens) {
			return false, fmt.Errorf(
				"invalid policy rule size: expected %d, got %d, rule: %v",
				len(model["g"][ptype].Tokens),
				len(rule),
				rule)
		}
	}
	return model.HasPolicy(sec, ptype, rule)
}

// HasPolicy determines whether a model has the specified policy rule.
func (model Model) HasPolicy(sec string, ptype string, rule []string) (bool, error) {
	_, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return false, err
	}
	_, ok := model[sec][ptype].PolicyMap[strings.Join(rule, DefaultSep)]
	return ok, nil
}

```

`HasPolicyEx` 按节区分长度规则：`p` 要求规则长度精确等于 token 数，`g` 允许大于或等于 token 数，不足或不符都返回 `invalid policy rule size`。`HasPolicy` 仅通过 `strings.Join(rule, ",")` 查 `PolicyMap`，因此调用前应满足长度校验。

### 15. 优先级字段下的规则插入

原文件 `model/policy.go` L201-232：
```go
// AddPolicy adds a policy rule to the model.
func (model Model) AddPolicy(sec string, ptype string, rule []string) error {
	assertion, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return err
	}
	assertion.Policy = append(assertion.Policy, rule)
	assertion.PolicyMap[strings.Join(rule, DefaultSep)] = len(model[sec][ptype].Policy) - 1
	assertion.PolicyVersion++

	hasPriority := false
	if _, ok := assertion.FieldIndexMap[constant.PriorityIndex]; ok {
		hasPriority = true
	}
	if sec == "p" && hasPriority {
		if idxInsert, err := strconv.Atoi(rule[assertion.FieldIndexMap[constant.PriorityIndex]]); err == nil {
			i := len(assertion.Policy) - 1
			for ; i > 0; i-- {
				idx, err := strconv.Atoi(assertion.Policy[i-1][assertion.FieldIndexMap[constant.PriorityIndex]])
				if err != nil || idx <= idxInsert {
					break
				}
				assertion.Policy[i] = assertion.Policy[i-1]
				assertion.PolicyMap[strings.Join(assertion.Policy[i-1], DefaultSep)]++
			}
			assertion.Policy[i] = rule
			assertion.PolicyMap[strings.Join(rule, DefaultSep)] = i
		}
	}
	return nil
}

```

`AddPolicy` 把规则追加到末尾并先写入索引，若该策略类型已设置 `priority` 字段且 `sec == "p"`，就按数值向前移动插入位置并更新被挤后规则的 `PolicyMap` 下标；解析失败则不移动，保留追加位置。每次成功变更都会递增 `PolicyVersion`。

### 16. 保序移除与 PolicyMap 重建

原文件 `model/policy.go` L261-285：
```go
// RemovePolicy removes a policy rule from the model.
func (model Model) RemovePolicy(sec string, ptype string, rule []string) (bool, error) {
	ast, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return false, err
	}
	key := strings.Join(rule, DefaultSep)
	index, ok := ast.PolicyMap[key]
	if !ok {
		return false, nil
	}

	// The order of Policy is significant: it carries the priority semantics of
	// the "priority(p_eft)" effector, both for explicit priority models and for
	// implicit ones where the priority is the policy order itself. So the rule
	// has to be shifted out instead of being swapped with the last one.
	ast.Policy = append(ast.Policy[:index], ast.Policy[index+1:]...)
	delete(ast.PolicyMap, key)
	for i := index; i < len(ast.Policy); i++ {
		ast.PolicyMap[strings.Join(ast.Policy[i], DefaultSep)] = i
	}
	ast.PolicyVersion++
	return true, nil
}

```

`RemovePolicy` 根据 `PolicyMap` 定位后使用切片拼接把元素前移，而不是与末尾交换；代码注释明确指出顺序承载显式与隐式优先级语义。删除后从原下标起重建后续规则的 `PolicyMap`，并递增 `PolicyVersion`。

### 17. 批量更新与旧下标预解析

原文件 `model/policy.go` L306-339：
```go
// UpdatePolicies updates a policy rule from the model.
func (model Model) UpdatePolicies(sec string, ptype string, oldRules, newRules [][]string) (bool, error) {
	assertion, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return false, err
	}
	if len(oldRules) != len(newRules) {
		return false, fmt.Errorf("the length of oldRules should be equal to the length of newRules, but got the length of oldRules is %d, the length of newRules is %d", len(oldRules), len(newRules))
	}

	// Resolve all indexes before writing, since newRules may reuse keys of oldRules.
	indexes := make([]int, len(oldRules))
	seen := make(map[int]bool, len(oldRules))
	for i, oldRule := range oldRules {
		index, ok := assertion.PolicyMap[strings.Join(oldRule, DefaultSep)]
		if !ok || seen[index] {
			return false, nil
		}
		seen[index] = true
		indexes[i] = index
	}

	for _, oldRule := range oldRules {
		delete(assertion.PolicyMap, strings.Join(oldRule, DefaultSep))
	}
	for i, newRule := range newRules {
		assertion.Policy[indexes[i]] = newRule
		assertion.PolicyMap[strings.Join(newRule, DefaultSep)] = indexes[i]
	}
	assertion.PolicyVersion++

	return true, nil
}

```

`UpdatePolicies` 先检查新旧规则数量相等，再在写入前解析全部旧下标，重复或缺失都返回假；随后统一删除旧键，把新规则写回原下标并重建新键索引。这个顺序避免新规则复用旧键时互相覆盖。

### 18. 批量移除与过滤删除

原文件 `model/policy.go` L346-426：
```go
// RemovePoliciesWithAffected removes policy rules from the model, and returns affected rules.
func (model Model) RemovePoliciesWithAffected(sec string, ptype string, rules [][]string) ([][]string, error) {
	assertion, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return nil, err
	}

	var affected [][]string
	removeSet := make(map[string]struct{}, len(rules))

	for _, rule := range rules {
		key := strings.Join(rule, DefaultSep)
		if _, ok := assertion.PolicyMap[key]; !ok {
			continue
		}
		if _, exists := removeSet[key]; exists {
			continue
		}
		affected = append(affected, rule)
		removeSet[key] = struct{}{}
	}

	if len(removeSet) == 0 {
		return affected, nil
	}

	compactPolicy := assertion.Policy[:0]
	compactPolicyMap := make(map[string]int, len(assertion.Policy)-len(removeSet))
	for _, policyRule := range assertion.Policy {
		key := strings.Join(policyRule, DefaultSep)
		if _, ok := removeSet[key]; ok {
			continue
		}
		compactPolicyMap[key] = len(compactPolicy)
		compactPolicy = append(compactPolicy, policyRule)
	}

	assertion.Policy = compactPolicy
	assertion.PolicyMap = compactPolicyMap
	assertion.PolicyVersion++

	return affected, nil
}

// RemoveFilteredPolicy removes policy rules based on field filters from the model.
func (model Model) RemoveFilteredPolicy(sec string, ptype string, fieldIndex int, fieldValues ...string) (bool, [][]string, error) {
	_, err := model.GetAssertion(sec, ptype)
	if err != nil {
		return false, nil, err
	}
	var tmp [][]string
	var effects [][]string
	res := false
	model[sec][ptype].PolicyMap = map[string]int{}

	for _, rule := range model[sec][ptype].Policy {
		matched := true
		for i, fieldValue := range fieldValues {
			if fieldValue != "" && rule[fieldIndex+i] != fieldValue {
				matched = false
				break
			}
		}

		if matched {
			effects = append(effects, rule)
		} else {
			tmp = append(tmp, rule)
			model[sec][ptype].PolicyMap[strings.Join(rule, DefaultSep)] = len(tmp) - 1
		}
	}

	if len(tmp) != len(model[sec][ptype].Policy) {
		model[sec][ptype].Policy = tmp
		model[sec][ptype].PolicyVersion++
		res = true
	}

	return res, effects, nil
}

```

`RemovePoliciesWithAffected` 先去重并收集实际受影响的规则，再用保持相对顺序的压缩方式重建策略和 `PolicyMap`。`RemoveFilteredPolicy` 以空字符串作通配逐字段匹配，把命中规则放入 `effects`，未命中规则重建索引并在发生删除时递增 `PolicyVersion`。

### 19. 约束类型枚举与 Constraint 结构

原文件 `model/constraint.go` L29-48：
```go
// ConstraintType represents the type of constraint.
type ConstraintType int

const (
	ConstraintTypeSOD ConstraintType = iota
	ConstraintTypeSODMax
	ConstraintTypeRoleMax
	ConstraintTypeRolePre
)

// Constraint represents a policy constraint.
type Constraint struct {
	Key        string
	Type       ConstraintType
	Roles      []string
	Role       string
	MaxCount   int
	PreReqRole string
}

```

约束类型枚举包含职责分离 `SOD`、角色集合上限 `SODMax`、角色人数上限 `RoleMax` 与前置角色 `RolePre`；`Constraint` 结构集中保存约束键、类型、角色列表、单角色、最大数量与前置角色。

### 20. 约束解析与 ValidateConstraints 分派

原文件 `model/constraint.go` L76-184：
```go
func parseConstraint(key, value string) (*Constraint, error) {
	value = strings.TrimSpace(value)

	// Try to match sod pattern
	if matches := sodPattern.FindStringSubmatch(value); matches != nil {
		return &Constraint{
			Key:   key,
			Type:  ConstraintTypeSOD,
			Roles: []string{matches[1], matches[2]},
		}, nil
	}

	// Try to match sodMax pattern
	if matches := sodMaxPattern.FindStringSubmatch(value); matches != nil {
		maxCount, err := strconv.Atoi(matches[2])
		if err != nil {
			return nil, fmt.Errorf("invalid max count in sodMax: %w", err)
		}

		roles, err := parseRolesArray(matches[1])
		if err != nil {
			return nil, fmt.Errorf("sodMax: %w", err)
		}

		return &Constraint{
			Key:      key,
			Type:     ConstraintTypeSODMax,
			Roles:    roles,
			MaxCount: maxCount,
		}, nil
	}

	// Try to match roleMax pattern
	if matches := roleMaxPattern.FindStringSubmatch(value); matches != nil {
		maxCount, err := strconv.Atoi(matches[2])
		if err != nil {
			return nil, fmt.Errorf("invalid max count in roleMax: %w", err)
		}
		return &Constraint{
			Key:      key,
			Type:     ConstraintTypeRoleMax,
			Role:     matches[1],
			MaxCount: maxCount,
		}, nil
	}

	// Try to match rolePre pattern
	if matches := rolePrePattern.FindStringSubmatch(value); matches != nil {
		return &Constraint{
			Key:        key,
			Type:       ConstraintTypeRolePre,
			Role:       matches[1],
			PreReqRole: matches[2],
		}, nil
	}

	return nil, fmt.Errorf("unrecognized constraint format: %s", value)
}

// ValidateConstraints validates all constraints against the current policy.
func (model Model) ValidateConstraints() error {
	// Check if constraints exist
	if len(model["c"]) == 0 {
		return nil // No constraints to validate
	}

	// Check if RBAC is enabled
	if len(model["g"]) == 0 {
		return errors.ErrConstraintRequiresRBAC
	}

	// Get grouping policy
	gAssertion := model["g"]["g"]
	if gAssertion == nil {
		return errors.ErrConstraintRequiresRBAC
	}

	// Validate each constraint
	for _, assertion := range model["c"] {
		constraint, err := parseConstraint(assertion.Key, assertion.Value)
		if err != nil {
			return fmt.Errorf("%w: %s", errors.ErrConstraintParsingError, err.Error())
		}

		if err := model.validateConstraint(constraint, gAssertion.Policy); err != nil {
			return err
		}
	}

	return nil
}

// validateConstraint validates a single constraint against the policy.
func (model Model) validateConstraint(constraint *Constraint, groupingPolicy [][]string) error {
	switch constraint.Type {
	case ConstraintTypeSOD:
		return model.validateSOD(constraint, groupingPolicy)
	case ConstraintTypeSODMax:
		return model.validateSODMax(constraint, groupingPolicy)
	case ConstraintTypeRoleMax:
		return model.validateRoleMax(constraint, groupingPolicy)
	case ConstraintTypeRolePre:
		return model.validateRolePre(constraint, groupingPolicy)
	default:
		return fmt.Errorf("unknown constraint type")
	}
}

// buildUserRoleMap builds a map of users to their assigned roles from grouping policy.
```

`parseConstraint` 依次用四组正则解析约束文本，无法匹配时返回 `unrecognized constraint format`。`ValidateConstraints` 在 `c` 节为空时直接返回，在存在约束但没有 `g` 节或 `g/g` 断言时返回 `ErrConstraintRequiresRBAC`，随后逐条解析并分派到对应校验函数；解析错误包装为 `ErrConstraintParsingError`。

### 21. 四类约束校验与违规错误构造

原文件 `model/constraint.go` L185-285：
```go
func buildUserRoleMap(groupingPolicy [][]string) map[string]map[string]bool {
	userRoles := make(map[string]map[string]bool)

	for _, rule := range groupingPolicy {
		if len(rule) < 2 {
			continue
		}
		user := rule[0]
		role := rule[1]

		if userRoles[user] == nil {
			userRoles[user] = make(map[string]bool)
		}
		userRoles[user][role] = true
	}

	return userRoles
}

// validateSOD validates a Separation of Duties constraint.
func (model Model) validateSOD(constraint *Constraint, groupingPolicy [][]string) error {
	if len(constraint.Roles) != 2 {
		return errors.NewConstraintViolationError(constraint.Key, "sod requires exactly 2 roles")
	}

	role1, role2 := constraint.Roles[0], constraint.Roles[1]
	userRoles := buildUserRoleMap(groupingPolicy)

	// Check if any user has both roles
	for user, roles := range userRoles {
		if roles[role1] && roles[role2] {
			return errors.NewConstraintViolationError(constraint.Key,
				fmt.Sprintf("user '%s' cannot have both roles '%s' and '%s'", user, role1, role2))
		}
	}

	return nil
}

// validateSODMax validates a maximum role count constraint for a role set.
func (model Model) validateSODMax(constraint *Constraint, groupingPolicy [][]string) error {
	userRoles := buildUserRoleMap(groupingPolicy)

	// Check if any user has more than maxCount roles from the role set
	for user, roles := range userRoles {
		count := 0
		for _, role := range constraint.Roles {
			if roles[role] {
				count++
			}
		}
		if count > constraint.MaxCount {
			return errors.NewConstraintViolationError(constraint.Key,
				fmt.Sprintf("user '%s' has %d roles from %v, exceeds maximum of %d",
					user, count, constraint.Roles, constraint.MaxCount))
		}
	}

	return nil
}

// validateRoleMax validates a role cardinality constraint.
func (model Model) validateRoleMax(constraint *Constraint, groupingPolicy [][]string) error {
	roleCount := 0

	// Count how many users have this role
	for _, rule := range groupingPolicy {
		if len(rule) < 2 {
			continue
		}
		role := rule[1]

		if role == constraint.Role {
			roleCount++
		}
	}

	if roleCount > constraint.MaxCount {
		return errors.NewConstraintViolationError(constraint.Key,
			fmt.Sprintf("role '%s' assigned to %d users, exceeds maximum of %d",
				constraint.Role, roleCount, constraint.MaxCount))
	}

	return nil
}

// validateRolePre validates a prerequisite role constraint.
func (model Model) validateRolePre(constraint *Constraint, groupingPolicy [][]string) error {
	userRoles := buildUserRoleMap(groupingPolicy)

	// Check if any user has the main role without the prerequisite role
	for user, roles := range userRoles {
		if roles[constraint.Role] && !roles[constraint.PreReqRole] {
			return errors.NewConstraintViolationError(constraint.Key,
				fmt.Sprintf("user '%s' has role '%s' but lacks prerequisite role '%s'",
					user, constraint.Role, constraint.PreReqRole))
		}
	}

	return nil
}
```

`buildUserRoleMap` 只取分组策略前两列，忽略长度不足的行和域列。`validateSOD` 检查用户是否同时拥有两个角色，`validateSODMax` 统计角色集合命中数，`validateRoleMax` 统计被分配到该角色的分组策略行数，`validateRolePre` 检查拥有主角色却缺少前置角色；四者都以 `NewConstraintViolationError` 返回 `constraint violation [name]: ...`。

## 五、函数表与配置解析

### 22. 函数表与默认内置函数注册

原文件 `model/function.go` L27-69：
```go
// FunctionMap represents the collection of Function.
type FunctionMap struct {
	fns *sync.Map
}

// [string]govaluate.ExpressionFunction

// AddFunction adds an expression function.
func (fm *FunctionMap) AddFunction(name string, function govaluate.ExpressionFunction) {
	fm.fns.LoadOrStore(name, function)
}

// LoadFunctionMap loads an initial function map.
func LoadFunctionMap() FunctionMap {
	fm := &FunctionMap{}
	fm.fns = &sync.Map{}

	fm.AddFunction("keyMatch", util.KeyMatchFunc)
	fm.AddFunction("keyGet", util.KeyGetFunc)
	fm.AddFunction("keyMatch2", util.KeyMatch2Func)
	fm.AddFunction("keyGet2", util.KeyGet2Func)
	fm.AddFunction("keyMatch3", util.KeyMatch3Func)
	fm.AddFunction("keyGet3", util.KeyGet3Func)
	fm.AddFunction("keyMatch4", util.KeyMatch4Func)
	fm.AddFunction("keyMatch5", util.KeyMatch5Func)
	fm.AddFunction("regexMatch", util.RegexMatchFunc)
	fm.AddFunction("ipMatch", util.IPMatchFunc)
	fm.AddFunction("globMatch", util.GlobMatchFunc)

	return *fm
}

// GetFunctions return a map with all the functions.
func (fm *FunctionMap) GetFunctions() map[string]govaluate.ExpressionFunction {
	ret := make(map[string]govaluate.ExpressionFunction)

	fm.fns.Range(func(k interface{}, v interface{}) bool {
		ret[k.(string)] = v.(govaluate.ExpressionFunction)
		return true
	})

	return ret
}
```

`FunctionMap` 用 `*sync.Map` 保存表达式函数，`AddFunction` 使用 `LoadOrStore`，已有同名函数不会被覆盖。`LoadFunctionMap` 注册 `keyMatch`、`keyGet`、`keyMatch2` 至 `keyMatch5`、`keyGet2`、`keyGet3`、`regexMatch`、`ipMatch`、`globMatch`；`GetFunctions` 每次遍历生成新映射快照。

### 23. 配置解析、续行与错误文本

原文件 `config/config.go` L104-197：
```go
func (c *Config) parseBuffer(buf *bufio.Reader) error {
	var section string
	var lineNum int
	var buffer bytes.Buffer
	var canWrite bool
	for {
		if canWrite {
			if err := c.write(section, lineNum, &buffer); err != nil {
				return err
			} else {
				canWrite = false
			}
		}
		lineNum++
		line, _, err := buf.ReadLine()
		if err == io.EOF {
			// force write when buffer is not flushed yet
			if buffer.Len() > 0 {
				if err = c.write(section, lineNum, &buffer); err != nil {
					return err
				}
			}
			break
		} else if err != nil {
			return err
		}

		line = bytes.TrimSpace(line)
		switch {
		case bytes.Equal(line, []byte{}), bytes.HasPrefix(line, DEFAULT_COMMENT_SEM),
			bytes.HasPrefix(line, DEFAULT_COMMENT):
			canWrite = true
			continue
		case bytes.HasPrefix(line, []byte{'['}) && bytes.HasSuffix(line, []byte{']'}):
			// force write when buffer is not flushed yet
			if buffer.Len() > 0 {
				if err := c.write(section, lineNum, &buffer); err != nil {
					return err
				}
				canWrite = false
			}
			section = string(line[1 : len(line)-1])
		default:
			var p []byte
			if bytes.HasSuffix(line, DEFAULT_MULTI_LINE_SEPARATOR) {
				p = bytes.TrimSpace(line[:len(line)-1])
				p = append(p, " "...)
			} else {
				p = line
				canWrite = true
			}

			// a comment marker inside a quoted string is part of the value
			end := len(p)
			for i := 0; i < len(p); i++ {
				if p[i] == '"' || p[i] == '\'' {
					j := bytes.IndexByte(p[i+1:], p[i])
					if j < 0 {
						break
					}
					i += j + 1
				} else if p[i] == DEFAULT_COMMENT[0] || p[i] == DEFAULT_COMMENT_SEM[0] {
					end = i
					break
				}
			}
			if _, err := buffer.Write(p[:end]); err != nil {
				return err
			}
		}
	}

	return nil
}

func (c *Config) write(section string, lineNum int, b *bytes.Buffer) error {
	if b.Len() <= 0 {
		return nil
	}

	optionVal := bytes.SplitN(b.Bytes(), []byte{'='}, 2)
	if len(optionVal) != 2 {
		return fmt.Errorf("parse the content error : line %d , %s = ? ", lineNum, optionVal[0])
	}
	option := bytes.TrimSpace(optionVal[0])
	value := bytes.TrimSpace(optionVal[1])
	c.AddConfig(section, string(option), string(value))

	// flush buffer after adding
	b.Reset()

	return nil
}

```

`parseBuffer` 按行读取模型文本：空行与 `#`/`;` 注释行触发写回缓冲，`[节名]` 切换小节，行尾反斜杠把多行拼接为空格分隔的一行，引号内的 `#` 与 `;` 不当作注释。`write` 使用 `SplitN("=", 2)` 拆分并去除首尾空白，缺等号时返回 `parse the content error`。

### 24. 配置读写的大小写与默认节差异

原文件 `config/config.go` L234-276：
```go
func (c *Config) Set(key string, value string) error {
	if len(key) == 0 {
		return errors.New("key is empty")
	}

	var (
		section string
		option  string
	)

	keys := strings.Split(strings.ToLower(key), "::")
	if len(keys) >= 2 {
		section = keys[0]
		option = keys[1]
	} else {
		option = keys[0]
	}

	c.AddConfig(section, option, value)
	return nil
}

// section.key or key.
func (c *Config) get(key string) string {
	var (
		section string
		option  string
	)

	keys := strings.Split(strings.ToLower(key), "::")
	if len(keys) >= 2 {
		section = keys[0]
		option = keys[1]
	} else {
		section = DEFAULT_SECTION
		option = keys[0]
	}

	if value, ok := c.data[section][option]; ok {
		return value
	}

	return ""
```

`Set` 与 `get` 先把键转为小写，再按 `::` 拆成节名与选项名；`Set` 缺省节名为空串，而 `get` 缺省节名为 `default`。这意味着模型加载使用 `节::键` 查询，而直接设置全局键与读取默认节键存在节名约定差异。

## 六、常量定义与模型加载测试

### 25. 字段索引名与五种效果常量

原文件 `constant/constants.go` L20-33：
```go
const (
	ActionIndex   = "act"
	DomainIndex   = "dom"
	SubjectIndex  = "sub"
	ObjectIndex   = "obj"
	PriorityIndex = "priority"
)

const (
	AllowOverrideEffect   = "some(where (p_eft == allow))"
	DenyOverrideEffect    = "!some(where (p_eft == deny))"
	AllowAndDenyEffect    = "some(where (p_eft == allow)) && !some(where (p_eft == deny))"
	PriorityEffect        = "priority(p_eft) || deny"
	SubjectPriorityEffect = "subjectPriority(p_eft) || deny"
```

常量文件集中定义 `act`、`dom`、`sub`、`obj`、`priority` 五个字段索引名，以及五种效果表达式：allow-override、deny-override、allow-and-deny、priority 与 subjectPriority。后续默认 effector 与模型优先排序均以这些字面量为分支标识。

### 26. 模型加载与必需节测试断言

原文件 `model/model_test.go` L80-115：
```go
func TestLoadModelFromConfig(t *testing.T) {
	m := NewModel()
	err := m.loadModelFromConfig(basicConfig)
	if err != nil {
		t.Error("basic config should not return an error")
	}
	m = NewModel()
	err = m.loadModelFromConfig(&MockConfig{})
	if err == nil {
		t.Error("empty config should return error")
	} else {
		// check for missing sections in message
		for _, rs := range requiredSections {
			if !strings.Contains(err.Error(), sectionNameMap[rs]) {
				t.Errorf("section name: %s should be in message", sectionNameMap[rs])
			}
		}
	}
}

func TestHasSection(t *testing.T) {
	m := NewModel()
	_ = m.loadModelFromConfig(basicConfig)
	for _, sec := range requiredSections {
		if !m.hasSection(sec) {
			t.Errorf("%s section was expected in model", sec)
		}
	}
	m = NewModel()
	_ = m.loadModelFromConfig(&MockConfig{})
	for _, sec := range requiredSections {
		if m.hasSection(sec) {
			t.Errorf("%s section was not expected in model", sec)
		}
	}
}
```

`TestLoadModelFromConfig` 断言正常配置加载无错误，而空配置返回的错误信息包含四个必需节的配置节名；`TestHasSection` 验证正常配置可检测到全部必需节、空配置则均检测不到。该测试为缺失节错误文本与 `hasSection` 行为提供静态对照。
