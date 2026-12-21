# 拆解注释 03：OVAL 定义模型与结果比较

本注释围绕 OVAL 定义模型的载入与查询、变量绑定、XML 解析、会话与代理入口、探针查询以及 OVAL 结果比较与条件树求值，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`（标签 `1.4.6`）的仓库相对路径，代码块由构建脚本从 Git blob 原文按闭区间抽取。内容均为静态阅读，未安装、编译或执行 `oscap` 及 OVAL 探针，结论未经运行验证。

## 一、OVAL 定义模型导入、查询与优化

### 1. 定义模型导入与失败清理

**节选位置：`src/OVAL/oval_defModel.c:225-253`**

```c
static inline int _oval_definition_model_merge_source(struct oval_definition_model *model, struct oscap_source *source)
{
	/* setup context */
	struct oval_parser_context context;
	context.reader = oscap_source_get_xmlTextReader(source);
	if (context.reader == NULL) {
		return -1;
	}
	context.definition_model = model;
	context.user_data = NULL;
	/* jump into oval_definitions */
	while (xmlTextReaderRead(context.reader) == 1
		&& xmlTextReaderNodeType(context.reader) != XML_READER_TYPE_ELEMENT) ;
	/* start parsing */
	int ret = oval_definition_model_parse(context.reader, &context);
	xmlFreeTextReader(context.reader);
	return ret;
}

struct oval_definition_model *oval_definition_model_import_source(struct oscap_source *source)
{
        struct oval_definition_model *model = oval_definition_model_new();
	int ret = _oval_definition_model_merge_source(model, source);
        if (ret == -1 ) {
                oval_definition_model_free(model);
                model = NULL;
        }
	return model;
}
```

`_oval_definition_model_merge_source` 从 `oscap_source` 取得 `xmlTextReader`，构造只含定义模型与空用户数据的解析上下文，先推进到首个元素，再调用 `oval_definition_model_parse` 解析，最后释放 reader。`oval_definition_model_import_source` 新建模型后调用合并函数；返回 -1 时释放模型并返回空指针。合并函数与导入函数的组合既支持从单个文件建立模型，也支持把多个 OVAL 定义源导入同一模型；reader 获取失败时直接返回 -1，不创建部分模型。

### 2. 五类对象的哈希表查询

**节选位置：`src/OVAL/oval_defModel.c:255-288`**

```c
struct oval_definition *oval_definition_model_get_definition(struct oval_definition_model *model, const char *key)
{
	__attribute__nonnull__(model);

	return (struct oval_definition *)oval_string_map_get_value(model->definition_map, key);
}

struct oval_test *oval_definition_model_get_test(struct oval_definition_model *model, const char *key)
{
	__attribute__nonnull__(model);

	return (struct oval_test *)oval_string_map_get_value(model->test_map, key);
}

struct oval_object *oval_definition_model_get_object(struct oval_definition_model *model, const char *key)
{
	__attribute__nonnull__(model);

	return (struct oval_object *)oval_string_map_get_value(model->object_map, key);
}

struct oval_state *oval_definition_model_get_state(struct oval_definition_model *model, const char *key)
{
	__attribute__nonnull__(model);

	return (struct oval_state *)oval_string_map_get_value(model->state_map, key);
}

struct oval_variable *oval_definition_model_get_variable(struct oval_definition_model *model, const char *key)
{
	__attribute__nonnull__(model);

