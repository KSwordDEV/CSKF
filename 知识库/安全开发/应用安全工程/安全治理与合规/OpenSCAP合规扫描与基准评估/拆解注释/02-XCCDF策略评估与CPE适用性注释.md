# 拆解注释 02：XCCDF 策略评估与 CPE 适用性

本注释围绕 XCCDF 策略模型、profile 与 tailoring 的选择、refine 规则、文本占位符替换、CPE 平台适用性、规则与检查评估、检查引擎插件以及评分模型，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`（标签 `1.4.6`）的仓库相对路径，代码块由构建脚本从 Git blob 原文按闭区间抽取。内容均为静态阅读，未安装、编译或执行 `oscap` 及其依赖，结论未经运行验证。

## 一、策略引擎、策略模型与 profile 解析

### 1. 检查引擎对象的字段与注册

**节选位置：`src/XCCDF_POLICY/xccdf_policy_engine.c:33-55`**

```c
struct xccdf_policy_engine {
	char *system;                           ///< Identificator of checking engine
	xccdf_policy_engine_eval_fn callback;   ///< format of callback function
	void * usr;                             ///< User data structure
	xccdf_policy_engine_query_fn query_fn;  ///< query callback function
};

struct xccdf_policy_engine *xccdf_policy_engine_new(char *sys, xccdf_policy_engine_eval_fn eval_fn, void *usr, xccdf_policy_engine_query_fn query_fn)
{
	struct xccdf_policy_engine *engine = malloc(sizeof(struct xccdf_policy_engine));
        if (engine != NULL) {
		engine->system = sys;
		engine->callback = eval_fn;
		engine->usr = usr;
		engine->query_fn = query_fn;
	}
	return engine;
}

bool xccdf_policy_engine_filter(struct xccdf_policy_engine *engine, const char *sysname)
{
	return oscap_strcmp(engine->system, sysname) == 0;
}
```

`struct xccdf_policy_engine` 把检查引擎抽象为检查系统标识 `system`、评估回调 `callback`、用户数据 `usr` 和可选查询回调 `query_fn`。`xccdf_policy_engine_new` 只做指针赋值与内存分配，不复制系统名；`xccdf_policy_engine_filter` 用 `oscap_strcmp` 比较系统名字符串，返回是否匹配。引擎对象本身不保存 XCCDF 规则状态，规则集合、值绑定和结果都通过后续回调参数传入。

### 2. 检查引擎的评估与查询转发

**节选位置：`src/XCCDF_POLICY/xccdf_policy_engine.c:57-77`**

```c
xccdf_test_result_type_t xccdf_policy_engine_eval(struct xccdf_policy_engine *engine, struct xccdf_policy *policy, const char *definition_id, const char *href_id, struct oscap_list *value_bindings, struct xccdf_check_import_iterator *check_import_it)
{
	xccdf_test_result_type_t ret = XCCDF_RESULT_NOT_CHECKED;
	if (engine == NULL) {
		oscap_seterr(OSCAP_EFAMILY_XCCDF, "Unknown callback for given checking system. Set callback first");
	}
	else {
		struct xccdf_value_binding_iterator * binding_it = (struct xccdf_value_binding_iterator *) oscap_iterator_new(value_bindings);
		ret = engine->callback(policy, NULL, definition_id, href_id, binding_it, check_import_it, engine->usr);
		if (binding_it != NULL)
			xccdf_value_binding_iterator_free(binding_it);
	}
	return ret;
}

struct oscap_list *xccdf_policy_engine_query(struct xccdf_policy_engine *engine, xccdf_policy_engine_query_t query_type, void *query_data)
{
	if (engine->query_fn == NULL)
		return NULL;
	return (struct oscap_list *) engine->query_fn(engine->usr, query_type, query_data);
}
```

`xccdf_policy_engine_eval` 默认结果为 `XCCDF_RESULT_NOT_CHECKED`；若引擎为空，只写入“未知检查系统回调”错误而不崩溃；否则把 `oscap_list` 中的值绑定封装为迭代器，调用 `engine->callback(policy, NULL, definition_id, href_id, binding_it, check_import_it, engine->usr)`，之后释放迭代器。`xccdf_policy_engine_query` 在查询回调为空时返回空指针，否则原样转发查询。规则 JSON/XML 中的 `check@system` 最终就是通过这一层映射到 OVAL、SCE 或插件回调。

### 3. 为全选 profile 补入所有条目选择器

**节选位置：`src/XCCDF_POLICY/xccdf_policy_model.c:50-75`**

```c
static void _add_selectors_for_all_xccdf_items(struct xccdf_profile *profile, struct xccdf_item *item)
{
	struct xccdf_item_iterator *children = NULL;
	if (xccdf_item_get_type(item) == XCCDF_BENCHMARK) {
		children = xccdf_benchmark_get_content(XBENCHMARK(item));
	} else if (xccdf_item_get_type(item) == XCCDF_GROUP) {
		children = xccdf_group_get_content(XGROUP(item));
	}

	if (xccdf_item_get_type(item) == XCCDF_RULE ||
		xccdf_item_get_type(item) == XCCDF_GROUP)
	{
		struct xccdf_select *select = xccdf_select_new();
		xccdf_select_set_item(select, xccdf_item_get_id(item));
		xccdf_select_set_selected(select, true);
		xccdf_profile_add_select(profile, select);
	}

	if (children) {
		while (xccdf_item_iterator_has_more(children)) {
			struct xccdf_item *current = xccdf_item_iterator_next(children);
			_add_selectors_for_all_xccdf_items(profile, current);
		}
		xccdf_item_iterator_free(children);
	}
}
```

`_add_selectors_for_all_xccdf_items` 递归遍历基准或组的子节点：对每个规则和组创建一个 `selected=true` 的 `xccdf_select` 并加入 profile，再递归子项。它专门服务于虚拟 profile `(all)`，使基准内所有组和规则都显式进入选中集合，而不是依赖默认选择语义。遍历对 benchmark 取内容、对 group 取内容，其他类型不取子项，因此只会下钻组与规则层级。

### 4. 按 ID 创建策略：tailoring 优先与虚拟 profile

**节选位置：`src/XCCDF_POLICY/xccdf_policy_model.c:77-123`**

```c
struct xccdf_policy *xccdf_policy_model_create_policy_by_id(struct xccdf_policy_model *policy_model, const char *id)
{
	struct xccdf_profile *profile = NULL;
	struct xccdf_tailoring *tailoring = xccdf_policy_model_get_tailoring(policy_model);

	// Tailoring profiles take precedence over Benchmark profiles.
	if (tailoring) {
		profile = xccdf_tailoring_get_profile_by_id(tailoring, id);
	}

	// The (default) and (all) profiles are de-facto owned by the xccdf_policy
	// and will be freed by it when it's freed. See xccdf_policy_free.

	if (!profile) {
		if (id == NULL) {
			profile = xccdf_profile_new();
			xccdf_profile_set_id(profile, NULL);
			struct oscap_text * title = oscap_text_new();
			oscap_text_set_text(title, "No profile (default benchmark)");
			oscap_text_set_lang(title, "en");
			xccdf_profile_add_title(profile, title);
		} else {
			struct xccdf_benchmark *benchmark = xccdf_policy_model_get_benchmark(policy_model);
			if (benchmark == NULL) {
				assert(benchmark != NULL);
				return NULL;
			}

			if (strcmp(id, "(all)") == 0) {
				profile = xccdf_profile_new();
				xccdf_profile_set_id(profile, "(all)");
				struct oscap_text *title = oscap_text_new();
				oscap_text_set_text(title, "(all) profile (all rules selected)");
				oscap_text_set_lang(title, "en");
				xccdf_profile_add_title(profile, title);

				_add_selectors_for_all_xccdf_items(profile, XITEM(benchmark));
			} else {
				profile = xccdf_benchmark_get_profile_by_id(benchmark, id);
				if (profile == NULL)
					return NULL;
			}
		}
	}