	return (struct oval_variable *)oval_string_map_get_value(model->variable_map, key);
}
```

五个 getter 分别从 `definition_map`、`test_map`、`object_map`、`state_map`、`variable_map` 中按字符串 key 查询并返回对应指针，均声明模型非空属性。它们只做表查询，不创建缺失对象；解析过程中需要“取已有对象或新建”的位置会使用另一组 `get_new_*` 接口。由于模型内部统一以 ID 字符串为键，跨 definition/test/object/state 的前向引用可以先占位后填充，而不要求 XML 中按依赖顺序排列。

### 3. 外部变量模型的绑定循环

**节选位置：`src/OVAL/oval_defModel.c:302-317`**

```c
	evar_id_itr = oval_variable_model_get_variable_ids(varmodel);
	while (oval_string_iterator_has_more(evar_id_itr)) {
		char *evar_id;
		struct oval_variable *var;

		evar_id = oval_string_iterator_next(evar_id_itr);
		var = oval_definition_model_get_variable(defmodel, evar_id);
		if (!var)
			continue;

		oval_variable_bind_ext_var(var, varmodel, evar_id);
	}
	oval_string_iterator_free(evar_id_itr);

	return 0;
}
```

`oval_definition_model_bind_variable_model` 把变量模型加入 `bound_variable_models` 集合后，遍历该变量模型声明的全部变量 ID：先在定义模型中按 ID 找同名变量，找不到则跳过；找到则调用 `oval_variable_bind_ext_var` 把变量模型中的值绑定到该变量。只有定义模型中实际存在的外部变量才会被绑定，变量文件里多余的变量被静默忽略；绑定用的集合随后由模型统一持有。

### 4. 按 filter 传播优化对象集合

**节选位置：`src/OVAL/oval_defModel.c:584-636`**

```c
void oval_definition_model_optimize_by_filter_propagation(struct oval_definition_model *model)
{
	struct oval_object_iterator *obj_itr;
	struct oval_string_map *processed_obj_map;

	processed_obj_map = oval_string_map_new();

	obj_itr = oval_definition_model_get_objects(model);
	while (oval_object_iterator_has_more(obj_itr)) {
		struct oval_object *obj;
		char *obj_id;
		struct oval_object_content_iterator *cont_itr;
		struct oval_object_content *cont;
		struct oval_setobject *set;
		struct oval_filter_iterator *filter_itr;

		obj = oval_object_iterator_next(obj_itr);
		obj_id = oval_object_get_id(obj);
		if (oval_string_map_get_value(processed_obj_map, obj_id) != NULL)
			continue;

		oval_string_map_put(processed_obj_map, obj_id, obj);

		cont_itr = oval_object_get_object_contents(obj);
		if (!oval_object_content_iterator_has_more(cont_itr)) {
			oval_object_content_iterator_free(cont_itr);
			continue;
		}

		cont = oval_object_content_iterator_next(cont_itr);
		oval_object_content_iterator_free(cont_itr);
		if (oval_object_content_get_type(cont) != OVAL_OBJECTCONTENT_SET)
			continue;

		set = oval_object_content_get_setobject(cont);
		if (oval_setobject_get_type(set) == OVAL_SET_AGGREGATE) {
			_fp_set_recurse(model, set, obj_id);
			continue;
		}

		filter_itr = oval_setobject_get_filters(set);
		if (!oval_filter_iterator_has_more(filter_itr)) {
			oval_filter_iterator_free(filter_itr);
			continue;
		}
		oval_filter_iterator_free(filter_itr);

		oval_set_propagate_filters(model, set, obj_id);
	}
	oval_object_iterator_free(obj_itr);

	oval_string_map_free(processed_obj_map, NULL);
}
```

`oval_definition_model_optimize_by_filter_propagation` 遍历定义模型中的全部对象，并用 `processed_obj_map` 避免对同一 ID 重复处理。对象内容不是集合时跳过；集合类型为 `OVAL_SET_AGGREGATE` 时递归调用 `_fp_set_recurse` 向下传播；否则读取集合的 filter 列表，存在 filter 时调用 `oval_set_propagate_filters` 把过滤条件下推到子集合。它在代理会话创建时被调用，用于减少后续对象收集和比较的候选集。

### 5. 仅有 OVAL 命名空间的顶层节点被解析

**节选位置：`src/OVAL/oval_parser.c:139-191`**

```c
int oval_definition_model_parse(xmlTextReaderPtr reader, struct oval_parser_context *context)
{
	const char *tagname_generator = "generator";
	const char *tagname_definitions = "definitions";
	const char *tagname_tests = "tests";
	const char *tagname_objects = "objects";
	const char *tagname_states = "states";
	const char *tagname_variables = "variables";

	int depth = xmlTextReaderDepth(reader);
	int ret = 0;

	xmlTextReaderRead(reader);
	while ((xmlTextReaderDepth(reader) > depth) && (ret != -1 )) {
		if (xmlTextReaderNodeType(reader) == XML_READER_TYPE_ELEMENT) {
			char *tagname = (char *)xmlTextReaderLocalName(reader);
			char *namespace = (char *)xmlTextReaderNamespaceUri(reader);

			int is_oval = 0;
			if (namespace != NULL) {
				is_oval = strcmp((const char *)OVAL_DEFINITIONS_NAMESPACE, namespace) == 0;
			}
			if (is_oval && (strcmp(tagname, tagname_definitions) == 0)) {
				ret = oval_parser_parse_tag(reader, context, &oval_definition_parse_tag, NULL);
			} else if (is_oval && strcmp(tagname, tagname_tests) == 0) {
				ret = oval_parser_parse_tag(reader, context, &oval_test_parse_tag, NULL);
			} else if (is_oval && strcmp(tagname, tagname_objects) == 0) {
				ret =  oval_parser_parse_tag(reader, context, &oval_object_parse_tag, NULL);
			} else if (is_oval && strcmp(tagname, tagname_states) == 0) {
				ret =  oval_parser_parse_tag(reader, context, &oval_state_parse_tag, NULL);
			} else if (is_oval && strcmp(tagname, tagname_variables) == 0) {
				ret =  oval_parser_parse_tag(reader, context, &oval_variable_parse_tag, NULL);
			} else if (is_oval && strcmp(tagname, tagname_generator) == 0) {
				struct oval_generator *gen;
				gen = oval_definition_model_get_generator(context->definition_model);
				ret = oval_parser_parse_tag(reader, context, &oval_generator_parse_tag, gen);
			} else {
				dW("Unprocessed tag: <%s:%s>.", namespace, tagname);
				oval_parser_skip_tag(reader, context);
			}

			free(tagname);
			free(namespace);
		} else {
			if (xmlTextReaderRead(reader) != 1) {
				ret = -1;
				break;
			}
		}
	}

	return ret;
}
```

`oval_definition_model_parse` 记录当前深度并循环读取子节点，只处理命名空间等于 `OVAL_DEFINITIONS_NAMESPACE` 的 `definitions`、`tests`、`objects`、`states`、`variables` 与 `generator` 六类元素，分别调用对应解析器；其他节点发出“未处理标签”警告并调用 `oval_parser_skip_tag` 跳过。解析器返回 -1 时循环立即停止；读取到文件结束却未读到预期深度时也置 -1。因此带有伪造命名空间的同名顶层节点不会被导入模型。

### 6. OVAL definition 属性解析

**节选位置：`src/OVAL/oval_definition.c:432-456`**

```c
int oval_definition_parse_tag(xmlTextReaderPtr reader, struct oval_parser_context *context, void *usr)
{
	struct oval_definition_model *model = context->definition_model;
	char *id = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "id");
	struct oval_definition *definition = oval_definition_model_get_new_definition(model, id);
	free(id);
	id = NULL;

	char *version = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "version");
	if (version != NULL) {
		oval_definition_set_version(definition, atoi(version));
	}
	free(version);
	version = NULL;

	char *class = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "class");
	oval_definition_set_class(definition, oval_definition_class_enum(class));
	free(class);
	class = NULL;

	int deprecated = oval_parser_boolean_attribute(reader, "deprecated", 0);
	oval_definition_set_deprecated(definition, deprecated);
	int return_code = oval_parser_parse_tag(reader, context, &_oval_definition_parse_tag, definition);
	return return_code;
}
```

`oval_definition_parse_tag` 读取 `id` 后通过 `oval_definition_model_get_new_definition` 取得或创建模型定义；存在 `version` 时用 `atoi` 写入；`class` 通过枚举映射设置；`deprecated` 由布尔属性辅助函数解析且默认 0。随后调用通用解析器处理子元素：`metadata` 交给元数据解析器，`criteria` 交给条件解析器，其他标签只打调试信息并跳过。`id` 缺失时并未在此层显式报错，而是依赖 `get_new_definition` 与后续流程的行为。

### 7. OVAL test 属性、检查语义与存在性默认值

**节选位置：`src/OVAL/oval_test.c:379-437`**

```c
int oval_test_parse_tag(xmlTextReaderPtr reader, struct oval_parser_context *context, void *usr)
{
	int ret = 0;
	char *comm = NULL;
	char *version = NULL;
	struct oval_definition_model *model = context->definition_model;

	char *id = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "id");
	if (id == NULL) {
		dW("Found test element without id attribute. Ignoring");
		return 1;
	}
	struct oval_test *test = oval_definition_model_get_new_test(model, id);

	oval_subtype_t subtype = oval_subtype_parse(reader);
	if (subtype == OVAL_SUBTYPE_UNKNOWN) {
		dI("Unknown test type %s, using independent/unknown", id);
		subtype = OVAL_INDEPENDENT_UNKNOWN;
	}
	oval_test_set_subtype(test, subtype);

	oval_operator_t ste_operator = oval_operator_parse(reader, "state_operator", OVAL_OPERATOR_AND);
	oval_test_set_state_operator(test, ste_operator);

	oval_check_t check = oval_check_parse(reader, "check", OVAL_CHECK_UNKNOWN);
	if (check == OVAL_CHECK_NONE_EXIST) {
		dW("The 'none exist' CheckEnumeration value has been deprecated. "
		   "Converted to check='none satisfy' and check_existence='none exist'.");
		oval_test_set_check(test, OVAL_CHECK_NONE_SATISFY);
		oval_test_set_existence(test, OVAL_NONE_EXIST);
	} else {
		oval_existence_t existence;

		oval_test_set_check(test, check);
		existence = oval_existence_parse(reader, "check_existence", OVAL_AT_LEAST_ONE_EXISTS);
		oval_test_set_existence(test, existence);
	}

	comm = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "comment");
	if (comm != NULL) {
		oval_test_set_comment(test, comm);
	}

	int deprecated = oval_parser_boolean_attribute(reader, "deprecated", 0);
	oval_test_set_deprecated(test, deprecated);

	version = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "version");
	if (version != NULL) {
		oval_test_set_version(test, atoi(version));
	}


	ret = oval_parser_parse_tag(reader, context, &_oval_test_parse_tag, test);

	free(version);
	free(comm);
	free(id);
	return ret;
}
```

`oval_test_parse_tag` 要求 test 必须有 `id`，否则发出警告并返回 1 跳过；子类型由 `oval_subtype_parse` 解析，未知类型降级为 `OVAL_INDEPENDENT_UNKNOWN`。`state_operator` 默认 `AND`；`check` 默认 `UNKNOWN`。旧枚举 `none exist` 被弃用时，会转换成 `check='none satisfy'` 加 `check_existence='none exist'`；否则 `check_existence` 解析默认值为 `OVAL_AT_LEAST_ONE_EXISTS`。随后读取注释、弃用标记与版本，再解析对象与状态引用。这个默认组合（至少一个对象存在且默认检查语义为 unknown）直接影响未声明属性时的评估结果。

### 8. OVAL object 属性解析与未知子类型降级

**节选位置：`src/OVAL/oval_object.c:343-379`**

```c
int oval_object_parse_tag(xmlTextReaderPtr reader, struct oval_parser_context *context, void *usr)
{
	int ret;
	char *comm = NULL;
	char *version = NULL;
	struct oval_definition_model *model = context->definition_model;

	char *id = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "id");
	struct oval_object *object = oval_definition_model_get_new_object(model, id);

	oval_subtype_t subtype = oval_subtype_parse(reader);
	if ( subtype == OVAL_SUBTYPE_UNKNOWN) {
		dI("Unknown object %s, using independent/unknown", id);
		subtype = OVAL_INDEPENDENT_UNKNOWN;
	}
	oval_object_set_subtype(object, subtype);

	comm = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "comment");
	if (comm != NULL) {
		oval_object_set_comment(object, comm);
	}

	int deprecated = oval_parser_boolean_attribute(reader, "deprecated", 0);
	oval_object_set_deprecated(object, deprecated);

	version = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "version");
	if (version != NULL) {
		oval_object_set_version(object, atoi(version));
	}

	ret = oval_parser_parse_tag(reader, context, &_oval_object_parse_tag, object);

	free(id);
	free(comm);
	free(version);
	return ret;
}
```

`oval_object_parse_tag` 读取 ID 并取得或创建对象，解析子类型；未知子类型降级为 `OVAL_INDEPENDENT_UNKNOWN` 并记录调试信息。随后读取可选注释、`deprecated`（默认 0）和 `version`，再调用 `_oval_object_parse_tag` 处理子元素。与 test 不同，object 在这段外层入口没有对缺失 `id` 做显式检查，而是直接交给模型创建接口；未知子类型的对象在探针阶段通常落到不支持分支。

### 9. OVAL state 属性解析与默认 AND

**节选位置：`src/OVAL/oval_state.c:297-327`**

```c
int oval_state_parse_tag(xmlTextReaderPtr reader, struct oval_parser_context *context, void *usr)
{
	struct oval_definition_model *model = context->definition_model;
	char *id = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "id");
	struct oval_state *state = oval_definition_model_get_new_state(model, id);
	oval_subtype_t subtype = oval_subtype_parse(reader);
	if (subtype == OVAL_SUBTYPE_UNKNOWN) {
		dI("Unknown state type %s, using independent/unknown", id);
		subtype = OVAL_INDEPENDENT_UNKNOWN;
	}
	free(id);
	oval_state_set_subtype(state, subtype);
	char *comm = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "comment");
	if (comm != NULL) {
		oval_state_set_comment(state, comm);
		free(comm);
		comm = NULL;
	}
	int deprecated = oval_parser_boolean_attribute(reader, "deprecated", 0);
	oval_state_set_deprecated(state, deprecated);
	char *version = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "version");
	if (version != NULL) {
		oval_state_set_version(state, atoi(version));
	}
	free(version);
	oval_operator_t operator = oval_operator_parse(reader, "operator", OVAL_OPERATOR_AND);
	oval_state_set_operator(state, operator);

	int return_code = oval_parser_parse_tag(reader, context, &_oval_state_parse_tag, state);
	return return_code;
}
```

`oval_state_parse_tag` 取得 ID 并创建或复用 state，解析子类型；未知类型降级为 `OVAL_INDEPENDENT_UNKNOWN`。随后读取可选注释、`deprecated`、`version`，并解析 `operator` 属性，默认值为 `OVAL_OPERATOR_AND`，再解析 state 内部的实体内容。state 的 operator 决定多个实体比较结果如何汇总，默认 AND 意味着所有实体条件都必须满足。

### 10. criteria、criterion 与 extend_definition 的解析

**节选位置：`src/OVAL/oval_criteriaNode.c:374-442`**

```c
int oval_criteria_parse_tag(xmlTextReaderPtr reader, struct oval_parser_context *context, oval_criteria_consumer consumer, void *user)
{
	char *tagname = (char *)xmlTextReaderLocalName(reader);
	xmlChar *namespace = xmlTextReaderNamespaceUri(reader);
	oval_criteria_node_type_t type = OVAL_NODETYPE_UNKNOWN;
	if (strcmp(tagname, "criteria") == 0)
		type = OVAL_NODETYPE_CRITERIA;
	else if (strcmp(tagname, "criterion") == 0)
		type = OVAL_NODETYPE_CRITERION;
	else if (strcmp(tagname, "extend_definition") == 0)
		type = OVAL_NODETYPE_EXTENDDEF;
	int return_code;
	if (type != OVAL_NODETYPE_UNKNOWN) {
		assert(context != NULL);	/* This is not asserted as attribute, because we
						   can pass NULL pointer in case of OVAL_NODETYPE_UNKNOWN */
		struct oval_criteria_node *node = oval_criteria_node_new(context->definition_model, type);
		if (node == NULL) {
			free(tagname);
			free(namespace);
			return 1;
		}
		node->type = type;
		char *comm = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "comment");
		if (comm != NULL) {
			oval_criteria_node_set_comment(node, comm);
			free(comm);
			comm = NULL;
		}
		oval_criteria_node_set_negate(node, oval_parser_boolean_attribute(reader, "negate", 0));
		oval_criteria_node_set_applicability_check(node, oval_parser_boolean_attribute(reader, "applicability_check", 0));
		return_code = 0;
		switch (oval_criteria_node_get_type(node)) {
		case OVAL_NODETYPE_CRITERIA:{
				struct oval_criteria_node_CRITERIA *criteria =
				    (struct oval_criteria_node_CRITERIA *)node;
				oval_operator_t operator = oval_operator_parse(reader, "operator", OVAL_OPERATOR_AND);
				oval_criteria_node_set_operator((struct oval_criteria_node *)criteria, operator);
				return_code = oval_parser_parse_tag(reader, context, &_oval_criteria_subnode_consumer, criteria);
			} break;
		case OVAL_NODETYPE_CRITERION:{
				char *test_ref = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "test_ref");
				struct oval_definition_model *model = context->definition_model;
				struct oval_test *test = oval_definition_model_get_new_test(model, test_ref);
				free(test_ref);
				test_ref = NULL;
				oval_criteria_node_set_test(node, test);
			} break;
		case OVAL_NODETYPE_EXTENDDEF:{
				char *definition_ref = (char *)xmlTextReaderGetAttribute(reader, BAD_CAST "definition_ref");
				struct oval_definition_model *model = context->definition_model;
				struct oval_definition *definition = oval_definition_model_get_new_definition(model, definition_ref);
				oval_criteria_node_set_definition(node, definition);
				free(definition_ref);
				definition_ref = NULL;
			}
		case OVAL_NODETYPE_UNKNOWN:
			break;
		}
		//oval_parser_parse_tag(reader, context,&_oval_criteria_parse_tag,node);
		(*consumer) (node, user);
	} else {
		return_code = 1;
		dW("Invalid node type: OVAL_NODETYPE_UNKNOWN.");
		oval_parser_skip_tag(reader, context);
	}
	free(tagname);
	free(namespace);
	return return_code;
}
```

`oval_criteria_parse_tag` 按本地名识别 `criteria`、`criterion`、`extend_definition`，未知类型发出警告、返回 1 并跳过子树。对已知节点，先创建条件节点并读取注释、`negate`（默认 0）与 `applicability_check`（默认 0）。`criteria` 解析 `operator`（默认 AND）并递归解析子节点；`criterion` 读取 `test_ref` 并取得或创建 test；`extend_definition` 读取 `definition_ref` 并取得或创建 definition。最后统一回调 consumer 把节点交给上层。`negate` 与 applicability 标记均以节点为单位保存。

## 二、OVAL 变量计算、绑定与会话入口

### 11. 本地变量计算与空值判错

**节选位置：`src/OVAL/oval_variable.c:417-456`**

```c
int oval_syschar_model_compute_variable(struct oval_syschar_model *sysmod, struct oval_variable *variable)
{
	oval_variable_LOCAL_t *var;
	struct oval_component *component;
	struct oval_value_iterator *val_itr;

	__attribute__nonnull__(variable);

	if (variable->type != OVAL_VARIABLE_LOCAL)
		return 0;

	var = (oval_variable_LOCAL_t *) variable;
	if (var->flag != SYSCHAR_FLAG_UNKNOWN)
		return 0;

	component = var->component;
        if (component) {
		if (!var->values)
			var->values = oval_collection_new();
		var->flag = oval_component_compute(sysmod, component, var->values);
	} else {
		dW("NULL component bound to a variable, id: %s.", var->id);
		return -1;
        }

	switch (var->flag) {
	case SYSCHAR_FLAG_COMPLETE:
	case SYSCHAR_FLAG_INCOMPLETE:
		break;
	default:
		return 0;
	}

	val_itr = oval_variable_get_values(variable);
	if (!oval_value_iterator_has_more(val_itr))
		var->flag = SYSCHAR_FLAG_ERROR;
	oval_value_iterator_free(val_itr);

        return 0;
}
```

`oval_syschar_model_compute_variable` 只处理类型为 `OVAL_VARIABLE_LOCAL` 且 flag 仍为 `SYSCHAR_FLAG_UNKNOWN` 的变量；组件为空时警告并返回 -1；否则创建值集合，调用 `oval_component_compute` 计算组件结果并写入变量 flag。若计算结果为 `COMPLETE` 或 `INCOMPLETE`，还会检查值集合是否非空，空集合被改写为 `SYSCHAR_FLAG_ERROR`；其他 flag 直接返回 0。该逻辑把“计算成功但没有任何值”明确视为错误，而不是假或未知。

### 12. 外部变量允许值与约束校验

**节选位置：`src/OVAL/oval_variable.c:924-962`**

```c
static int oval_variable_validate_ext_var(oval_variable_EXTERNAL_t *var, struct oval_collection *oval_values)
{
	if (oval_values == NULL)
		return 1;

	int retval = 0;
	if (!oval_collection_is_empty(var->possible_values) ||
		!oval_collection_is_empty(var->possible_restrictions)) {
		/* Check that the value of variable is allowed */
		struct oval_iterator *values = oval_collection_iterator(oval_values);
		while (!retval && oval_collection_iterator_has_more(values)) {
			struct oval_value *value = oval_collection_iterator_next(values);
			const char *text = oval_value_get_text(value);
			int found = 0;
			struct oval_iterator *possible_values = oval_collection_iterator(var->possible_values);
			while(!found && oval_collection_iterator_has_more(possible_values)) {
				struct oval_variable_possible_value *pv = oval_collection_iterator_next(possible_values);
				const char *constraint = pv->value;
				if (strcmp(text, constraint) == 0) {
					found = 1;
				}
			}
			oval_collection_iterator_free(possible_values);
			struct oval_iterator *possible_restrictions = oval_collection_iterator(var->possible_restrictions);
			while(!found && oval_collection_iterator_has_more(possible_restrictions)) {
				struct oval_variable_possible_restriction *pr = oval_collection_iterator_next(possible_restrictions);
				if (oval_value_satisfies_possible_restriction(value, pr)) {
					found = 1;
				}
			}
			oval_collection_iterator_free(possible_restrictions);
			if (!found) {
				retval = 1;
			}
		}
		oval_collection_iterator_free(values);
	}
	return retval;
}
```

`oval_variable_validate_ext_var` 在值集合为空时返回 1；若变量定义了 `possible_values` 或 `possible_restrictions`，则遍历传入的每个值：先检查是否与某个允许值字符串相等，再检查是否满足某个 possible restriction；任一条件不满足就把 `retval` 置 1 并停止后续检查。没有任何允许值或约束定义时直接返回 0，表示接受任意值。约束检查按值进行，任一值不合法就拒绝整组绑定。

### 13. 外部变量绑定结果与状态标记

**节选位置：`src/OVAL/oval_variable.c:964-983`**

```c
int oval_variable_bind_ext_var(struct oval_variable *var, struct oval_variable_model *varmod, char *extvar_id)
{
	oval_variable_EXTERNAL_t *evar;

	if (var->type != OVAL_VARIABLE_EXTERNAL) {
		dW("Attempt to bind a non-external variable, id: %s, type: %s.", var->id, oval_variable_type_get_text(var->type));
		return 2;
	}

	evar = (oval_variable_EXTERNAL_t *) var;
	struct oval_collection *values_ref = oval_variable_model_get_values_ref(varmod, extvar_id);
	if (oval_variable_validate_ext_var(evar, values_ref)) {
		evar->flag = SYSCHAR_FLAG_DOES_NOT_EXIST;
		return 1;
	} else {
		evar->values_ref = values_ref;
		evar->flag = SYSCHAR_FLAG_COMPLETE;
		return 0;
	}
}
```

`oval_variable_bind_ext_var` 先检查变量类型是否为 `EXTERNAL`，不是则警告并返回 2；随后从变量模型中取对应值集合，并交给 `oval_variable_validate_ext_var` 校验。校验失败时把变量 flag 置为 `SYSCHAR_FLAG_DOES_NOT_EXIST` 并返回 1；校验成功则保存 `values_ref`、把 flag 置为 `SYSCHAR_FLAG_COMPLETE` 并返回 0。调用方在绑定返回非零时通常把该变量视为不存在或不可用，而不是使用默认值。

### 14. OVAL 会话载入定义：独立文件与数据流组件

**节选位置：`src/OVAL/oval_session.c:205-256`**

```c
static int oval_session_load_definitions(struct oval_session *session)
{
	__attribute__nonnull__(session);
	__attribute__nonnull__(session->source);

	oscap_document_type_t type = oscap_source_get_scap_type(session->source);
	if (type != OSCAP_DOCUMENT_OVAL_DEFINITIONS && type != OSCAP_DOCUMENT_SDS) {
		oscap_seterr(OSCAP_EFAMILY_OVAL, "Type mismatch: %s. Expecting %s "
			"or %s but found %s.", oscap_source_readable_origin(session->source),
			oscap_document_type_to_string(OSCAP_DOCUMENT_OVAL_DEFINITIONS),
			oscap_document_type_to_string(OSCAP_DOCUMENT_SDS),
			oscap_document_type_to_string(type));
		return 1;
	}
	else {
		if (session->validation && !oval_session_validate(session, session->source, type))
			return 1;
	}

	if (oscap_source_get_scap_type(session->source) == OSCAP_DOCUMENT_SDS) {
		if ((session->sds_session = ds_sds_session_new_from_source(session->source)) == NULL) {
			return 1;
		}
		ds_sds_session_configure_remote_resources(session->sds_session, session->fetch_remote_resources, session->local_files, session->progress);
		ds_sds_session_set_datastream_id(session->sds_session, session->datastream_id);
		if (ds_sds_session_register_component_with_dependencies(session->sds_session,
					"checks", session->component_id, "oval.xml") != 0) {
			return 1;
		}

		session->oval.definitions = ds_sds_session_get_component_by_href(session->sds_session, "oval.xml");
		if (session->oval.definitions == NULL) {
			oscap_seterr(OSCAP_EFAMILY_OVAL, "Internal error: OVAL file was not found in "
					"Source DataStream session cache!");
			return 1;
		}
	}
	else {
		session->oval.definitions = session->source;
	}

	/* import OVAL Definitions */
	if (session->def_model) oval_definition_model_free(session->def_model);
	session->def_model = oval_definition_model_import_source(session->oval.definitions);
	if (session->def_model == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OVAL, "Failed to import the OVAL Definitions from '%s'.",
				oscap_source_readable_origin(session->oval.definitions));
		return 1;
	}

	return 0;
}
```

`oval_session_load_definitions` 只接受 `OVAL_DEFINITIONS` 或 `SDS` 两种文档类型，其他类型以“Type mismatch”返回 1；启用校验时先调用 `oval_session_validate`。SDS 路径创建数据流会话、配置远程资源、设置数据流 ID，并按容器 `checks` 与组件 ID 注册依赖，随后从缓存中取 `oval.xml`；独立文件路径直接使用源。最后释放旧定义模型并调用 `oval_definition_model_import_source` 导入，失败时报错返回 1。该函数把独立 OVAL 评估与数据流内 OVAL 评估合并到同一模型入口。

### 15. 代理会话创建与产品名写入

**节选位置：`src/OVAL/oval_session.c:311-338`**

```c
static int oval_session_setup_agent(struct oval_session *session)
{
	__attribute__nonnull__(session);

	char *path_clone;

	path_clone = oscap_strdup(oscap_source_readable_origin(session->oval.definitions));
	if (path_clone == NULL) {
		return 1;
	}

	/* free the previous Agent session if this function was already called */
	if (session->sess)
		oval_agent_destroy_session(session->sess);

	char *base_name = oscap_basename(path_clone);
	session->sess = oval_agent_new_session(session->def_model, base_name);
	free(base_name);
	if (session->sess == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OVAL, "Failed to create a new agent session.");
		free(path_clone);
		return 1;
	}
	free(path_clone);

	oval_agent_set_product_name(session->sess, (char *)oscap_productname);
	return 0;
}
```

`oval_session_setup_agent` 复制定义源的可读来源名，若已有代理会话则先销毁，再用文件名调用 `oval_agent_new_session`；创建失败报错并释放临时字符串。成功后调用 `oval_agent_set_product_name` 写入 OpenSCAP 产品名。每次按 ID 评估或全量评估都会重新建立代理会话，因此上一轮的结果系统、探针会话与变量绑定不会复用；这既隔离了评估，也意味着全量评估成本与定义规模线性相关。

### 16. 按定义 ID 评估与全量评估

**节选位置：`src/OVAL/oval_session.c:340-382`**

```c
int oval_session_evaluate_id(struct oval_session *session, const char *id, oval_result_t *result)
{
	__attribute__nonnull__(session);

	if (id == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OVAL, "No OVAL Definion id set.");
		return 1;
	}

	if (oval_session_setup_agent(session) != 0) {
		return 1;
	}

	oval_agent_eval_definition(session->sess, id);
	*result = OVAL_RESULT_NOT_EVALUATED;
	oval_agent_get_definition_result(session->sess, id, result);
	if (oscap_err()) {
		return 1;
	}

	session->res_model = oval_agent_get_results_model(session->sess);

	return 0;
}