	return xccdf_policy_new(policy_model, profile);
}
```

`xccdf_policy_model_create_policy_by_id` 先查 tailoring 中的 profile，因此同 ID 下定制 profile 覆盖基准 profile；若未命中，`id == NULL` 时构造空 ID、标题为“No profile (default benchmark)”的虚拟 profile；`id == "(all)"` 时构造带标题的 `(all)` profile 并补全所有选择器；其他 ID 再查基准 profile，找不到返回空。函数最后统一用 `xccdf_policy_new` 包装为策略。这里 `(default)` 与 `(all)` 由策略创建方直接拥有，不属于基准文档节点。

### 5. 只保留至少选中一条规则的策略

**节选位置：`src/XCCDF_POLICY/xccdf_policy_model.c:125-175`**

```c
static int _xccdf_policy_model_create_policy_if_useful(struct xccdf_policy_model *policy_model, const char *profile_id)
{
	if (xccdf_policy_model_get_existing_policy_by_id(policy_model, profile_id) == NULL) {
		struct xccdf_policy *policy = xccdf_policy_model_create_policy_by_id(policy_model, profile_id);
		if (policy == NULL) {
			return -1;
		}
		if (xccdf_policy_get_selected_rules_count(policy) > 0) {
			xccdf_policy_model_add_policy(policy_model, policy);
		}
	}
	return 0;
}

static int _xccdf_policy_model_create_policies_if_useful(struct xccdf_policy_model *policy_model, struct xccdf_profile_iterator *profit)
{
	while (xccdf_profile_iterator_has_more(profit)) {
		struct xccdf_profile *profile = xccdf_profile_iterator_next(profit);
		const char *profile_id = xccdf_profile_get_id(profile);
		if (_xccdf_policy_model_create_policy_if_useful(policy_model, profile_id) != 0) {
			xccdf_profile_iterator_free(profit);
			return -1;
		}
	}
	xccdf_profile_iterator_free(profit);
	return 0;
}

int xccdf_policy_model_build_all_useful_policies(struct xccdf_policy_model *policy_model)
{
	if (_xccdf_policy_model_create_policy_if_useful(policy_model, NULL) != 0) {
		return -1;
	}
	struct xccdf_tailoring *tailoring = xccdf_policy_model_get_tailoring(policy_model);
	if (tailoring != NULL) {
		struct xccdf_profile_iterator *profit = xccdf_tailoring_get_profiles(tailoring);
		if (_xccdf_policy_model_create_policies_if_useful(policy_model, profit) != 0) {
			return -1;
		}
	}

	struct xccdf_benchmark *benchmark = xccdf_policy_model_get_benchmark(policy_model);
	if (benchmark == NULL) {
		return -1;
	}
	struct xccdf_profile_iterator *profit = xccdf_benchmark_get_profiles(benchmark);
	if (_xccdf_policy_model_create_policies_if_useful(policy_model, profit) != 0) {
		return -1;
	}
	return 0;
}
```

`_xccdf_policy_model_create_policy_if_useful` 仅在已有策略不含该 ID 时创建候选策略，并且只有 `xccdf_policy_get_selected_rules_count(policy) > 0` 才把策略加入模型；否则策略对象被创建后不入表。`xccdf_policy_model_build_all_useful_policies` 依次处理后模型默认 profile（`NULL`）、tailoring 中的全部 profile、基准中的全部 profile，中间任一创建失败返回 -1。若基准为空直接失败。这样模型预先构建了所有可能被请求的 profile，同时过滤掉没有任何选中规则的配置。

### 6. refine 规则的字段覆盖顺序

**节选位置：`src/XCCDF_POLICY/xccdf_policy_resolve.c:47-70`**

```c
static void _merge_refine_rules(struct xccdf_refine_rule_internal* dst, const struct xccdf_refine_rule* src)
{
	bool new_weight_defined = xccdf_refine_rule_weight_defined(src);
	if (new_weight_defined) {
		xccdf_numeric new_weight = xccdf_refine_rule_get_weight(src);
		dst->weight = new_weight;
	}

	const char* new_selector = xccdf_refine_rule_get_selector(src);
	if (new_selector != NULL) {
		free(dst->selector);
		dst->selector = oscap_strdup( new_selector );
	}

	xccdf_role_t new_role = xccdf_refine_rule_get_role(src);
	if (new_role != 0) {
		dst->role = new_role;
	}

	xccdf_level_t new_severity = xccdf_refine_rule_get_severity(src);
	if (new_severity != XCCDF_LEVEL_NOT_DEFINED) {
		dst->severity = new_severity;
	}
}
```

`_merge_refine_rules` 把一个 profile 中的 refine 规则合并进内部结构：仅当新权重已定义（非 NaN）时覆盖 `weight`，新 `selector` 非空时释放旧串并复制，新 `role` 非零时覆盖，新 `severity` 不是 `XCCDF_LEVEL_NOT_DEFINED` 时覆盖。各字段独立判断，因此后出现的 refine 规则只覆盖自己声明的属性，不会清空未声明字段；同一 item 多次 refine 时按这个顺序合并。

### 7. 最终 role、权重与严重级别的取值

**节选位置：`src/XCCDF_POLICY/xccdf_policy_resolve.c:95-125`**

```c
xccdf_role_t xccdf_get_final_role(const struct xccdf_rule* rule, const struct xccdf_refine_rule_internal* r_rule)
{
	if (r_rule == NULL) {
		return xccdf_rule_get_role(rule);
	} else {
		return r_rule->role;
	}
}

/**
 * Return true, if value of weight is valid
 */
bool xccdf_weight_defined(xccdf_numeric weight){
	return (!isnan(weight));
}

float xccdf_get_final_weight(const struct xccdf_rule* rule, const struct xccdf_refine_rule_internal* r_rule)
{
	if (r_rule != NULL && xccdf_weight_defined(r_rule->weight)){
		return r_rule->weight;
	}
	return xccdf_rule_get_weight(rule);
}