int oval_session_evaluate(struct oval_session *session, agent_reporter fn, void *arg)
{
	__attribute__nonnull__(session);

	if (oval_session_setup_agent(session) != 0) {
		return 1;
	}

	oval_agent_eval_system(session->sess, fn, arg);
	if (oscap_err()) {
		return 1;
	}

	session->res_model = oval_agent_get_results_model(session->sess);

	dI("OVAL evaluation successfully finished.");
	return 0;
}
```

`oval_session_evaluate_id` 要求 ID 非空，建立代理会话后调用 `oval_agent_eval_definition`，先把输出参数初始化为 `NOT_EVALUATED`，再读取该定义结果；只要全局错误缓冲非空就返回 1，否则缓存结果模型并返回 0。`oval_session_evaluate` 走 `oval_agent_eval_system` 全量评估并通过回调报告进度，同样在全局错误存在时返回 1。两者最后都把代理会话的结果模型指针赋给 `session->res_model`，供导出函数使用。

## 三、OVAL 代理、探针查询与结果映射

### 17. OVAL 结果到 XCCDF 结果的映射表

**节选位置：`src/OVAL/oval_agent.c:82-90`**

```c
static const struct oval_result_to_xccdf_spec XCCDF_OVAL_RESULTS_MAP[] = {
	{OVAL_RESULT_TRUE, XCCDF_RESULT_PASS, XCCDF_RESULT_FAIL},
	{OVAL_RESULT_FALSE, XCCDF_RESULT_FAIL, XCCDF_RESULT_PASS},
	{OVAL_RESULT_UNKNOWN, XCCDF_RESULT_UNKNOWN, XCCDF_RESULT_UNKNOWN},
	{OVAL_RESULT_ERROR, XCCDF_RESULT_ERROR, XCCDF_RESULT_ERROR},
	{OVAL_RESULT_NOT_EVALUATED, XCCDF_RESULT_NOT_CHECKED, XCCDF_RESULT_NOT_CHECKED},
	{OVAL_RESULT_NOT_APPLICABLE, XCCDF_RESULT_NOT_APPLICABLE, XCCDF_RESULT_NOT_APPLICABLE},
	{0, 0, 0}
};
```

映射表为每个 OVAL 结果给出一对 XCCDF 结果：`TRUE` 正常映射为 `PASS`、取反时映射为 `FAIL`；`FALSE` 反之；`UNKNOWN`、`ERROR`、`NOT_EVALUATED`、`NOT_APPLICABLE` 分别映射为 `UNKNOWN`、`ERROR`、`NOT_CHECKED`、`NOT_APPLICABLE`，取反前后相同。数组以全零项结束。该表把 OVAL 的三值/错误语义扩展到 XCCDF 的结果枚举，也是检测观测中 OVAL 结果与最终规则结果对应关系的依据。

### 18. OVAL 代理会话初始化

**节选位置：`src/OVAL/oval_agent.c:92-120`**

```c
oval_agent_session_t * oval_agent_new_session(struct oval_definition_model *model, const char * name) {
	struct oval_sysinfo *sysinfo;
	struct oval_generator *generator;
	int ret;

	dI("Started new OVAL agent %s.", name);

	/* Optimalization */
	oval_definition_model_optimize_by_filter_propagation(model);

	oval_agent_session_t *ag_sess = malloc(sizeof(oval_agent_session_t));
	ag_sess->filename = oscap_strdup(name);
	ag_sess->def_model = model;
	ag_sess->cur_var_model = NULL;
	ag_sess->sys_model = oval_syschar_model_new(model);
#if defined(OVAL_PROBES_ENABLED)
	ag_sess->psess     = oval_probe_session_new(ag_sess->sys_model);
#endif

#if defined(OVAL_PROBES_ENABLED)
	/* probe sysinfo */
	ret = oval_probe_query_sysinfo(ag_sess->psess, &sysinfo);
	if (ret != 0) {
		free(ag_sess->filename);
		oval_probe_session_destroy(ag_sess->psess);
		oval_syschar_model_free(ag_sess->sys_model);
		free(ag_sess);
		return NULL;
	}
```

`oval_agent_new_session` 首先对定义模型执行 filter 传播优化，然后分配代理会话，复制文件名，保存定义模型，创建系统特征模型；在启用 OVAL 探针时创建探针会话并调用 `oval_probe_query_sysinfo` 获取系统信息，失败则释放文件名、探针会话、系统特征模型与会话本身并返回空。这里系统信息查询发生在任何对象收集之前，是探针子系统第一次被调用的位置。

### 19. 同变量多值冲突与 `variable_instance` 提示

**节选位置：`src/OVAL/oval_agent.c:435-490`**

```c
static void _oval_agent_resolve_variables_conflict(struct oval_agent_session *session, struct xccdf_value_binding_iterator *it)
{
	const char *var_name = NULL;
	struct oscap_stringlist *value_list = NULL;
	bool conflict = false;
	struct oscap_htable *dict = _binding_iterator_to_dict(it);
	struct oscap_htable_iterator *hit = oscap_htable_iterator_new(dict);
	struct oval_definition_model *def_model =
			oval_results_model_get_definition_model(oval_agent_get_results_model(session));
	while (!conflict && oscap_htable_iterator_has_more(hit)) {
		oscap_htable_iterator_next_kv(hit, &var_name, (void*) &value_list);
		struct oval_variable *variable = oval_definition_model_get_variable(def_model, var_name);
		if (variable != NULL) {
			struct oval_value_iterator *value_it = oval_variable_get_values(variable);
			if (_stringlist_conflicts_with_value_it(value_list, value_it)) {
				// You don't want to touch this code. There are also other means to waste your
				// life. Now please proceed by reading the previous line again.
				//
				// Now, we have found that the variable we are trying to bind into the session
				// is already there with different values. This is the rise of concept which
				// is often referred as variable_instance or simply multiset.
				//
				// As per OVAL 5.10.1, the Variable Schema does not allow multisets. Therefore,
				// we will later create new variable model and export multiple variables docs.
				conflict = true;
				// Next, in the results model, there might be already some definitions, tests
				// states, or objects. These might be dependent on the previous value of the
				// given variable.
				//
				// The 'latest' result-definition for each such definition (whose result depends
				// on the value) needs to be marked by 'variable_instance_hint'. The hint has
				// meaning that any possible future evaluation of the given definition needs
				// to create new result-definition and not re-use the old one.
				//
				// Both (or all) such result-definitions are then distinguished by different
				// @variable_instance attribute. And each result-definition refers to different
				// set of tests. These tests might have same @id but differ in @variable_instance
				// attribute. Further, some of these tests will differ in tested_variable element.
				struct oval_result_system *r_system = _oval_agent_get_first_result_system(session);
				if (r_system == NULL) {
					oval_value_iterator_free(value_it);
					continue;
				}

				struct oval_string_iterator *def_it =
					oval_definition_model_get_definitions_dependent_on_variable(def_model, variable);
				while (oval_string_iterator_has_more(def_it)) {
					char *definition_id = oval_string_iterator_next(def_it);

					struct oval_result_definition *r_definition = oval_result_system_get_definition(r_system, definition_id);
					if (r_definition != NULL) {
						// Here we simply increase the variable_instance_hint, however
						// in future we might want to do better and have a single session wide
						// counter and set the variable_instance_hints to this given counter.
						// That would allow the one-to-one mapping of variable_instance attributes
						// to the oval_variable files.
```

`_oval_agent_resolve_variables_conflict` 把一组变量绑定转成字典，逐个与定义模型中当前变量值比较；发现同名变量已有不同值时判定冲突，并在结果系统中找出依赖该变量的所有 definition，把已有结果定义的 `variable_instance_hint` 加一，同时调用 `oval_probe_hint_definition` 通知探针会话按新实例重新收集。源码注释解释这是为了处理 OVAL 5.10.1 变量文档不支持 multiset 的限制：后续通过不同 `variable_instance` 与多份变量/结果区分。遍历结束后继续检查下一个变量，直到冲突标记阻止循环。

### 20. 冲突后重置会话与新建变量模型

**节选位置：`src/OVAL/oval_agent.c:511-527`**

```c
    if (conflict) {
        /* We have a conflict, clear session and external variables */
        oval_agent_reset_session(session);
    }

    if (!session->cur_var_model) {
	    session->cur_var_model = oval_variable_model_new();
	    oval_definition_model_bind_variable_model(def_model, session->cur_var_model);
	    /* Apply generator template to new model */
	    if (session->product_name) {
			struct oval_generator *generator;

			generator = oval_variable_model_get_generator(session->cur_var_model);
			oval_generator_set_product_name(generator, session->product_name);
	    }
    }
}
```

出现冲突时先调用 `oval_agent_reset_session` 清空当前会话与外部变量，然后若 `cur_var_model` 为空则新建变量模型并绑定到定义模型，同时把代理会话的产品名写入变量模型生成器。这里的顺序意味着发生变量多值冲突后，旧的结果与系统特征会被重置，新的变量模型只承载后续这批绑定的值；若没有冲突且已有变量模型则继续复用。

### 21. `multi-check` 的 AND 真值表与单定义评估

**节选位置：`src/OVAL/oval_agent.c:573-643`**

```c
static int
oval_agent_eval_multi_check(oval_agent_session_t *sess)
{
	// This is special handling of evaluation when the process is driven by XCCDF
	// and xccdf:check/@multi-check=false. We need extra function for this to apply
	// the XCCDF Truth Table for AND.
	struct oval_definition *oval_def;
	struct oval_definition_iterator *oval_def_it;
	const char *id;
	oval_result_t oval_result;
	xccdf_test_result_type_t xccdf_result;
	xccdf_test_result_type_t final_result = 0;

	oval_def_it = oval_definition_model_get_definitions(sess->def_model);
	if (!oval_definition_iterator_has_more(oval_def_it)) {
		// We are evaluating oval, which has no definitions. We are in state
		// which is not explicitly covered in SCAP 1.2 Specification, we are
		// better to report error.
		final_result = XCCDF_RESULT_ERROR;
	}
	while (oval_definition_iterator_has_more(oval_def_it)) {
		oval_def = oval_definition_iterator_next(oval_def_it);
		id = oval_definition_get_id(oval_def);

		// Evaluate definition.
		if (oval_agent_eval_definition(sess, id) == -1) {
			return -1;
		}
		if (oval_agent_get_definition_result(sess, id, &oval_result) == -1) {
			return -1;
		}
		// Get XCCDF equivalent of the oval result.
		xccdf_result = xccdf_get_result_from_oval(oval_definition_get_class(oval_def), oval_result);
		// AND as described in (NISTIR-7275r4): Table 12: Truth Table for AND
		final_result = (final_result == 0) ? xccdf_result :
			xccdf_test_result_resolve_and_operation(final_result, xccdf_result);
	}
	oval_definition_iterator_free(oval_def_it);
	return final_result;
}

xccdf_test_result_type_t oval_agent_eval_rule(struct xccdf_policy *policy, const char *rule_id, const char *id,
			       const char * href, struct xccdf_value_binding_iterator *it,
			       struct xccdf_check_import_iterator * check_import_it,
			       void *usr)
{
        __attribute__nonnull__(usr);

        oval_result_t result;
        int retval = 0;
	struct oval_agent_session * sess = (struct oval_agent_session *) usr;
        if (strcmp(sess->filename, href))
            return XCCDF_RESULT_NOT_CHECKED;

        /* Resolve variables */
        retval = oval_agent_resolve_variables(sess, it);
        if (retval != 0) return XCCDF_RESULT_UNKNOWN;

        if (id != NULL) {
		struct oval_definition *definition = oval_definition_model_get_definition(oval_results_model_get_definition_model(oval_agent_get_results_model(sess)), id);
            /* If there is no such OVAL definition, return XCCDF_RESUL_NOT_CHECKED. XDCCDF should look for alternative definition in this case. */
            if (definition == NULL)
                    return XCCDF_RESULT_NOT_CHECKED;
            /* Evaluate OVAL definition */
	    oval_agent_eval_definition(sess, id);
	    oval_agent_get_definition_result(sess, id, &result);
		return xccdf_get_result_from_oval(oval_definition_get_class(definition), result);
        } else {
		return oval_agent_eval_multi_check(sess);
        }
}
```

`oval_agent_eval_multi_check` 遍历定义模型中的全部 definition：模型为空时直接把最终结果置为 `XCCDF_RESULT_ERROR`；每个定义先评估再取结果，经 `xccdf_get_result_from_oval` 映射为 XCCDF 结果，并按 `xccdf_test_result_resolve_and_operation` 做 AND 汇总（第一项直接采用）。`oval_agent_eval_rule` 先比较代理文件名与检查 href，不匹配返回 `NOT_CHECKED`；解析变量绑定失败返回 `UNKNOWN`；指定定义 ID 时，定义不存在返回 `NOT_CHECKED` 让调用方尝试替代项，否则评估并映射结果；ID 为空时进入 multi-check 汇总。

### 22. 对象查询、变量实例与不支持对象的处理

**节选位置：`src/OVAL/oval_probe.c:97-168`**

```c
int oval_probe_query_object(oval_probe_session_t *psess, struct oval_object *object, int flags, struct oval_syschar **out_syschar)
{
	char *oid;
	struct oval_syschar *sysc;
        oval_subtype_t type;
	const char *type_name;
        oval_ph_t *ph;
	struct oval_string_map *vm;
	struct oval_syschar_model *model;
	int ret;

	oid = oval_object_get_id(object);
	model = psess->sys_model;

	type = oval_object_get_subtype(object);
	type_name = oval_subtype_get_text(type);
	dI("Querying %s object '%s', flags: %u.", type_name, oid, flags);

	sysc = oval_syschar_model_get_syschar(model, oid);
	if (sysc != NULL) {
		int variable_instance_hint = oval_syschar_get_variable_instance_hint(sysc);
		if (oval_syschar_get_variable_instance_hint(sysc) != oval_syschar_get_variable_instance(sysc)) {
			dI("Creating another syschar for variable_instance=%d)", variable_instance_hint);
			sysc = oval_syschar_new(model, object);
			oval_syschar_set_variable_instance(sysc, variable_instance_hint);
			oval_syschar_set_variable_instance_hint(sysc, variable_instance_hint);
		}
		else {
			oval_syschar_collection_flag_t sc_flg = oval_syschar_get_flag(sysc);
			const char *flag_text = oval_syschar_collection_flag_get_text(sc_flg);
			dI("System characteristics for %s_object '%s' already exist, flag: %s.", type_name, oid, flag_text);

			if (sc_flg != SYSCHAR_FLAG_UNKNOWN || (flags & OVAL_PDFLAG_NOREPLY)) {
				if (out_syschar)
					*out_syschar = sysc;
				return 0;
			}
		}
	} else {
		dI("Creating new syschar for %s_object '%s'.", type_name, oid);
		sysc = oval_syschar_new(model, object);
	}

	if (out_syschar)
		*out_syschar = sysc;

	ph = oval_probe_handler_get(psess->ph, type);

	if (ph == NULL) {
		char *msg = oscap_sprintf("OVAL object '%s_object' is not supported.", type_name);

		dW("%s", msg);
		oval_syschar_add_new_message(sysc, msg, OVAL_MESSAGE_LEVEL_WARNING);
		free(msg);
		oval_syschar_set_flag(sysc, SYSCHAR_FLAG_NOT_COLLECTED);

		return 1;
	}

	if ((ret = oval_probe_ext_handler(type, ph->uptr, PROBE_HANDLER_ACT_EVAL, sysc, flags)) != 0) {
		return ret;
	}

	if (!(flags & OVAL_PDFLAG_NOREPLY)) {
		vm = oval_string_map_new();
		oval_obj_collect_var_refs(object, vm);
		_syschar_add_bindings(sysc, vm);
		oval_string_map_free(vm, NULL);
	}

	return 0;
}
```

`oval_probe_query_object` 按对象 ID 查找已有系统特征；若存在且 `variable_instance_hint` 与当前实例不同，则新建系统特征并写入新实例；否则若已有 flag 非 `UNKNOWN` 或调用方要求 noreply，直接返回缓存结果。否则新建系统特征并取得对应探针处理器：没有处理器时写入警告消息、把 flag 设为 `NOT_COLLECTED` 并返回 1；有处理器时通过 `oval_probe_ext_handler` 执行收集。非 noreply 请求还会收集对象引用的变量并写入系统特征的变量绑定。缓存复用与变量实例判断决定了同一对象是否重复探测。

## 四、OVAL 结果比较、存在性与条件树求值

### 23. `check_existence` 真值表

**节选位置：`src/OVAL/results/oval_resultTest.c:795-856`**

```c
static oval_result_t eval_check_existence(oval_existence_t check_existence, int exists_cnt, int error_cnt)
{
	oval_result_t result = OVAL_RESULT_ERROR;

	switch (check_existence) {
	case OVAL_ALL_EXIST:
		if (exists_cnt >= 1 && error_cnt == 0) {
			result = OVAL_RESULT_TRUE;
		} else if (exists_cnt == 0 && error_cnt == 0) {
			result = OVAL_RESULT_FALSE;
		} else if (exists_cnt >= 0 && error_cnt >= 1) {
			result = OVAL_RESULT_ERROR;
		}
		break;
	case OVAL_ANY_EXIST:
		if (exists_cnt >= 0 && error_cnt == 0) {
			result = OVAL_RESULT_TRUE;
		} else if (exists_cnt >= 1 && error_cnt >= 1) {
			result = OVAL_RESULT_TRUE;
		} else if (exists_cnt == 0 && error_cnt >= 1) {
			result = OVAL_RESULT_ERROR;
		}
		break;
	case OVAL_AT_LEAST_ONE_EXISTS:
		if (exists_cnt >= 1 && error_cnt >= 0) {
			result = OVAL_RESULT_TRUE;
		} else if (exists_cnt == 0 && error_cnt == 0) {
			result = OVAL_RESULT_FALSE;
		} else if (exists_cnt == 0 && error_cnt >= 1) {
			result = OVAL_RESULT_ERROR;
		}
		break;
	case OVAL_NONE_EXIST:
		if (exists_cnt == 0 && error_cnt == 0) {
			result = OVAL_RESULT_TRUE;
		} else if (exists_cnt >= 1 && error_cnt == 0) {
			result = OVAL_RESULT_FALSE;
		} else if (exists_cnt == 0 && error_cnt >= 1) {
			result = OVAL_RESULT_ERROR;
		}
		break;
	case OVAL_ONLY_ONE_EXISTS:
		if (exists_cnt == 1 && error_cnt == 0) {
			result = OVAL_RESULT_TRUE;
		} else if (exists_cnt >= 2 && error_cnt >= 0) {
			result = OVAL_RESULT_FALSE;
		} else if (exists_cnt == 0 && error_cnt == 0) {
			result = OVAL_RESULT_FALSE;
		} else if (exists_cnt == 0 && error_cnt >= 1) {
			result = OVAL_RESULT_ERROR;
		} else if (exists_cnt == 1 && error_cnt >= 1) {
			result = OVAL_RESULT_ERROR;
		}
		break;
	default:
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Invalid check_existence value: %d.", check_existence);
                result = OVAL_RESULT_ERROR;
		break;
	}

	return result;
}
```

`eval_check_existence` 根据存在对象计数与错误计数计算存在性结果：`ALL_EXIST` 要求至少存在 1 个且无错误，若一个都不存在且无错误为 `FALSE`，有错误为 `ERROR`；`ANY_EXIST` 在无错误时总为 `TRUE`（即使不存在），有错误且存在对象时也为 `TRUE`；`AT_LEAST_ONE_EXISTS` 有对象即 `TRUE`，无对象无错误为 `FALSE`，无对象有错误为 `ERROR`；`NONE_EXIST` 在零对象且无错误时为 `TRUE`；`ONLY_ONE_EXISTS` 恰有 1 个且无错误为 `TRUE`，超过 1 个为 `FALSE`。未知存在性值报错并返回 `ERROR`。注意 `ANY_EXIST` 对错误有容忍，是空对象集合与错误处理的关键差异。

### 24. 测试评估中对象收集 flag 的分支

**节选位置：`src/OVAL/results/oval_resultTest.c:933-1018`**

```c
	flag = oval_syschar_get_flag(syschar_object);
	flag_text = oval_syschar_collection_flag_get_text(flag);

	switch (flag) {
	case SYSCHAR_FLAG_ERROR:
		dI("An error occurred while collecting items matching object '%s'. (flag=%s)", object_id, flag_text);
		if (test_check_existence == OVAL_ANY_EXIST
		    && !hasstate) {
			result = OVAL_RESULT_TRUE;
		} else {
			result = OVAL_RESULT_ERROR;
		}
		break;
	case SYSCHAR_FLAG_NOT_COLLECTED:
		dI("No attempt was made to collect items matching object '%s'. (flag=%s)", object_id, flag_text);
		if (test_check_existence == OVAL_ANY_EXIST
		    && !hasstate) {
			result = OVAL_RESULT_TRUE;
		} else {
			result = OVAL_RESULT_UNKNOWN;
		}
		break;
	case SYSCHAR_FLAG_NOT_APPLICABLE:
		dI("Object '%s' is not applicable to the system. (flag=%s)", object_id, flag_text);
		if (test_check_existence == OVAL_ANY_EXIST
		    && !hasstate) {
			result = OVAL_RESULT_TRUE;
		} else {
			result = OVAL_RESULT_NOT_APPLICABLE;
		}
		break;
	case SYSCHAR_FLAG_DOES_NOT_EXIST:
		dI("No item matching object '%s' was found on the system. (flag=%s)", object_id, flag_text);
		if (test_check_existence == OVAL_NONE_EXIST
		    || test_check_existence == OVAL_ANY_EXIST) {
			result = OVAL_RESULT_TRUE;
		} else {
			result = OVAL_RESULT_FALSE;
		}
		break;
	case SYSCHAR_FLAG_COMPLETE:
		dI("All items matching object '%s' were collected. (flag=%s)", object_id, flag_text);
		result = eval_check_existence(test_check_existence, exists_cnt, error_cnt);
		if (result == OVAL_RESULT_TRUE
		    && hasstate) {
			result = eval_check_state(test, args);
		}
		break;
	case SYSCHAR_FLAG_INCOMPLETE:
		dI("Only some of items matching object '%s' have been collected from the system. It is unknown if other matching items also exist. (flag=%s)", object_id, flag_text);
		if (test_check_existence == OVAL_ANY_EXIST) {
			result = OVAL_RESULT_TRUE;
		} else if (test_check_existence == OVAL_AT_LEAST_ONE_EXISTS
			   && exists_cnt > 0) {
			result = OVAL_RESULT_TRUE;
		} else if (test_check_existence == OVAL_NONE_EXIST
			   && exists_cnt > 0) {
			result = OVAL_RESULT_FALSE;
		} else if (test_check_existence == OVAL_ONLY_ONE_EXISTS
			   && exists_cnt > 1) {
			result = OVAL_RESULT_FALSE;
		} else {
			result = OVAL_RESULT_UNKNOWN;
		}

		if (result == OVAL_RESULT_TRUE
		    && hasstate) {
			result = eval_check_state(test, args);
			if (result == OVAL_RESULT_TRUE) {
				if (test_check != OVAL_CHECK_AT_LEAST_ONE) {
					result = OVAL_RESULT_UNKNOWN;
				}
			} else if (result != OVAL_RESULT_FALSE) {
				result = OVAL_RESULT_UNKNOWN;
			}
		}
		break;
	default: {
		oscap_seterr(OSCAP_EFAMILY_OVAL, "Item corresponding to object '%s' from test '%s' has an unknown flag. This may indicate a bug in OpenSCAP.",
				object_id, test_id);
		return OVAL_RESULT_ERROR;
		}
	}

	return result;
}
```

`_oval_result_test_evaluate_items` 在统计完 exists/error 计数后读取系统特征的收集 flag：`ERROR` 与 `NOT_COLLECTED`、`NOT_APPLICABLE` 在 `ANY_EXIST` 且无 state 时直接为 `TRUE`，否则分别为 `ERROR`、`UNKNOWN`、`NOT_APPLICABLE`；`DOES_NOT_EXIST` 在 `NONE_EXIST` 或 `ANY_EXIST` 时为 `TRUE`，否则为 `FALSE`；`COMPLETE` 调用 `eval_check_existence`，结果为真且有 state 时再调用 `eval_check_state`；`INCOMPLETE` 先按存在性给出真/假/未知，若结果为真且有 state 再比较 state，比较为真但检查语义不是“至少一个”时降级为 `UNKNOWN`，比较非假也降级为 `UNKNOWN`。未知 flag 写错误并返回 `ERROR`。

### 25. 测试结果调度：缓存、探针与系统特征缺失

**节选位置：`src/OVAL/results/oval_resultTest.c:1021-1063`**

```c
static oval_result_t _oval_result_test_result(struct oval_result_test *rtest, void **args)
{
	__attribute__nonnull__(rtest);

	/* is the test already evaluated? */
	if (rtest->result != OVAL_RESULT_NOT_EVALUATED) {
		dI("Found result from previous evaluation: %d, returning without further processing.", rtest->result);
		return (rtest->result);
	}

#if defined(OVAL_PROBES_ENABLED)
	/* get syschar of rtest */
	struct oval_test *test = oval_result_test_get_test(rtest);
	struct oval_object * object = oval_test_get_object(test);
	char * object_id = oval_object_get_id(object);

	struct oval_result_system *sys = oval_result_test_get_system(rtest);
	struct oval_results_model *results_model = oval_result_system_get_results_model(sys);
	struct oval_probe_session *probe_session = oval_results_model_get_probe_session(results_model);
	if (probe_session != NULL) {
		/* probe test */
		int ret = oval_probe_query_test(probe_session, test);
		if (ret != 0) {
			return ret;
		}
	}

	struct oval_syschar_model *syschar_model = oval_result_system_get_syschar_model(sys);

	struct oval_syschar * syschar = oval_syschar_model_get_syschar(syschar_model, object_id);
	if (syschar == NULL) {
		dW("No syschar for object: %s", object_id);
		return OVAL_RESULT_UNKNOWN;
	}

	/* evaluate items */
	oval_result_t result = _oval_result_test_evaluate_items(test, syschar, args);

	return result;
#else
	return OVAL_RESULT_UNKNOWN;
#endif
}
```

`_oval_result_test_result` 若测试已有非 `NOT_EVALUATED` 的结果就直接返回缓存；启用探针时先调用 `oval_probe_query_test` 触发对象与 state 变量引用的收集，非零返回直接上抛；随后从系统特征模型取对象 ID 对应的系统特征，缺失时警告并返回 `UNKNOWN`，否则调用 `_oval_result_test_evaluate_items`。未编译探针支持时直接返回 `UNKNOWN`。测试结果缓存与探针调用都在这一层完成。

### 26. Definition 条件求值与结果缓存

**节选位置：`src/OVAL/results/oval_resultDefinition.c:154-172`**

```c
oval_result_t oval_result_definition_eval(struct oval_result_definition * definition)
{
	__attribute__nonnull__(definition);
	const char *id = oval_result_definition_get_id(definition);
	const char *title = oval_definition_get_title(oval_result_definition_get_definition(definition));
	dI("Evaluating definition '%s': %s.", id, title);

	if (definition->result == OVAL_RESULT_NOT_EVALUATED) {
		struct oval_result_criteria_node *criteria = oval_result_definition_get_criteria(definition);
		if (criteria != NULL) {
			dIndent(1);
			definition->result = oval_result_criteria_node_eval(criteria);
			dIndent(-1);
		}
	}

	dI("Definition '%s' evaluated as %s.", id, oval_result_get_text(definition->result));
	return definition->result;
}
```

`oval_result_definition_eval` 若定义结果仍为 `NOT_EVALUATED`，取结果条件树；条件树存在时调用 `oval_result_criteria_node_eval` 求值并写回定义结果；条件树为空时结果保持 `NOT_EVALUATED`。函数返回保存的结果并打印调试日志。由于条件节点与定义都带结果缓存，同一测试或子定义在一次评估中只会计算一次。

### 27. 结果条件树的 AND/OR、测试、扩展定义与取反

**节选位置：`src/OVAL/results/oval_resultCriteriaNode.c:336-393`**

```c
oval_result_t oval_result_criteria_node_negate(struct oval_result_criteria_node *node, oval_result_t result)
{
	bool negate = node->negate;
	return (negate && result == OVAL_RESULT_TRUE) ? OVAL_RESULT_FALSE :
	    (negate && result == OVAL_RESULT_FALSE) ? OVAL_RESULT_TRUE : result;
}


static oval_result_t _oval_result_criteria_node_result(struct oval_result_criteria_node *node) {
	__attribute__nonnull__(node);

	oval_result_t result;
	switch (node->type) {
	case OVAL_NODETYPE_CRITERIA:{
			struct oval_result_criteria_node_iterator *subnodes
			    = oval_result_criteria_node_get_subnodes(node);
			oval_operator_t operator = oval_result_criteria_node_get_operator(node);
			struct oresults node_res;
			ores_clear(&node_res);
			while (oval_result_criteria_node_iterator_has_more(subnodes)) {
				struct oval_result_criteria_node *subnode
				    = oval_result_criteria_node_iterator_next(subnodes);
				oval_result_t subres = oval_result_criteria_node_eval(subnode);
				ores_add_res(&node_res, subres);
			}
			oval_result_criteria_node_iterator_free(subnodes);
			result = ores_get_result_byopr(&node_res, operator);

		} break;
	case OVAL_NODETYPE_CRITERION:{
			struct oval_result_test *test = oval_result_criteria_node_get_test(node);
			result = oval_result_test_eval(test);
		} break;
	case OVAL_NODETYPE_EXTENDDEF:{
			struct oval_result_definition *extends = oval_result_criteria_node_get_extends(node);
			const char *def_id = oval_result_definition_get_id(extends);
			dI("Criteria are extended by definition '%s'.", def_id);
			result = oval_result_definition_eval(extends);
		} break;
	default:
		abort ();
		break;
	}

	result = oval_result_criteria_node_negate(node, result);

	return result;
}

oval_result_t oval_result_criteria_node_eval(struct oval_result_criteria_node * node)
{
	__attribute__nonnull__(node);

	if (node->result == OVAL_RESULT_NOT_EVALUATED) {
		node->result = _oval_result_criteria_node_result(node);
	}
	return node->result;
}
```

`oval_result_criteria_node_negate` 只对 `TRUE`/`FALSE` 取反，`UNKNOWN`、`ERROR` 等保持原值。条件求值按节点类型分派：`CRITERIA` 收集所有子节点结果到 `ores` 并调用 `ores_get_result_byopr` 按 operator 汇总；`CRITERION` 调用 `oval_result_test_eval`；`EXTENDDEF` 取扩展的结果定义并递归调用 `oval_result_definition_eval`；未知类型直接 `abort`。求值后统一应用本节点 `negate`，外层 `oval_result_criteria_node_eval` 用节点 `result` 缓存。注意 `abort` 在非法节点类型上会终止进程。

### 28. 状态值与系统数据的类型分派比较

**节选位置：`src/OVAL/results/oval_cmp.c:97-163`**

```c
oval_result_t oval_str_cmp_str(char *state_data, oval_datatype_t state_data_type, const char *sys_data, oval_operation_t operation)
{
	// finally, we have gotten to the point of comparing system data with a state

	if (state_data_type == OVAL_DATATYPE_STRING) {
		return oval_string_cmp(state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_INTEGER) {
		intmax_t state_val, syschar_val;

		if (!cstr_to_intmax(state_data, &state_val)) {
			dW(
				"Conversion of the string \"%s\" to an integer (%zu bits) failed: %s",
				state_data, sizeof(intmax_t)*8, strerror(errno));
			return OVAL_RESULT_ERROR;
		}

		if (!cstr_to_intmax(sys_data, &syschar_val)) {
			dW(
				"Conversion of the string \"%s\" to an integer (%zu bits) failed: %s",
				sys_data, sizeof(intmax_t)*8, strerror(errno));
			return OVAL_RESULT_ERROR;
		}
		return oval_int_cmp(state_val, syschar_val, operation);
	} else if (state_data_type == OVAL_DATATYPE_FLOAT) {
		double state_val, sys_val;

		if (!cstr_to_double(state_data, &state_val)) {
			dW(
				"Conversion of the string \"%s\" to a floating type (double) failed: %s",
				state_data, strerror(errno));
			return OVAL_RESULT_ERROR;
		}

		if (!cstr_to_double(sys_data, &sys_val)) {
			dW(
				"Conversion of the string \"%s\" to a floating type (double) failed: %s",
				sys_data, strerror(errno));
			return OVAL_RESULT_ERROR;
		}
		return oval_float_cmp(state_val, sys_val, operation);
	} else if (state_data_type == OVAL_DATATYPE_BOOLEAN) {
		int state_int;
		int sys_int;
		state_int = (((strcmp(state_data, "true")) == 0) || ((strcmp(state_data, "1")) == 0)) ? 1 : 0;
		sys_int = (((strcmp(sys_data, "true")) == 0) || ((strcmp(sys_data, "1")) == 0)) ? 1 : 0;
		return oval_boolean_cmp(state_int, sys_int, operation);
	} else if (state_data_type == OVAL_DATATYPE_BINARY) {
		return oval_binary_cmp(state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_EVR_STRING) {
		return oval_evr_string_cmp(state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_DEBIAN_EVR_STRING) {
		return oval_debian_evr_string_cmp(state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_VERSION) {
		return oval_versiontype_cmp(state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_IPV4ADDR) {
		return oval_ipaddr_cmp(AF_INET, state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_IPV6ADDR) {
		return oval_ipaddr_cmp(AF_INET6, state_data, sys_data, operation);
	} else if (state_data_type == OVAL_DATATYPE_FILESET_REVISION
			|| state_data_type == OVAL_DATATYPE_IOS_VERSION) {
		dW("Unsupported data type: %s.", oval_datatype_get_text(state_data_type));
		return OVAL_RESULT_NOT_EVALUATED;
	}

	oscap_seterr(OSCAP_EFAMILY_OVAL, "Invalid OVAL data type: %d.", state_data_type);
	return OVAL_RESULT_ERROR;
}
```

`oval_str_cmp_str` 按 state 值的 OVAL 数据类型分派比较：字符串调用 `oval_string_cmp`；整数与浮点先经 `cstr_to_intmax`/`cstr_to_double` 严格转换（溢出、无数字、存在尾随字符都返回失败），转换失败返回 `ERROR`；布尔把 `"true"` 或 `"1"` 视为真；二进制、EVR、Debian EVR、version、IPv4、IPv6 各有专用比较器；fileset_revision 与 iOS version 被标记为不支持并返回 `NOT_EVALUATED`；未知类型写错误并返回 `ERROR`。该分派决定类型转换失败、未支持类型和正常比较三种结果。

## 静态观察与未执行声明

- 本注释全部内容来自固定提交源码的静态阅读，没有运行 `oscap`、OVAL 解析、探针收集、结果求值或任何比较器。
- 静态可见边界：未知 test/object/state 子类型降级为 independent/unknown；没有 `id` 的 test 直接跳过；变量绑定失败标记为不存在；`multi-check` 空定义集返回错误；结果条件树未知节点类型会触发 `abort`；`ANY_EXIST` 对部分收集错误宽容；fileset_revision 与 iOS version 比较返回 `NOT_EVALUATED`；浮点相等使用相对误差 1e-9。以上均未在运行环境复现，未实测。
- 需要核对原文时，按每节题注的 `路径:起-止` 打开 [上游原文/README.md](../上游原文/README.md) 所列归档目录中的对应文件；完整性校验见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