xccdf_level_t xccdf_get_final_severity(const struct xccdf_rule* rule, const struct xccdf_refine_rule_internal* r_rule)
{
	if (r_rule != NULL && r_rule->severity != XCCDF_LEVEL_NOT_DEFINED){
		return r_rule->severity;
	}
	return xccdf_rule_get_severity(rule);
}
```

`xccdf_get_final_role` 在内部 refine 规则为空时回退到规则自身的 role；`xccdf_weight_defined` 用 `!isnan(weight)` 判断权重是否有效；`xccdf_get_final_weight` 与 `xccdf_get_final_severity` 都采用“内部 refine 有有效值则覆盖，否则取规则原值”的规则。权重与严重级别用独立判断而非合并后统一检查，所以 profile 可以只改 role 或只改权重；权重为 NaN 视作未定义，避免未初始化权重覆盖基准默认值。

### 8. 按 cluster-id 展开 refine 规则

**节选位置：`src/XCCDF_POLICY/xccdf_policy_resolve.c:150-175`**

```c
static inline void _xccdf_policy_add_xccdf_refine_rule_internal(struct xccdf_policy* policy, struct xccdf_benchmark* benchmark, const struct xccdf_refine_rule* refine_rule)
{
	const char* rr_item_id = xccdf_refine_rule_get_item(refine_rule);
	struct xccdf_item* item = xccdf_benchmark_get_member(benchmark, XCCDF_ITEM, rr_item_id);
	if (item != NULL) { // get item by id
		_add_refine_rule(policy->refine_rules_internal, refine_rule, rr_item_id);
		return;
	}

	// try to get items by cluster-id
	struct oscap_htable_iterator* hit = xccdf_benchmark_get_cluster_items(benchmark, rr_item_id);
	if (hit == NULL) {
		oscap_seterr(OSCAP_EFAMILY_XCCDF, "Selector ID(%s) does not exist in Benchmark.", rr_item_id);
		return;
	}

	while (oscap_htable_iterator_has_more(hit)) { // iterate through every item in cluster
		const char* item_id = oscap_htable_iterator_next_key(hit);
		if (item_id == NULL) {
			assert(item_id != NULL);
			continue;
		}
		_add_refine_rule(policy->refine_rules_internal,refine_rule, item_id);
	}
	oscap_htable_iterator_free(hit);
}
```

`_xccdf_policy_add_xccdf_refine_rule_internal` 先用 item ID 直接定位基准成员，命中则加入 refine 哈希表；否则把 ID 当作 cluster-id 获取 cluster 内所有条目的迭代器，对每个 `item_id` 分别加入同一 refine 规则，找不到 cluster 时报“Selector ID does not exist in Benchmark.”。因此一条针对共享 cluster-id 的 refine 可以作用到多个规则，查询时仍按单条规则 ID 取出内部 refine 结构。

## 二、占位符替换与 CPE 平台适用性

### 9. `xccdf:sub` 对 Value 与纯文本的解析

**节选位置：`src/XCCDF_POLICY/xccdf_policy_substitute.c:53-88`**

```c
static int _xccdf_text_substitution_cb(xmlNode **node, void *user_data)
{
	struct _xccdf_text_substitution_data *data = (struct _xccdf_text_substitution_data *) user_data;
	if (node == NULL || *node == NULL || data == NULL)
		return 1;

	if (oscap_streq((const char *) (*node)->name, "sub") && xccdf_is_supported_namespace((*node)->ns)) {
		if ((*node)->children != NULL)
			dW("The xccdf:sub element SHALL NOT have any content.");
		char *sub_idref = (char *) xmlGetProp(*node, BAD_CAST "idref");
		if (oscap_streq(sub_idref, NULL)) {
			oscap_seterr(OSCAP_EFAMILY_XCCDF, "The xccdf:sub MUST have a single @idref attribute.");
			free(sub_idref); // It may be an empty string.
			return 2;
		}
		// Sub element may refer to xccdf:Value or to xccdf:plain-text

		struct xccdf_benchmark *benchmark = xccdf_policy_get_benchmark(data->policy);
		if (benchmark == NULL)
			return 1;
		struct xccdf_item *value = xccdf_benchmark_get_item(benchmark, sub_idref);

		const char *result = NULL;
		if (value != NULL && xccdf_item_get_type(value) == XCCDF_VALUE) {
			// When the <xccdf:sub> element's @idref attribute holds the id of an <xccdf:Value>
			// element, the <xccdf:sub> element's @use attribute MUST be consulted.
			char *sub_use = (char *) xmlGetProp(*node, BAD_CAST "use");
			if (oscap_streq(sub_use, NULL) || oscap_streq(sub_use, "legacy")) {
				// If the value of the @use attribute is "legacy", then during Tailoring,
				// process the <xccdf:sub> element as if @use was set to "title". but
				// during Document Generation or Assessment, process the <xccdf:sub>
				// element as if @use was set to "value".
				free(sub_use);
				sub_use = oscap_strdup((data->processing_type & _TAILORING_TYPE) ? "title" : "value");
			}

```

`_xccdf_text_substitution_cb` 处理 XCCDF 命名空间下的 `sub` 元素：有子内容时发出警告；要求必须有非空 `idref`，否则返回 2；如果 `idref` 指向基准中的 Value，则读取 `use` 属性。`use` 为空或为 `legacy` 时，按处理类型改写：tailoring 阶段用 `title`，文档生成与评估阶段用 `value`。若 `idref` 不指向 Value，则按纯文本查找。这种 legacy 语义使同一段文本在定制与评估时呈现不同结果。

### 10. `xccdf:sub` 取值、失败返回与节点替换

**节选位置：`src/XCCDF_POLICY/xccdf_policy_substitute.c:95-137`**

```c
			} else {
				if (!oscap_streq(sub_use, "value"))
					dW("xccdf:sub/@idref='%s' has incorrect @use='%s'! Using @use='value' instead.", sub_idref, sub_use);
				result = xccdf_policy_get_value_of_item(data->policy, value);
			}
			free(sub_use);
		} else { // This xccdf:sub probably refers to the xccdf:plain-text
			result = xccdf_benchmark_get_plain_text(benchmark, sub_idref);
		}

		if (result == NULL) {
			oscap_seterr(OSCAP_EFAMILY_XCCDF, "Could not resolve xccdf:sub/@idref='%s'!", sub_idref);
			free(sub_idref);
			return 2;
		}
		free(sub_idref);

		xmlNode *new_node = xmlNewText(BAD_CAST result);
		xmlReplaceNode(*node, new_node);
		xmlFreeNode(*node);
		*node = new_node;
		return 0;
	} else if (oscap_streq((const char *) (*node)->name, "object") && _xhtml_is_supported_namespace((*node)->ns)) {
		char *object_data = (char *) xmlGetProp(*node, BAD_CAST "data");
		if (object_data == NULL || strncmp(object_data, "#xccdf:", strlen("#xccdf:")) != 0) {
			free(object_data);
			return 0; // Not an error, unless it shall be resolved by XCCDF
		}

		struct xccdf_benchmark *benchmark = xccdf_policy_get_benchmark(data->policy);
		if (benchmark == NULL)
			return 1;

		const char *result = NULL;
		if (strncmp(object_data, "#xccdf:value:", strlen("#xccdf:value:")) == 0) {
			const char *value_id = object_data + strlen("#xccdf:value:");

			struct xccdf_item *item = xccdf_benchmark_get_item(benchmark, value_id);
			if (item != NULL && xccdf_item_get_type(item) == XCCDF_VALUE) {
				result = xccdf_policy_get_value_of_item(data->policy, item);
			} else {
				result = xccdf_benchmark_get_plain_text(benchmark, value_id);
				if (result == NULL) {
```

若 `use` 为 `title`，代码遍历 Value 的标题文本取第一条；否则若 `use` 不是 `value` 则警告并仍按 `value` 取当前策略中的值，纯文本则调用 `xccdf_benchmark_get_plain_text`。解析结果为空时写入错误并返回 2；成功则新建文本节点替换原节点并返回 0。这里区分了“警告后继续”（未知 `use` 退回 value）和“硬失败”（找不到 idref 或文本为空），影响修复脚本与报告生成时的错误传播。

### 11. XHTML object 与 `xccdf:instance` 的替换限制

**节选位置：`src/XCCDF_POLICY/xccdf_policy_substitute.c:155-193`**

```c
			// Let's not consider this as an error. Since in similar cases NISTIR-7275r4
			// suggests to retain the <object> element.
			dW("Unsupported XCCDF uri: xhtml:object/@data='%s'", object_data);
			free(object_data);
			return 0;
		}
		free(object_data);
		xmlNode *new_node = xmlNewText(BAD_CAST result);
		xmlReplaceNode(*node, new_node);
		xmlFreeNode(*node);
		*node = new_node;
		return 0;
	} else if (oscap_streq((const char *) (*node)->name, "instance") && xccdf_is_supported_namespace((*node)->ns)) {
		const char *result;
		// <instance> elements
		if ((*node)->children != NULL)
			dW("The xccdf:instance element SHALL NOT have any content.");
		if (data->rule_result == NULL)
			return 1;
		struct xccdf_instance_iterator *instances = xccdf_rule_result_get_instances(data->rule_result);
		if (xccdf_instance_iterator_has_more(instances)) {
			struct xccdf_instance *instance = xccdf_instance_iterator_next(instances);
			result = xccdf_instance_get_content(instance);
			xccdf_instance_iterator_free(instances);
		}
		else {
			xccdf_instance_iterator_free(instances);
			dW("The xccdf:rule-result/xccdf:instance element was not found.");
			return 1;
		}
		xmlNode *new_node = xmlNewText(BAD_CAST result);
		xmlReplaceNode(*node, new_node);
		xmlFreeNode(*node);
		*node = new_node;
		return 0;
	} else {
		return 0;
	}
}
```

对于非 `#xccdf:value:`、`#xccdf:title:` 的 XHTML `object/@data`，函数只发出“不支持的 XCCDF URI”警告并保留原节点，按注释是遵循 NISTIR-7275r4 的建议；遇到 `#xccdf:fact` 时也只警告。`xccdf:instance` 从当前 rule-result 取第一个 instance 的文本，若规则结果缺失或没有 instance 则返回 1，否则替换节点。`instance` 依赖 rule-result 上下文，因此只在评估后处理阶段可用，而 `xccdf_policy_substitute` 这类无规则结果上下文的入口不会成功解析它。

### 12. 修复内容替换与通用文本替换入口

**节选位置：`src/XCCDF_POLICY/xccdf_policy_substitute.c:195-225`**

```c
int xccdf_policy_resolve_fix_substitution(struct xccdf_policy *policy, struct xccdf_fix *fix, struct xccdf_rule_result *rule_result, struct xccdf_result *test_result)
{
	struct _xccdf_text_substitution_data data;
	data.policy = policy;
	data.processing_type = _DOCUMENT_GENERATION_TYPE | _ASSESSMENT_TYPE;
	data.rule_result = rule_result;

	char *result = NULL;
	int res = xml_iterate_dfs(xccdf_fix_get_content(fix), &result, _xccdf_text_substitution_cb, &data);
	if (res == 0)
		xccdf_fix_set_content(fix, result);
	free(result);
	return res;
}

char* xccdf_policy_substitute(const char *text, struct xccdf_policy *policy) {
	struct _xccdf_text_substitution_data data;
	data.policy = policy;
	data.rule_result = NULL;
	/* We cannot anticipate processing type. But <title>'s are least probable. */
	data.processing_type = _DOCUMENT_GENERATION_TYPE | _ASSESSMENT_TYPE;

	char *resolved_text = NULL;
	if (xml_iterate_dfs(text, &resolved_text, _xccdf_text_substitution_cb, &data) != 0) {
		// Either warning or error occurred. Since prototype of this function
		// does not make possible warning notification -> We better scratch that.
		free(resolved_text);
		resolved_text = NULL;
	}
	return resolved_text;
}
```

`xccdf_policy_resolve_fix_substitution` 构造替换上下文，把处理类型设为文档生成与评估的组合，并传入当前 rule-result，对 fix 内容做深度优先遍历；返回 0 时把结果写回 fix 节点。`xccdf_policy_substitute` 则没有 rule-result，因此不含 `instance` 解析能力；只要深度优先遍历返回非零（警告或错误），它就把结果置空，等于把警告也当作整体替换失败。两个入口都依赖 XML 节点遍历回调完成替换。

### 13. CPE 字典中引用的 OVAL 相对路径前缀

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:788-819`**

```c
static char *_cpe_get_oval_href(struct cpe_dict_model *dict, struct cpe_lang_model *lang_model, const char *oval_relative_href)
{
	char *oval_href = NULL;
	if (dict != NULL || lang_model != NULL) {
		char* origin_file = NULL;
		const char* origin_file_c = NULL;

		if (dict != NULL) {
			// the href path is relative to the CPE dictionary, we need to figure out
			// a "prefixed path" to deal with the case where CPE dict is not in CWD
			origin_file_c = cpe_dict_model_get_origin_file(dict);
		} else {
			// the href path is relative to the CPE2 dictionary, we need to figure out
			// a "prefixed path" to deal with the case where CPE2 dict is not in CWD
			origin_file_c = cpe_lang_model_get_origin_file(lang_model);
		}

		// we need to strdup because dirname potentially alters the string
		origin_file = oscap_strdup(origin_file_c ? origin_file_c : "");
		char *prefix_dirname = oscap_dirname(origin_file);
		if (is_path_relative_subdir(prefix_dirname)) {
			// The path is relative. Do not overide it.
			// Chances are that ds_sds_session expects the very same href
			oval_href = oscap_strdup(oval_relative_href);
		} else {
			oval_href = oscap_sprintf("%s/%s", prefix_dirname, oval_relative_href);
		}
		free(prefix_dirname);
		free(origin_file);
	}
	return oval_href;
}
```

`_cpe_get_oval_href` 根据 CPE 字典或 CPE2 语言的来源文件计算 `dirname` 前缀：若来源目录解析为相对路径（以 `.` 开头），直接保留原 `oval_relative_href`；否则拼接 `prefix_dirname/oval_relative_href`。这样当 CPE 字典位于其他目录时，其内部相对 OVAL href 仍能相对字典所在目录解析；在数据流场景中来源可能只有逻辑路径，函数用空串复制后再取 `dirname`。

### 14. CPE1 字典的匹配与应用回调

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:846-872`**

```c
static bool _xccdf_policy_cpe_dict_cb(struct cpe_name* name, void* usr)
{
	struct cpe_check_cb_usr* cb_usr = (struct cpe_check_cb_usr*)usr;

	// We have to check all CPE1 dicts in the model.
	// cb_usr->dict has nothing to do with this callback! Do NOT touch it here.

	struct xccdf_policy_model* model = cb_usr->model;
	struct xccdf_benchmark* benchmark = xccdf_policy_model_get_benchmark(model);

	bool ret = false;

	struct cpe_dict_model* embedded_dict = xccdf_benchmark_get_cpe_list(benchmark);
	if (embedded_dict != NULL) {
		ret = cpe_name_applicable_dict(name, embedded_dict, (cpe_check_fn) _xccdf_policy_cpe_check_cb, usr);
	}
	if (ret)
		return true;

	struct oscap_iterator* dicts = oscap_iterator_new(model->cpe->dicts);
	while (!ret && oscap_iterator_has_more(dicts)) {
		struct cpe_dict_model *dict = (struct cpe_dict_model*)oscap_iterator_next(dicts);
		ret = cpe_name_applicable_dict(name, dict, (cpe_check_fn) _xccdf_policy_cpe_check_cb, usr);
	}
	oscap_iterator_free(dicts);
	return ret;
}
```

`_xccdf_policy_cpe_dict_cb` 先检查基准内嵌的 CPE 字典，若 `cpe_name_applicable_dict` 判定匹配且适用则返回 true；否则遍历策略模型 CPE 会话中的各个字典，找到任一适用项即返回 true。每次适用性判断通过 `_xccdf_policy_cpe_check_cb` 回调：它拼接 OVAL href 前缀，用 `cpe_session_lookup_oval_session` 获取或创建 OVAL 会话，调用 `oval_agent_eval_definition` 评估对应定义并仅在结果为 `OVAL_RESULT_TRUE` 时返回 true。CPE 项只要任一检查为真即适用。

### 15. CPE2 语言模型的平台表达式评估

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:912-951`**

```c
static bool xccdf_policy_model_platforms_are_applicable_lang_model(struct xccdf_policy_model *model, struct cpe_lang_model *lang_model, struct oscap_string_iterator *platforms)
{
	// at this point we know that the item has 1 or more platforms specified
	bool ret = false;

	while (oscap_string_iterator_has_more(platforms))
	{
		const char* platform = oscap_string_iterator_next(platforms);
		// Specification says that platform should begin with "#" if it is
		// a reference to a CPE2 platform. However content exists where this
		// is not strictly followed so we support both with and without "#"
		// references.

		const char* platform_shifted = platform;
		if (strlen(platform_shifted) >= 1 && *platform_shifted == '#')
		{
			// skip the "#" character
			platform_shifted++;
		}

		struct cpe_check_cb_usr* usr = malloc(sizeof(struct cpe_check_cb_usr));
		usr->model = model;
		usr->dict = NULL;
		usr->lang_model = lang_model;
		const bool applicable = cpe_platform_applicable_lang_model(platform_shifted, lang_model, (cpe_check_fn)_xccdf_policy_cpe_check_cb, (cpe_dict_fn)_xccdf_policy_cpe_dict_cb, usr);
		free(usr);

		if (applicable)
		{
			ret = true;

			if (oscap_htable_get(model->cpe->applicable_platforms, platform) == NULL) {
				oscap_htable_add(model->cpe->applicable_platforms, platform, 0);
			}
		}
	}
	oscap_string_iterator_reset(platforms);

	return ret;
}
```

`xccdf_policy_model_platforms_are_applicable_lang_model` 逐个处理条目声明的平台：允许带或不带 `#` 前缀（源码注释指出规范要求 `#` 但实际内容不一定遵守），去掉前导 `#` 后调用 `cpe_platform_applicable_lang_model`，传入 OVAL 检查回调与 CPE 字典回调；适用时把原始平台字符串加入 `applicable_platforms` 集合并置返回值为真。迭代器在结束时被重置，便于后续其他模型继续遍历同一平台列表。

### 16. 四处平台来源的“或”判定

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:953-996`**

```c
bool xccdf_policy_model_platforms_are_applicable(struct xccdf_policy_model *model, struct oscap_string_iterator *platforms)
{
	// we have to check whether the item has any platforms at all, if it has none
	// it should be applicable to all platforms
	if (!oscap_string_iterator_has_more(platforms))
		return true;

	bool ret = false;
	// We do not check whether the platform entries are valid platform refs
	// or CPE names. We let the policy_model methods do that instead.
	// Therefore we check all 4 (!) places where a platform may match.
	// CPE2 takes precedence over CPE1 in this implementation. This is not
	// dictated by the specification, it's an arbitrary choice.
	struct xccdf_benchmark* benchmark = xccdf_policy_model_get_benchmark(model);
	struct cpe_lang_model *embedded_lang_model = xccdf_benchmark_get_cpe_lang_model(benchmark);
	if (embedded_lang_model != NULL) {
		if (xccdf_policy_model_platforms_are_applicable_lang_model(model, embedded_lang_model, platforms))
			ret = true;
	}

	struct oscap_iterator *lang_models = oscap_iterator_new(model->cpe->lang_models);
	while (oscap_iterator_has_more(lang_models)) {
		struct cpe_lang_model *lang_model = (struct cpe_lang_model *) oscap_iterator_next(lang_models);
		if (xccdf_policy_model_platforms_are_applicable_lang_model(model, lang_model, platforms))
			ret = true;
	}
	oscap_iterator_free(lang_models);

	struct cpe_dict_model *embedded_dict = xccdf_benchmark_get_cpe_list(benchmark);
	if (embedded_dict != NULL) {
		if (xccdf_policy_model_platforms_are_applicable_dict(model, embedded_dict, platforms))
			ret = true;
	}

	struct oscap_iterator *dicts = oscap_iterator_new(model->cpe->dicts);
	while (oscap_iterator_has_more(dicts)) {
		struct cpe_dict_model *dict = (struct cpe_dict_model *) oscap_iterator_next(dicts);
		if (xccdf_policy_model_platforms_are_applicable_dict(model, dict, platforms))
			ret = true;
	}
	oscap_iterator_free(dicts);

	return ret;
}
```

`xccdf_policy_model_platforms_are_applicable` 先判断平台列表是否为空：空列表直接视为适用。否则依次检查基准内嵌 CPE2 语言模型、会话中加载的 CPE2 语言模型、基准内嵌 CPE1 字典、会话中加载的 CPE1 字典；任一来源判定适用即把总结果置真，但不会短路，仍会把所有来源检查一遍以填充 `applicable_platforms`。源码注释明确说明 CPE2 优先于 CPE1 只是实现选择而非规范要求；也没有对平台字符串预先做合法性分类。

### 17. 规则评估：跳过、用户指定规则、冲突与依赖

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:1090-1148`**

```c
static inline int
_xccdf_policy_rule_evaluate(struct xccdf_policy * policy, const struct xccdf_rule *rule, struct xccdf_result *result, bool parent_selected)
{
	const char* rule_id = xccdf_rule_get_id(rule);
	const bool is_selected = xccdf_policy_is_item_selected(policy, rule_id);
	const char *message = NULL;
	int report = 0;

	/* If the rule is requested to be skipped by the user using --skip-rule on
	 * the command line we will skip the evaluation of this rule. */
	if (oscap_htable_get(policy->skip_rules, rule_id) != NULL) {
		return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_SELECTED, NULL);
	}

	/* If user wants to evaluate only specific rules and the rule currently
	 * being evaluated is not among these rules, do not evaluate it and mark it
	 * as notselected. */
	if (_user_specified_rule_mode(policy) > 0) {
		if (oscap_htable_get(policy->rules, rule_id) == NULL) {
			return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_SELECTED, NULL);
		}
		oscap_htable_add(policy->rules_found, rule_id, (void *)true);
		_xccdf_policy_modify_selected_final(policy, rule_id, true);
		_warn_about_required_rules(policy, rule);

	} else {
		/* solve selects only when in --rule mode */
		if (!is_selected || !parent_selected)
			return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_SELECTED, NULL);

		// See section 7.2.3.3.2 (<xccdf:requires> and <xccdf:conflicts> Elements) of the XCCDF specification.
		if (_xccdf_policy_item_is_in_conflict(policy, XITEM(rule)) || !_xccdf_policy_item_has_all_requirements(policy, XITEM(rule))) {
			xccdf_policy_resolve_item(policy, XITEM(rule), false);
			return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_SELECTED, NULL);
		}
	}

	if (!_matches_references(policy, rule)) {
		return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_SELECTED, NULL);
	}

	/* Otherwise start reporting */
	report = xccdf_policy_report_cb(policy, XCCDF_POLICY_OUTCB_START, (void *) rule);
	if (report)
		return report;

	struct xccdf_refine_rule_internal* r_rule = oscap_htable_get(policy->refine_rules_internal, rule_id);
	xccdf_role_t role = xccdf_get_final_role(rule, r_rule);

	dI("Evaluating XCCDF rule '%s'.", rule_id);

	if (role == XCCDF_ROLE_UNCHECKED)
		return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_CHECKED, NULL);

	const bool is_applicable = xccdf_policy_model_item_is_applicable(policy->model, (struct xccdf_item*)rule);
	if (!is_applicable) {
		dI("Rule '%s' is not applicable.", rule_id);
		return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_APPLICABLE, NULL);
	}
```

`_xccdf_policy_rule_evaluate` 的第一段决定规则是否真正评估：命中 `skip_rules` 直接记 `NOT_SELECTED`；在 `--rule` 模式下，仅指定规则会被评估，其余记 `NOT_SELECTED`，并记录已找到规则、发出缺失依赖警告；普通模式下未选中、父项未选中、存在 conflict 或缺少 require（至少一个被选中实现）都会记 `NOT_SELECTED`。引用过滤不匹配也记 `NOT_SELECTED`。随后触发 `XCCDF_POLICY_OUTCB_START` 回调，取最终 role；role 为 `UNCHECKED` 记 `NOT_CHECKED`，平台不适用记 `NOT_APPLICABLE`。注意 `--rule` 模式仍会检查引用过滤与 role/platform。

### 18. 检查候选、complex-check 与 multi-check 起点

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:1150-1205`**

```c
	const struct xccdf_check *orig_check = _xccdf_policy_rule_get_applicable_check(policy, (struct xccdf_item *) rule);
	if (orig_check == NULL)
		// No candidate or applicable check found.
		return _xccdf_policy_report_rule_result(policy, result, rule, NULL, XCCDF_RESULT_NOT_CHECKED, "No candidate or applicable check found.");

	// we need to clone the check to avoid changing the original content
	struct xccdf_check *check = xccdf_check_clone(orig_check);
	if (xccdf_check_get_complex(check))
		return _xccdf_policy_report_rule_result(policy, result, rule, check, xccdf_policy_check_evaluate(policy, check), NULL);

	// Now we are evaluating single simple xccdf:check within xccdf:rule.
	// Since the fact that a check will yield multi-check is not predictable in general
	// we will evaluate the check here. (A link between rule and its only check is
	// somewhat tigher that the one between checks in complex-check tree).
	//
	// Important: if touching this code, please revisit also xccdf_policy_check_evaluate.
	const char *system_name = xccdf_check_get_system(check);
	struct oscap_list *bindings = xccdf_policy_check_get_value_bindings(policy, xccdf_check_get_exports(check));
	if (bindings == NULL)
		return _xccdf_policy_report_rule_result(policy, result, rule, check, XCCDF_RESULT_UNKNOWN, "Value bindings not found.");


	struct xccdf_check_content_ref_iterator *content_it = xccdf_check_get_content_refs(check);
	struct xccdf_check_content_ref *content;
	const char *content_name;
	const char *href;
	int ret = XCCDF_RESULT_NOT_CHECKED; // initialized for the case of no check-content-refs present
	while (xccdf_check_content_ref_iterator_has_more(content_it)) {
		message = NULL;
		content = xccdf_check_content_ref_iterator_next(content_it);
		content_name = xccdf_check_content_ref_get_name(content);
		href = xccdf_check_content_ref_get_href(content);

		if (content_name == NULL && xccdf_check_get_multicheck(check)) {
			// parent element is Rule, @multi-check is required
			struct oscap_list *oval_definition_list = _xccdf_policy_get_oval_definitions_for_href(policy, system_name, href);
			if (oval_definition_list != NULL) {
				// multi-check is supported by checking-engine
				struct oscap_iterator *oval_definition_iterator = oscap_iterator_new(oval_definition_list);
				if (!oscap_iterator_has_more(oval_definition_iterator)) {
					// Super special case when oval file contains no definitions
					// thus multi-check shall yield zero rule-results.
					report = _xccdf_policy_report_rule_result(policy, result, rule, check, XCCDF_RESULT_UNKNOWN, "No definitions found for @multi-check.");
					oscap_iterator_free(oval_definition_iterator);
					oscap_list_free(oval_definition_list, NULL);
					xccdf_check_content_ref_iterator_free(content_it);
					oscap_list_free(bindings, (oscap_destruct_func) xccdf_value_binding_free);
					return report;
				}
				while (oscap_iterator_has_more(oval_definition_iterator)) {
					struct oval_definition *oval_definition = oscap_iterator_next(oval_definition_iterator);
					if ((report = xccdf_policy_report_cb(policy, XCCDF_POLICY_OUTCB_MULTICHECK, (void *) oval_definition)) != 0) {
						break;
					}
					struct xccdf_check *cloned_check = xccdf_check_clone(check);
					xccdf_check_inject_content_ref(cloned_check, content, oval_definition_get_id(oval_definition));
```

代码先取适用检查，找不到时报告“No candidate or applicable check found.”并记 `NOT_CHECKED`；随后克隆检查以避免改动原始内容。complex-check 直接交给 `xccdf_policy_check_evaluate` 递归求值；普通检查则计算值绑定，遍历其 `check-content-ref`。当 content ref 未给 `name` 且检查开启 `multi-check` 时，代码枚举该 href 下所有 OVAL definition：没有定义时直接报告 `UNKNOWN`；否则对每个定义触发 `MULTICHECK` 回调、克隆检查并注入定义 ID，再调用 `xccdf_policy_check_evaluate` 生成独立的规则结果。若检查引擎不支持 multi-check 列表则回退为普通评估并附加提示。

### 19. multi-check 后续、检查引擎调用与取反

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:1206-1254`**

```c
					int inner_ret = xccdf_policy_check_evaluate(policy, cloned_check);
					if (inner_ret == -1) {
						xccdf_check_free(cloned_check);
						report = inner_ret;
						break;
					}
					if ((report = _xccdf_policy_report_rule_result(policy, result, rule, cloned_check, inner_ret, NULL)) != 0)
						break;
					if (oscap_iterator_has_more(oval_definition_iterator)) {
						if ((report = xccdf_policy_report_cb(policy, XCCDF_POLICY_OUTCB_START, (void *) rule)) != 0)
							break;
					}
				}
				oscap_iterator_free(oval_definition_iterator);
				oscap_list_free(oval_definition_list, NULL);
				xccdf_check_content_ref_iterator_free(content_it);
				oscap_list_free(bindings, (oscap_destruct_func) xccdf_value_binding_free);
				xccdf_check_free(check);
				return report;
			}
			else
				message = "Checking engine does not support multi-check; falling back to multi-check='false'";
		}

		struct xccdf_check_import_iterator *check_import_it = xccdf_check_get_imports(check);
		ret = xccdf_policy_evaluate_cb(policy, system_name, content_name, href, bindings, check_import_it);
		// the evaluation has filled check imports at this point, we can simply free the iterator
		xccdf_check_import_iterator_free(check_import_it);

		// the content references are basically alternatives according to the specification
		// we should go through them in the order they are defined and we are done as soon
		// as we process one of them successfully
		if ((xccdf_test_result_type_t) ret != XCCDF_RESULT_NOT_CHECKED) {
			xccdf_check_inject_content_ref(check, content, NULL);
			break;
		}
	}
	if ((xccdf_test_result_type_t) ret == XCCDF_RESULT_NOT_CHECKED)
		message = "None of the check-content-ref elements was resolvable.";

	if (role == XCCDF_ROLE_UNSCORED)
		ret = XCCDF_RESULT_INFORMATIONAL;

	xccdf_check_content_ref_iterator_free(content_it);
	oscap_list_free(bindings, (oscap_destruct_func) xccdf_value_binding_free);
	/* Negate only once */
	ret = _resolve_negate(ret, check);
	return _xccdf_policy_report_rule_result(policy, result, rule, check, ret, message);
}
```

在 multi-check 循环中，子检查返回 -1 会中断；否则逐条调用 `_xccdf_policy_report_rule_result`，如果还有下一个定义就再次触发 `OUTCB_START`。普通路径调用 `xccdf_policy_evaluate_cb` 执行检查引擎回调，并把第一个不是 `NOT_CHECKED` 的 content ref 视为成功替代项；所有引用都不可解析时记录“None of the check-content-ref elements was resolvable.”。role 为 `UNSCORED` 时结果强制改成 `INFORMATIONAL`；最后统一对检查执行一次 `_resolve_negate`，再生成规则结果。取反只做一次，减少 complex-check 嵌套时重复取反的风险。

### 20. XCCDF 条目的递归评估

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:1261-1292`**

```c
static int xccdf_policy_item_evaluate(struct xccdf_policy * policy, struct xccdf_item * item, struct xccdf_result * result, bool parent_selected)
{
    struct xccdf_item_iterator      * child_it;
    struct xccdf_item               * child;
    int ret = 0;

    xccdf_type_t itype = xccdf_item_get_type(item);

    switch (itype) {
        case XCCDF_RULE:{
			return _xccdf_policy_rule_evaluate(policy, (struct xccdf_rule *) item, result, parent_selected);
        } break;

        case XCCDF_GROUP:{
			child_it = xccdf_group_get_content((const struct xccdf_group *)item);
			while (xccdf_item_iterator_has_more(child_it)) {
				child = xccdf_item_iterator_next(child_it);
				bool is_selected = xccdf_policy_is_item_selected(policy, xccdf_item_get_id(item));
				if (is_selected) {
					// See section 7.2.3.3.2 (<xccdf:requires> and <xccdf:conflicts> Elements) of the XCCDF specification.
					if (_xccdf_policy_item_is_in_conflict(policy, item) || !_xccdf_policy_item_has_all_requirements(policy, item)) {
						xccdf_policy_resolve_item(policy, item, false);
						is_selected = false;
					}
				}
				ret = xccdf_policy_item_evaluate(policy, child, result, parent_selected && is_selected);
				if (ret != 0)
					break;
			}
			xccdf_item_iterator_free(child_it);
        } break;
        
```

`xccdf_policy_item_evaluate` 按条目类型分派：规则直接进入 `_xccdf_policy_rule_evaluate`；组则遍历子项，若组自身被选中，则先检查 conflict 与 requirements，不满足时调用 `xccdf_policy_resolve_item` 把组置为未选中，然后以 `parent_selected && is_selected` 递归评估子项。子评估返回非零时立即中断。这实现了 XCCDF 的顶层向下处理顺序，并保证父组未选中时子规则不会继续评估。

### 21. 策略模型初始化

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:1780-1802`**

```c
struct xccdf_policy_model * xccdf_policy_model_new(struct xccdf_benchmark * benchmark) {

	__attribute__nonnull__(benchmark);

	struct xccdf_policy_model       * model;

	model = malloc(sizeof(struct xccdf_policy_model));
	if (model == NULL)
		return NULL;
	memset(model, 0, sizeof(struct xccdf_policy_model));

	model->benchmark = benchmark;
	model->tailoring = NULL;
	model->policies  = oscap_list_new();
        model->callbacks = oscap_list_new();
	model->engines = oscap_list_new();

	model->cpe = cpe_session_new();

        /* Resolve document */
        xccdf_benchmark_resolve(benchmark);
	return model;
}
```

`xccdf_policy_model_new` 分配并清零模型，保存基准指针，初始化 tailoring 为空、策略列表、回调列表、引擎列表，并创建 CPE 会话 `cpe_session_new()`；最后调用 `xccdf_benchmark_resolve(benchmark)` 解析基准内部引用。该函数只建立容器与引用关系，尚未构建 profile 策略，也尚未加载外部 CPE 或 OVAL 文件；这些动作由会话载入阶段和 `xccdf_policy_model_build_all_useful_policies` 后续完成。

### 22. profile resolve 对组与规则属性的应用

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:2045-2075`**

```c
bool xccdf_policy_resolve(struct xccdf_policy * policy)
{

    struct xccdf_refine_rule_iterator   * r_rule_it;
    struct xccdf_refine_rule            * r_rule;
    struct xccdf_item                   * item;

    struct xccdf_policy_model           * policy_model  = xccdf_policy_get_model(policy);
    struct xccdf_benchmark              * benchmark     = xccdf_policy_model_get_benchmark(policy_model);
    struct xccdf_profile                * profile       = xccdf_policy_get_profile(policy);

    /* Proccess refine rules; Changing Rules and Groups */
    r_rule_it = xccdf_profile_get_refine_rules(profile);
    while (xccdf_refine_rule_iterator_has_more(r_rule_it)) {
        r_rule = xccdf_refine_rule_iterator_next(r_rule_it);
        item = xccdf_benchmark_get_item(benchmark, xccdf_refine_rule_get_item(r_rule));
        if (item != NULL) {
            /* Proccess refine rule appliement */
            /* In r_rule we have refine rule that match  - no more then one !*/
            if (xccdf_item_get_type(item) == XCCDF_GROUP) { 
                /* Perform check of weight attribute  - ignore other attributes */
                if (xccdf_refine_rule_weight_defined(r_rule)) {
                        oscap_seterr(OSCAP_EFAMILY_XCCDF, "'Weight' attribute not specified, only 'weight' attribute applies to groups items");
                        xccdf_refine_rule_iterator_free(r_rule_it);
                        return false;            
                }
                else {
                    /* Apply the rule changes */
                    xccdf_group_set_weight((struct xccdf_group *) item, xccdf_refine_rule_get_weight(r_rule) );
                }
                
```

`xccdf_policy_resolve` 遍历 profile 的 refine 规则，按 item ID 在基准中找节点：命中的组只允许 weight 属性，若未定义 weight 却出现 refine 项则报错并返回 false；规则可设置 role 与 severity；找不到节点报“Refine rule item points to nonexisting XCCDF item”并返回 false。该函数直接修改基准内存模型，返回后调用方若不想保留变更需重新载入基准；注释明确提示了这种破坏性。

### 23. 策略评估入口：结果对象与 TestResult ID

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:2158-2210`**

```c
struct xccdf_result * xccdf_policy_evaluate(struct xccdf_policy * policy)
{
    struct xccdf_benchmark          * benchmark;
    int                               ret       = -1;
    const char			    * doc_version = NULL;

    __attribute__nonnull__(policy);

    /* Add result to policy */
    struct xccdf_result * result = xccdf_result_new();

	xccdf_result_set_start_time_current(result);
	xccdf_result_set_test_system(result, "cpe:/a:redhat:openscap:" OPENSCAP_VERSION);

    /** Set ID of TestResult */
	char *id = NULL;
	if ((xccdf_policy_get_profile(policy) != NULL) && (xccdf_profile_get_id(xccdf_policy_get_profile(policy)) != NULL)) {
		id = oscap_strdup(xccdf_profile_get_id(xccdf_policy_get_profile(policy)));
		xccdf_result_set_profile(result, id);
	} else {
		id = oscap_strdup("default-profile");
	}

	dI("Evaluating a XCCDF policy with selected '%s' profile.", id);

    /* Get all constant information */
    benchmark = xccdf_policy_model_get_benchmark(xccdf_policy_get_model(policy));
    const struct xccdf_version_info* version_info = xccdf_benchmark_get_schema_version(benchmark);
    doc_version = xccdf_version_info_get_version(version_info);

	const char *rid_prefix;
#ifdef __USE_GNU
	if (strverscmp("1.2", doc_version) >= 0)
#else
	if (strcmp("1.2", doc_version) >= 0)
#endif
	{
		// we have to enforce a certain type of ids for XCCDF 1.2+
		rid_prefix = "xccdf_org.open-scap_testresult_";
	} else {
		// previous behaviour for backwards compatibility
		rid_prefix = "OSCAP-Test-";
	}
	const size_t rid_len = strlen(rid_prefix) + strlen(id) + 1; // + 1 for terminating '\0'
	char *rid = malloc(rid_len);
	snprintf(rid, rid_len, "%s%s", rid_prefix, id);
	xccdf_result_set_id(result, rid);
	free(rid);

    free(id);

	/** We need to process document top-down order.
	 * See conflicts/requires and Item Processing Algorithm */
```

`xccdf_policy_evaluate` 新建 `xccdf_result`，写入当前开始时间与测试系统标识 `cpe:/a:redhat:openscap:<版本>`；若当前有 profile 则复制 profile ID 到结果，否则使用 `default-profile`。TestResult 的 ID 前缀按 XCCDF 版本选择：1.2 及以上用 `xccdf_org.open-scap_testresult_`，更早版本沿用 `OSCAP-Test-`，再拼接 profile ID。随后按基准内容的顶层顺序迭代条目并调用 `xccdf_policy_item_evaluate`，返回 -1 时释放结果并返回空，其他非零结束循环。

### 24. 策略评估收尾：规则存在性、set-value 与平台列表

**节选位置：`src/XCCDF_POLICY/xccdf_policy.c:2211-2252`**

```c
	struct xccdf_item_iterator *item_it = xccdf_benchmark_get_content(benchmark);
	while (xccdf_item_iterator_has_more(item_it)) {
		struct xccdf_item *item = xccdf_item_iterator_next(item_it);
		ret = xccdf_policy_item_evaluate(policy, item, result, true);
		if (ret == -1) {
			xccdf_item_iterator_free(item_it);
			xccdf_result_free(result);
			return NULL;
		}
		if (ret != 0)
			break;
	}
	xccdf_item_iterator_free(item_it);

	struct oscap_htable_iterator *rit = oscap_htable_iterator_new(policy->rules);
	while (oscap_htable_iterator_has_more(rit)) {
		const char *rule_id = oscap_htable_iterator_next_key(rit);
		if (oscap_htable_get(policy->rules_found, rule_id) == NULL) {
			oscap_seterr(OSCAP_EFAMILY_XCCDF,
				"Rule '%s' not found in selected profile.", rule_id);
			oscap_htable_iterator_free(rit);
			xccdf_result_free(result);
			return NULL;
		}
	}
	oscap_htable_iterator_free(rit);

	xccdf_policy_add_final_setvalues(policy, xccdf_benchmark_to_item(benchmark), result);

	struct oscap_htable_iterator *it = oscap_htable_iterator_new(policy->model->cpe->applicable_platforms);
	while (oscap_htable_iterator_has_more(it)) {
		const char *key = oscap_htable_iterator_next_key(it);
		xccdf_result_add_applicable_platform(result, key);
	}
	oscap_htable_iterator_free(it);

    xccdf_policy_add_result(policy, result);

	xccdf_result_set_end_time_current(result);

    return result;
}
```

迭代结束后，代码检查 `--rule` 指定的每个 ID 是否在 `rules_found` 中出现过，缺失则报“Rule ... not found in selected profile.”并释放结果返回空，防止用户请求的规则被静默忽略。接着把基准与组中所有 Value 的最终值写入 TestResult 的 set-value 列表，把 CPE 会话中累积的适用平台写入结果，追加 `TestResult` 到策略、写入结束时间并返回结果。

## 三、检查引擎插件、CPE 会话与评分模型

### 25. 检查引擎插件加载与符号解析

**节选位置：`src/XCCDF_POLICY/check_engine_plugin.c:52-98`**

```c
struct check_engine_plugin_def *check_engine_plugin_load2(const char* path, bool quiet)
{
#ifndef OS_WINDOWS
	struct check_engine_plugin_def *ret = check_engine_plugin_def_new();

	const char *path_prefix = getenv("OSCAP_CHECK_ENGINE_PLUGIN_DIR");
	char *full_path = path_prefix ? oscap_sprintf("%s/%s", path_prefix, path) : oscap_strdup(path);
	// NB: valgrind reports a leak on the next line, I have confirmed this to be a false positive
	ret->module_handle = dlopen(full_path, RTLD_LAZY);
	free(full_path);

	char *error = NULL;
	if (!ret->module_handle) {
		error = dlerror();

		if (!quiet)
			oscap_seterr(OSCAP_EFAMILY_GLIBC,
				"Failed to load extra check engine from '%s'. Details: '%s'.",
				path, error);

		check_engine_plugin_def_free(ret);
		return NULL;
	}

	check_engine_plugin_entry_fn entry_fn = NULL;
	*(void **)(&entry_fn) = dlsym(ret->module_handle, STRINGIZE(OPENSCAP_CHECK_ENGINE_PLUGIN_ENTRY));

	if ((error = dlerror()) != NULL) {
		if (!quiet)
			oscap_seterr(OSCAP_EFAMILY_GLIBC,
				"Failed to retrieve module entry '%s' from loaded extra check engine '%s'. Details: '%s'.",
				STRINGIZE(OPENSCAP_CHECK_ENGINE_PLUGIN_ENTRY), path, error);

		dlclose(ret->module_handle);
		check_engine_plugin_def_free(ret);
		return NULL;
	}

	if ((*entry_fn)(ret) != 0) {
		if (!quiet)
			oscap_seterr(OSCAP_EFAMILY_GLIBC,
				"Failed to fill check_engine_plugin_def when loading check engine plugin '%s'.", path);

		dlclose(ret->module_handle);
		check_engine_plugin_def_free(ret);
		return NULL;
	}
```

`check_engine_plugin_load2` 在非 Windows 平台读取环境变量 `OSCAP_CHECK_ENGINE_PLUGIN_DIR` 作为路径前缀，调用 `dlopen(full_path, RTLD_LAZY)`；失败时按 `quiet` 决定是否写全局错误并返回空。加载成功后用 `dlsym` 解析固定入口宏 `OPENSCAP_CHECK_ENGINE_PLUGIN_ENTRY`，校验 `dlerror`，再调用入口函数填充 `check_engine_plugin_def`；任一步失败都会 `dlclose` 并释放定义。入口函数返回非零时也视为加载失败。Windows 分支直接返回空。

### 26. CPE 检查项的评估与“任一为真”

**节选位置：`src/CPE/cpedict.c:142-166`**

```c
static bool cpe_check_evaluate(const struct cpe_check* check, cpe_check_fn cb, void* usr)
{
	const char* sys = cpe_check_get_system(check);
	const char* href = cpe_check_get_href(check);
	const char* name = cpe_check_get_identifier(check);

	return cb(sys, href, name, usr);
}

bool cpe_item_is_applicable(struct cpe_item* item, cpe_check_fn cb, void* usr)
{
	struct cpe_check_iterator* checks = cpe_item_get_checks(item);

	bool ret = false;
	while (cpe_check_iterator_has_more(checks)) {
		struct cpe_check* check = cpe_check_iterator_next(checks);
		if (cpe_check_evaluate(check, cb, usr)) {
			ret = true;
			break;
		}
	}
	cpe_check_iterator_free(checks);

	return ret;
}
```

`cpe_check_evaluate` 从 CPE 检查节点读取检查系统、href 与标识符，转发给回调 `cb(sys, href, name, usr)`；`cpe_item_is_applicable` 遍历条目的所有检查，只要有一个回调返回真就立即返回真，否则返回假。也就是说 CPE 条目的适用性采用“任一检查通过即可”的语义，没有要求全部检查同时通过；回调的 `usr` 上下文在 XCCDF 路径中携带策略模型与 CPE 来源信息。

### 27. CPE 会话中的 OVAL 会话缓存与 thin 结果设置

**节选位置：`src/CPE/cpe_session.c:96-141`**

```c
struct oval_agent_session *cpe_session_lookup_oval_session(struct cpe_session *cpe, const char *prefixed_href)
{
	struct oval_agent_session* session = (struct oval_agent_session*)oscap_htable_get(cpe->oval_sessions, prefixed_href);

	if (session == NULL)
	{
		struct oscap_source *source = NULL;
		struct oscap_source *cached = _lookup_source_in_cache(cpe, prefixed_href);
		if (cached == NULL) {
			source = oscap_source_new_from_file(prefixed_href);
			cached = source;
		}
		struct oval_definition_model* oval_model = oval_definition_model_import_source(cached);
		oscap_source_free(source);

		if (oval_model == NULL)
		{
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Can't import OVAL definition model '%s' for CPE applicability checking", prefixed_href);
			return NULL;
		}

		char *prefixed_href_dup = oscap_strdup(prefixed_href);
		char *base_name = oscap_basename(prefixed_href_dup);
		free(prefixed_href_dup);
		session = oval_agent_new_session(oval_model, base_name);
		free(base_name);
		if (session == NULL) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Cannot create OVAL session for '%s' for CPE applicability checking", prefixed_href);
			return NULL;
		}
		if (cpe->thin_results) {
			struct oval_results_model *res_model = oval_agent_get_results_model(session);
			struct oval_directives_model *dir_model = oval_results_model_get_directives_model(res_model);
			// This is the worst function name in existence, despite its name,
			// it's getting the oval_result_directives of the oval_directives_model.
			// You would expect oval_directives_model_getresdirs at least, but no..
			struct oval_result_directives *dir = oval_directives_model_get_defdirs(dir_model);
			oval_result_directives_set_content(dir,  OVAL_RESULT_TRUE | OVAL_RESULT_FALSE |
							OVAL_RESULT_UNKNOWN | OVAL_RESULT_NOT_EVALUATED |
							OVAL_RESULT_NOT_APPLICABLE | OVAL_RESULT_ERROR,
							OVAL_DIRECTIVE_CONTENT_THIN);
		}
		oscap_htable_add(cpe->oval_sessions, prefixed_href, session);
	}
	return session;
}
```

`cpe_session_lookup_oval_session` 先按 `prefixed_href` 从哈希表取出缓存会话；没有缓存时先从会话的 `sources_cache` 查找已登记源，否则按路径新建文件源，再调用 `oval_definition_model_import_source` 导入模型。成功后用文件名构造 `oval_agent_new_session`，若 `thin_results` 为真，则把结果指令模型的内容级别设为 `OVAL_DIRECTIVE_CONTENT_THIN`，并把会话加入缓存。这样同一 OVAL 文件在多次 CPE 平台判定中只导入和创建一次，thin 模式也会作用于 CPE 判定使用的 OVAL 结果。

### 28. CPE2 测试表达式求值与平台适用入口

**节选位置：`src/CPE/cpelang.c:88-132`**

```c
static bool cpe_testexpr_evaluate(const struct cpe_testexpr* expr, cpe_check_fn check_cb, cpe_dict_fn dict_cb, void* usr)
{
	bool ret = false;

	switch (cpe_testexpr_get_oper(expr) & CPE_LANG_OPER_MASK) {
	case CPE_LANG_OPER_AND:
		ret = true;
		OSCAP_FOREACH(cpe_testexpr, cur, cpe_testexpr_get_meta_expr(expr),
			if (!cpe_testexpr_evaluate(cur, check_cb, dict_cb, usr)) {
				ret = false;
				break;
			}
		)
		break;
	case CPE_LANG_OPER_OR:
		OSCAP_FOREACH(cpe_testexpr, cur, cpe_testexpr_get_meta_expr(expr),
			if (cpe_testexpr_evaluate(cur, check_cb, dict_cb, usr)) {
				ret = true;
				break;
			}
		)
		break;
	case CPE_LANG_OPER_MATCH:
		ret = dict_cb(cpe_testexpr_get_meta_cpe(expr), usr);
		break;
	case CPE_LANG_OPER_CHECK:
		ret = check_cb(cpe_testexpr_get_meta_check_system(expr), cpe_testexpr_get_meta_check_href(expr), cpe_testexpr_get_meta_check_id(expr), usr);
		break;
	default:
		assert(false);
	}

	return (cpe_testexpr_get_oper(expr) & CPE_LANG_OPER_NOT) ? !ret : ret;
}

bool cpe_platform_applicable_lang_model(const char* platform, struct cpe_lang_model *lang_model, cpe_check_fn check_cb, cpe_dict_fn dict_fn, void* usr)
{
	struct cpe_platform* plat = cpe_lang_model_get_item(lang_model, platform);

	if (plat == NULL) // can't find any matching platform implies not applicable
		return false;

	const struct cpe_testexpr* expr = cpe_platform_get_expr(plat);
	return cpe_testexpr_evaluate(expr, check_cb, dict_fn, usr);
}
```

`cpe_testexpr_evaluate` 按操作符分派：`AND` 初始为真，任一子表达式失败即假；`OR` 初始为假，任一子表达式为真即真；`MATCH` 调用 CPE 字典回调；`CHECK` 调用 OVAL 检查回调；最后若操作符带 `NOT` 位则整体取反。`cpe_platform_applicable_lang_model` 先按平台 ID 查语言模型条目，找不到直接返回假，找到则求值其表达式。该求值是递归的，结合 `NOT` 位可实现任意布尔组合的平台约束。

## 静态观察与未执行声明

- 本注释全部结论来自固定提交源码的静态阅读，没有运行 `oscap`、XCCDF 评估、CPE 判定、OVAL 评估、插件加载或评分计算。
- 静态可见边界：`xccdf_policy_model_platforms_are_applicable` 不短路并会持续记录适用平台，CPE2 与 CPE1 的先后只是实现选择；`--rule` 模式会绕过普通选择解析但仍检查引用、role 与平台；`xccdf_policy_resolve` 直接修改基准内存模型；multi-check 逐定义产出多条规则结果；插件加载依赖环境变量前缀与固定入口符号。以上均未在运行环境复现，未实测。
- 需要核对原文时，按每节题注的 `路径:起-止` 打开 [上游原文/README.md](../上游原文/README.md) 所列归档目录中的对应文件；完整性校验见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
