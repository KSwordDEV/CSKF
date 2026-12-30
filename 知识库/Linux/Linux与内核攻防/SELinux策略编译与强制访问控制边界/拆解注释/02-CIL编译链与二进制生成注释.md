# SELinux CIL 词法、AST 解析、后处理与二进制生成注释

本篇围绕 SELinux 标签 `v3.12.2` 固定提交中 libsepol 的 CIL 编译链：词法规则与扫描器缓冲区、文件加入与 `cil_compile` 阶段划分、数据库开关、AST 节点生成与遍历入口、`avrule` 名称解析、多轮 pass 解析与 AST 增长上限、`cil_post_process` 四阶段、名称与有序列表校验、`cil_build_policydb` 与 `cil_gen_policy`、`cil_binary_create` 及已分配策略库的填充，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 secilc、checkpolicy、libsepol 或任何构建工具，未编译任何 CIL 或策略文件；全部机制判断未执行、未实测。行号均相对 `上游原文/selinux-v3.12.2/`。本篇节选 16 处。

## 一、词法、文件输入与编译阶段

### 1. CIL 词法规则与记号集合

原文件 `libsepol/cil/src/cil_lexer.l` L46-66：
```lex
digit		[0-9]
alpha		[a-zA-Z]
spec_char	[\[\]\.\@\=\/\*\-\_\$\%\+\-\!\|\&\^\:\~\`\#\{\}\'\<\>\?\,]
symbol		({digit}|{alpha}|{spec_char})+
white		[ \t]
newline		[\n\r]
qstring		\"[^"\n\0]*\"
hll_lm          ^;;\*
comment		;

%%
{newline}	line++; return NEWLINE;
{hll_lm}	value=yytext; return HLL_LINEMARK;
{comment}	value=yytext; return COMMENT;
"("		value=yytext; return OPAREN;
")"		value=yytext; return CPAREN;
{symbol}	value=yytext; return SYMBOL;
{white}		;
{qstring}	value=yytext; return QSTRING;
<<EOF>>		return END_OF_FILE;
.		value=yytext; return UNKNOWN;
```

词法定义把符号拆为数字、字母与特殊字符集合，`symbol` 允许点号、斜杠、星号、百分号、冒号等字符；`qstring` 只接受同一行内的双引号字符串，`;;*` 行首标记返回 `HLL_LINEMARK`，分号起始为注释。规则区把换行、注释、左右括号、符号、字符串与文件结束分别映射为记号，遇到未匹配字符返回 `UNKNOWN`。该层只做切词，不判断语句是否合法。

### 2. 扫描器缓冲区与逐记号读取

原文件 `libsepol/cil/src/cil_lexer.l` L69-94：
```lex
int cil_lexer_setup(char *buffer, uint32_t size)
{
	size = (yy_size_t)size;
	if (yy_scan_buffer(buffer, size) == NULL) {
		cil_log(CIL_INFO, "Lexer failed to setup buffer\n");
		return SEPOL_ERR;
	}

	line = 1;

	return SEPOL_OK;
}

void cil_lexer_destroy(void)
{
	yylex_destroy();
}

int cil_lexer_next(struct token *tok)
{
	tok->type = yylex();
	tok->value = value;
	tok->line = line;

	return SEPOL_OK;
}
```

`cil_lexer_setup` 用 `yy_scan_buffer` 直接扫描调用方提供的缓冲区并把行号置 1；`cil_lexer_destroy` 调用 `yylex_destroy` 释放；`cil_lexer_next` 把 `yylex()` 的类型、`value` 与当前行号写入 `struct token`。扫描器要求缓冲区末尾预留两个零字节，因此输入文件字节会被复制并补零，行号用于后续语法错误定位。

### 3. cil_add_file 的文件边界与解析调用

原文件 `libsepol/cil/src/cil.c` L547-578：
```c
int cil_add_file(cil_db_t *db, const char *name, const char *data, size_t size)
{
	char *buffer = NULL;
	int rc;

	cil_log(CIL_INFO, "Parsing %s\n", name);

	if (size > UINT32_MAX - 2) {
		cil_log(CIL_ERR, "File size is too large\n");
		return SEPOL_ERR;
	}

	buffer = cil_malloc(size + 2);
	memcpy(buffer, data, size);
	memset(buffer + size, 0, 2);

	rc = cil_parser(name, buffer, size + 2, &db->parse);
	if (rc != SEPOL_OK) {
		cil_log(CIL_INFO, "Failed to parse %s\n", name);
		goto exit;
	}

	free(buffer);
	buffer = NULL;

	rc = SEPOL_OK;

exit:
	free(buffer);

	return rc;
}
```

`cil_add_file` 先拒绝超过 `UINT32_MAX - 2` 的输入，再分配 `size + 2` 字节、复制数据并在尾部补两个零字节，随后调用 `cil_parser` 追加解析结果到 `db->parse`。解析失败时记录日志并返回 `SEPOL_ERR`，成功则释放临时缓冲。该函数是 CIL 输入的唯一文件入口，大小上限与尾部补零共同约束扫描器边界。

### 4. cil_compile 的四阶段顺序

原文件 `libsepol/cil/src/cil.c` L580-622：
```c
int cil_compile(struct cil_db *db)
{
	int rc = SEPOL_ERR;

	if (db == NULL) {
		goto exit;
	}

	cil_log(CIL_INFO, "Building AST from Parse Tree\n");
	rc = cil_build_ast(db, db->parse->root, db->ast->root);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to build AST\n");
		goto exit;
	}

	cil_log(CIL_INFO, "Destroying Parse Tree\n");
	cil_tree_destroy(&db->parse);

	cil_log(CIL_INFO, "Resolving AST\n");
	rc = cil_resolve_ast(db, db->ast->root);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to resolve AST\n");
		goto exit;
	}

	cil_log(CIL_INFO, "Qualifying Names\n");
	rc = cil_fqn_qualify(db->ast->root);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to qualify names\n");
		goto exit;
	}

	cil_log(CIL_INFO, "Compile post process\n");
	rc = cil_post_process(db);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Post process failed\n");
		goto exit;
	}

exit:

	return rc;
}
```

`cil_compile` 按固定顺序执行：用 `cil_build_ast` 把解析树转换为 AST，销毁解析树，用 `cil_resolve_ast` 做多轮名称与语句解析，用 `cil_fqn_qualify` 把名称转换为全限定名，最后调用 `cil_post_process`。任一阶段失败会记录阶段名并返回错误，不会继续后续阶段。该函数不生成二进制策略，只完成从文本到已解析 CIL 数据库的转换。

### 5. 数据库编译开关与 handle-unknown 校验

原文件 `libsepol/cil/src/cil.c` L1971-2015：
```c
void cil_set_disable_dontaudit(struct cil_db *db, int disable_dontaudit)
{
	db->disable_dontaudit = disable_dontaudit;
}

void cil_set_disable_neverallow(struct cil_db *db, int disable_neverallow)
{
	db->disable_neverallow = disable_neverallow;
}

void cil_set_attrs_expand_generated(struct cil_db *db,
				    int attrs_expand_generated)
{
	db->attrs_expand_generated = attrs_expand_generated;
}

void cil_set_attrs_expand_size(struct cil_db *db, unsigned attrs_expand_size)
{
	db->attrs_expand_size = attrs_expand_size;
}

void cil_set_preserve_tunables(struct cil_db *db, int preserve_tunables)
{
	db->preserve_tunables = preserve_tunables;
}

int cil_set_handle_unknown(struct cil_db *db, int handle_unknown)
{
	int rc = 0;

	switch (handle_unknown) {
	case SEPOL_DENY_UNKNOWN:
	case SEPOL_REJECT_UNKNOWN:
	case SEPOL_ALLOW_UNKNOWN:
		db->handle_unknown = handle_unknown;
		break;
	default:
		cil_log(CIL_ERR, "Unknown value for handle-unknown: %i\n",
			handle_unknown);
		rc = -1;
	}

	return rc;
}

```

这组 setter 把 `disable_dontaudit`、`disable_neverallow`、属性展开开关与大小、`preserve_tunables` 等编译选项写入数据库；`cil_set_handle_unknown` 只接受 `SEPOL_DENY_UNKNOWN`、`SEPOL_REJECT_UNKNOWN`、`SEPOL_ALLOW_UNKNOWN` 三值，其余值记录错误并返回 -1。这些开关改变后续后处理与二进制生成分支，但函数本身不执行校验或编译。

## 二、AST 构建、解析、后处理与校验

### 6. cil_gen_node 的名称校验与符号表登记

原文件 `libsepol/cil/src/cil_build_ast.c` L229-284：
```c
int cil_gen_node(struct cil_db *db, struct cil_tree_node *ast_node,
		 struct cil_symtab_datum *datum, hashtab_key_t key,
		 enum cil_sym_index sflavor, enum cil_flavor nflavor)
{
	int rc = SEPOL_ERR;
	symtab_t *symtab = NULL;
	struct cil_tree_node *namespace = ast_node->parent;

	rc = cil_verify_name(db, (const char *)key, nflavor);
	if (rc != SEPOL_OK) {
		goto exit;
	}

	rc = cil_get_symtab(ast_node->parent, &symtab, sflavor);
	if (rc != SEPOL_OK) {
		goto exit;
	}

	ast_node->data = datum;
	ast_node->flavor = nflavor;

	rc = cil_add_decl_to_symtab(db, symtab, key, datum, ast_node);
	if (rc != SEPOL_OK) {
		goto exit;
	}

	/* An optional or a line mark has no symtab: the one above it is used */
	while (namespace->flavor == CIL_OPTIONAL ||
	       namespace->flavor == CIL_SRC_INFO) {
		namespace = namespace->parent;
	}

	if (namespace->flavor == CIL_MACRO) {
		rc = cil_verify_decl_does_not_shadow_macro_parameter(
			namespace->data, ast_node, key);
		if (rc != SEPOL_OK) {
			goto exit;
		}
	}

	return SEPOL_OK;

exit:
	return rc;
}

static void cil_clear_node(struct cil_tree_node *ast_node)
{
	if (ast_node == NULL) {
		return;
	}

	ast_node->data = NULL;
	ast_node->flavor = CIL_NONE;
}

```

`cil_gen_node` 先调用 `cil_verify_name` 检查名称，再按 flavor 取得所在命名空间的符号表，设置 AST 节点的数据与 flavor，并用 `cil_add_decl_to_symtab` 登记声明。若父节点是 optional 或 src_info 则向上寻找真正的命名空间；若位于 macro 内部，还要检查名称不遮蔽宏参数。失败即返回错误，不留下半登记的节点。

### 7. cil_build_ast 的树遍历入口

原文件 `libsepol/cil/src/cil_build_ast.c` L6838-6866：
```c
int cil_build_ast(struct cil_db *db, struct cil_tree_node *parse_tree,
		  struct cil_tree_node *ast)
{
	int rc = SEPOL_ERR;
	struct cil_args_build extra_args;

	if (db == NULL || parse_tree == NULL || ast == NULL) {
		goto exit;
	}

	extra_args.ast = ast;
	extra_args.db = db;
	extra_args.tunif = NULL;
	extra_args.in = NULL;
	extra_args.macro = NULL;
	extra_args.optional = NULL;
	extra_args.boolif = NULL;

	rc = cil_tree_walk(parse_tree, __cil_build_ast_node_helper,
			   __cil_build_ast_first_child_helper,
			   __cil_build_ast_last_child_helper, &extra_args);
	if (rc != SEPOL_OK) {
		goto exit;
	}

	return SEPOL_OK;

exit:
	return rc;
```

`cil_build_ast` 检查数据库、解析树与 AST 根均非空后，准备保存当前 tunif、in、macro、optional、boolif 上下文的参数结构，再用 `cil_tree_walk` 以构建前、首子、末子三个回调遍历解析树生成 AST。遍历失败直接返回错误。该入口只负责遍历与上下文传递，具体语句生成由各 flavor 的 `cil_gen_*` 回调完成。

### 8. cil_resolve_avrule 的目标与权限解析

原文件 `libsepol/cil/src/cil_resolve_ast.c` L301-367：
```c
int cil_resolve_avrule(struct cil_tree_node *current, struct cil_db *db)
{
	struct cil_avrule *rule = current->data;
	struct cil_symtab_datum *src_datum = NULL;
	struct cil_symtab_datum *tgt_datum = NULL;
	struct cil_symtab_datum *permx_datum = NULL;
	int used;
	int rc = SEPOL_ERR;

	rc = cil_resolve_name(current, rule->src_str, CIL_SYM_TYPES, db,
			      &src_datum);
	if (rc != SEPOL_OK) {
		goto exit;
	}
	rule->src = src_datum;

	if (rule->tgt_str == CIL_KEY_SELF) {
		rule->tgt = db->selftype;
	} else if (rule->tgt_str == CIL_KEY_NOTSELF) {
		rule->tgt = db->notselftype;
	} else if (rule->tgt_str == CIL_KEY_OTHER) {
		rule->tgt = db->othertype;
	} else {
		rc = cil_resolve_name(current, rule->tgt_str, CIL_SYM_TYPES, db,
				      &tgt_datum);
		if (rc != SEPOL_OK) {
			goto exit;
		}
		rule->tgt = tgt_datum;
		used = (rule->rule_kind == CIL_AVRULE_NEVERALLOW) ?
			       CIL_ATTR_NEVERALLOW :
			       CIL_ATTR_AVRULE;
		cil_type_used(src_datum,
			      used); /* src not used if tgt is self */
		cil_type_used(tgt_datum, used);
	}

	if (!rule->is_extended) {
		rc = cil_resolve_classperms_list(current,
						 rule->perms.classperms, db);
		if (rc != SEPOL_OK) {
			goto exit;
		}
	} else {
		if (rule->perms.x.permx_str != NULL) {
			rc = cil_resolve_name(current, rule->perms.x.permx_str,
					      CIL_SYM_PERMX, db, &permx_datum);
			if (rc != SEPOL_OK) {
				goto exit;
			}
			rule->perms.x.permx =
				(struct cil_permissionx *)permx_datum;
		} else {
			rc = cil_resolve_permissionx(current,
						     rule->perms.x.permx, db);
			if (rc != SEPOL_OK) {
				goto exit;
			}
		}
	}

	return SEPOL_OK;

exit:
	return rc;
}

```

`cil_resolve_avrule` 先在类型符号表解析源类型；目标为 `self`、`notself`、`other` 时直接绑定数据库内建类型，否则解析普通类型并调用 `cil_type_used` 标记源与目标被 avrule 或 neverallow 引用。非扩展规则调用 `cil_resolve_classperms_list` 解析类与权限，扩展规则则解析 `permx` 名称或内联权限x块。该函数只建立引用，不展开属性或写入访问向量表。

### 9. cil_resolve_ast 的多轮 pass 与 AST 增长上限

原文件 `libsepol/cil/src/cil_resolve_ast.c` L4607-4670：
```c
int cil_resolve_ast(struct cil_db *db, struct cil_tree_node *current)
{
	int rc = SEPOL_ERR;
	struct cil_args_resolve extra_args;
	enum cil_pass pass = CIL_PASS_TIF;
	uint32_t changed = 0;

	if (db == NULL || current == NULL) {
		return rc;
	}

	extra_args.db = db;
	extra_args.pass = pass;
	extra_args.changed = &changed;
	extra_args.block = NULL;
	extra_args.macro = NULL;
	extra_args.optional = NULL;
	extra_args.disabled_optional = NULL;
	extra_args.boolif = NULL;
	extra_args.sidorder_lists = NULL;
	extra_args.classorder_lists = NULL;
	extra_args.unordered_classorder_lists = NULL;
	extra_args.catorder_lists = NULL;
	extra_args.sensitivityorder_lists = NULL;
	extra_args.in_list_before = NULL;
	extra_args.in_list_after = NULL;
	extra_args.abstract_blocks = NULL;
	extra_args.template_copies = NULL;

	cil_list_init(&extra_args.to_destroy, CIL_NODE);
	cil_list_init(&extra_args.sidorder_lists, CIL_SIDORDER);
	cil_list_init(&extra_args.classorder_lists, CIL_CLASSORDER);
	cil_list_init(&extra_args.unordered_classorder_lists, CIL_CLASSORDER);
	cil_list_init(&extra_args.catorder_lists, CIL_CATORDER);
	cil_list_init(&extra_args.sensitivityorder_lists, CIL_SENSITIVITYORDER);
	cil_list_init(&extra_args.in_list_before, CIL_IN);
	cil_list_init(&extra_args.in_list_after, CIL_IN);
	cil_list_init(&extra_args.abstract_blocks, CIL_NODE);
	cil_list_init(&extra_args.template_copies, CIL_NODE);

	for (pass = CIL_PASS_TIF; pass < CIL_PASS_NUM; pass++) {
		extra_args.pass = pass;
		extra_args.num_nodes = 0;
		rc = cil_tree_walk(current, __cil_resolve_ast_node_helper,
				   __cil_resolve_ast_first_child_helper,
				   __cil_resolve_ast_last_child_helper,
				   &extra_args);
		if (rc != SEPOL_OK) {
			cil_log(CIL_INFO, "Pass %i of resolution failed\n",
				pass);
			goto exit;
		}

		if (pass == CIL_PASS_TIF) {
			/* No blockinherit, call or in has been expanded at
			 * this point, so the count reflects the source as
			 * written. Later growth is bounded relative to it.
			 */
			db->max_ast_nodes = extra_args.num_nodes *
					    CIL_DEGENERATE_AST_GROWTH;
			if (db->max_ast_nodes < CIL_DEGENERATE_AST_MINIMUM) {
				db->max_ast_nodes = CIL_DEGENERATE_AST_MINIMUM;
			}
		}
```

`cil_resolve_ast` 初始化保存 order 列表、in 列表、抽象块与模板副本的参数结构，然后从 `CIL_PASS_TIF` 循环到 `CIL_PASS_NUM`，每轮用 `cil_tree_walk` 遍历全部节点；首轮结束时记录 AST 节点数，并设置 `max_ast_nodes` 为节点数乘以退化增长倍数（不低于最小值），后续展开若超过上限即被拒绝。该处是宏、模板继承与 `in` 展开造成 AST 膨胀时的静态资源边界。

### 10. cil_post_process 的四段式顺序

原文件 `libsepol/cil/src/cil_post.c` L3116-3146：
```c
int cil_post_process(struct cil_db *db)
{
	int rc = SEPOL_ERR;

	rc = cil_pre_verify(db);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to verify cil database\n");
		goto exit;
	}

	rc = cil_post_db(db);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed post db handling\n");
		goto exit;
	}

	rc = cil_process_deny_rules_in_ast(db);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to process deny rules\n");
		goto exit;
	}

	rc = cil_post_verify(db);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to verify cil database\n");
		goto exit;
	}

exit:
	return rc;
}
```

`cil_post_process` 依次执行：`cil_pre_verify` 做解析后的前置校验，`cil_post_db` 整理数据库与排序，`cil_process_deny_rules_in_ast` 处理 deny 规则，`cil_post_verify` 做后置校验；任一步失败都记录相应错误并退出。四个阶段顺序固定，说明 deny 规则处理位于前后两次校验之间，不是与校验并行。

### 11. cil_verify_name 的名称长度、字符与保留字检查

原文件 `libsepol/cil/src/cil_verify.c` L97-158：
```c
int cil_verify_name(const struct cil_db *db, const char *name,
		    enum cil_flavor flavor)
{
	int rc = SEPOL_ERR;
	int len;
	int i = 0;

	if (name == NULL) {
		cil_log(CIL_ERR, "Name is NULL\n");
		goto exit;
	}

	len = strlen(name);
	if (len >= CIL_MAX_NAME_LENGTH) {
		cil_log(CIL_ERR,
			"Name length greater than max name length of %d",
			CIL_MAX_NAME_LENGTH);
		rc = SEPOL_ERR;
		goto exit;
	}

	if (!isalpha((unsigned char)name[0])) {
		cil_log(CIL_ERR, "First character in %s is not a letter\n",
			name);
		goto exit;
	}

	if (db->qualified_names == CIL_FALSE) {
		for (i = 1; i < len; i++) {
			if (!isalnum((unsigned char)name[i]) &&
			    name[i] != '_' && name[i] != '-') {
				cil_log(CIL_ERR,
					"Invalid character \"%c\" in %s\n",
					name[i], name);
				goto exit;
			}
		}
	} else {
		for (i = 1; i < len; i++) {
			if (!isalnum((unsigned char)name[i]) &&
			    name[i] != '_' && name[i] != '-' &&
			    name[i] != '.') {
				cil_log(CIL_ERR,
					"Invalid character \"%c\" in %s\n",
					name[i], name);
				goto exit;
			}
		}
	}

	if (__cil_is_reserved_name(name, flavor)) {
		cil_log(CIL_ERR, "Name %s is a reserved word\n", name);
		goto exit;
	}

	return SEPOL_OK;

exit:
	cil_log(CIL_ERR, "Invalid name\n");
	return rc;
}

```

`cil_verify_name` 拒绝空名与长度不小于 `CIL_MAX_NAME_LENGTH` 的名称，要求首字符为字母；未启用全限定名时后续字符只允许字母数字、下划线与连字符，启用后额外允许点号。最后调用 `__cil_is_reserved_name` 按 flavor 判断是否使用保留字。失败会记录具体原因，是符号表登记前的统一入口检查。

### 12. 有序列表校验与至少一个初始 SID

原文件 `libsepol/cil/src/cil_verify.c` L744-782：
```c
int __cil_verify_ordered(struct cil_tree_node *current, enum cil_flavor flavor)
{
	struct cil_args_verify_order extra_args;
	int rc = SEPOL_ERR;

	extra_args.flavor = &flavor;

	rc = cil_tree_walk(current, __cil_verify_ordered_node_helper, NULL,
			   NULL, &extra_args);

	return rc;
}

int __cil_verify_initsids(struct cil_list *sids)
{
	int rc = SEPOL_OK;
	struct cil_list_item *i;

	if (sids->head == NULL) {
		cil_log(CIL_ERR,
			"At least one initial sid must be defined in the policy\n");
		return SEPOL_ERR;
	}

	cil_list_for_each(i, sids) {
		struct cil_sid *sid = i->data;
		if (sid->context == NULL) {
			struct cil_tree_node *node =
				sid->datum.nodes->head->data;
			cil_tree_log(
				node, CIL_INFO,
				"No context assigned to SID %s, omitting from policy",
				sid->datum.name);
		}
	}

	return rc;
}

```

`__cil_verify_ordered` 以 `__cil_verify_ordered_node_helper` 遍历树，检查 classorder、sidorder、catorder 等有序列表是否完整覆盖且顺序一致；`__cil_verify_initsids` 要求至少定义一个初始 SID，对没有上下文的 SID 只记录“从策略中省略”的提示而不报错。两处分别体现硬失败与仅提示的边界差异。

## 三、二进制策略生成与文本策略输出

### 13. cil_build_policydb 与 cil_write_policy_conf 的入口分工

原文件 `libsepol/cil/src/cil.c` L765-790：
```c
int cil_build_policydb(cil_db_t *db, sepol_policydb_t **sepol_db)
{
	int rc;

	cil_log(CIL_INFO, "Building policy binary\n");
	rc = cil_binary_create(db, sepol_db);
	if (rc != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to generate binary\n");
		goto exit;
	}

exit:
	return rc;
}

/*
 * This function returns nothing, and a program that was built with it has to
 * keep working, so a failure is logged and nothing at all is written.
 */
void cil_write_policy_conf(FILE *out, struct cil_db *db)
{
	cil_log(CIL_INFO, "Writing policy.conf file\n");
	if (cil_gen_policy(out, db) != SEPOL_OK) {
		cil_log(CIL_ERR, "Failed to write policy.conf file\n");
	}
}
```

`cil_build_policydb` 调用 `cil_binary_create` 生成 `sepol_policydb_t`，失败时记录“生成二进制失败”；`cil_write_policy_conf` 返回 void，调用 `cil_gen_policy` 把数据库写成 policy.conf 文本，失败只记录日志且不写出任何内容（注释说明该接口须保持可链接、无法向调用方返回错误）。两者分别是二进制与文本输出的公开入口。

### 14. cil_gen_policy 的 neverallow 检查与语句分发

原文件 `libsepol/cil/src/cil_policy.c` L2401-2445：
```c
int cil_gen_policy(FILE *out, struct cil_db *db)
{
	unsigned i;
	struct cil_tree_node *head = db->ast->root;
	struct cil_list *lists[CIL_LIST_NUM_LISTS];
	int rc_role, rc_user;
	int rc = SEPOL_ERR;

	if (db->disable_neverallow != CIL_TRUE) {
		rc_role = cil_check_role_bounds(db);
		rc_user = cil_check_user_bounds(db);
		if (rc_role != SEPOL_OK || rc_user != SEPOL_OK) {
			return SEPOL_ERR;
		}
	}

	for (i = 0; i < CIL_LIST_NUM_LISTS; i++) {
		cil_list_init(&lists[i], CIL_LIST);
	}

	cil_gather_statements(head, lists);

	if (cil_warn_dotted_names(lists[CIL_LIST_TYPE],
				  lists[CIL_LIST_TYPEALIAS],
				  CIL_TYPE) != SEPOL_OK ||
	    cil_warn_dotted_names(lists[CIL_LIST_ROLE], NULL, CIL_ROLE) !=
		    SEPOL_OK ||
	    cil_warn_dotted_names(lists[CIL_LIST_USER], NULL, CIL_USER) !=
		    SEPOL_OK) {
		goto exit;
	}

	cil_class_decls_to_policy(out, db->classorder);

	cil_sid_decls_to_policy(out, db->sidorder);

	cil_commons_to_policy(out, lists[CIL_LIST_COMMON]);
	cil_classes_to_policy(out, db->classorder);

	cil_defaults_to_policy(out, lists[CIL_LIST_DEFAULT_USER],
			       "default_user");
	cil_defaults_to_policy(out, lists[CIL_LIST_DEFAULT_ROLE],
			       "default_role");
	cil_defaults_to_policy(out, lists[CIL_LIST_DEFAULT_TYPE],
			       "default_type");
```

`cil_gen_policy` 在未禁用 neverallow 时先检查角色边界与用户边界，任一失败即返回错误；随后初始化各类语句列表，调用 `cil_gather_statements` 收集节点，对类型、角色、用户的点号名称发出警告，再按 classorder、sidorder 写出类与 SID 声明、common、class 与 default 语句。顺序与前面的有序列表校验相呼应。

### 15. cil_binary_create 的策略库分配与失败回收

原文件 `libsepol/cil/src/cil_binary.c` L5337-5360：
```c
int cil_binary_create(const struct cil_db *db, sepol_policydb_t **policydb)
{
	int rc = SEPOL_ERR;
	struct sepol_policydb *pdb = NULL;

	rc = __cil_policydb_create(db, &pdb);
	if (rc != SEPOL_OK) {
		goto exit;
	}

	rc = cil_binary_create_allocated_pdb(db, pdb);
	if (rc != SEPOL_OK) {
		goto exit;
	}

	*policydb = pdb;

	return SEPOL_OK;

exit:
	sepol_policydb_free(pdb);

	return rc;
}
```

`cil_binary_create` 先调用 `__cil_policydb_create` 创建空的 `sepol_policydb_t`，再调用 `cil_binary_create_allocated_pdb` 填充结果；失败时在出口处释放策略库并返回错误，成功时把指针交给调用方。该包装把“分配”与“填充”分开，使后续函数可直接接收已分配对象。

### 16. cil_binary_create_allocated_pdb 的值映射表准备

原文件 `libsepol/cil/src/cil_binary.c` L6111-6160：
```c
int cil_binary_create_allocated_pdb(const struct cil_db *db,
				    sepol_policydb_t *policydb)
{
	int rc = SEPOL_ERR;
	int i;
	struct cil_args_binary extra_args;
	struct cil_args_booleanif booleanif_args;
	policydb_t *pdb = &policydb->p;
	struct cil_list *neverallows = NULL;
	hashtab_t role_trans_table = NULL;
	hashtab_t avrulex_ioctl_table = NULL;
	hashtab_t avrulex_nlmsg_table = NULL;
	void **type_value_to_cil = NULL;
	struct cil_class **class_value_to_cil = NULL;
	struct cil_perm ***perm_value_to_cil = NULL;

	if (db == NULL || policydb == NULL) {
		if (db == NULL) {
			cil_log(CIL_ERR, "db == NULL\n");
		} else if (policydb == NULL) {
			cil_log(CIL_ERR, "policydb == NULL\n");
		}
		return SEPOL_ERR;
	}

	/* libsepol values start at 1. Just allocate extra memory rather than
	 * subtract 1 from the sepol value.
	 */
	type_value_to_cil =
		calloc(db->num_types_and_attrs + 1, sizeof(*type_value_to_cil));
	if (!type_value_to_cil)
		goto exit;

	class_value_to_cil =
		calloc(db->num_classes + 1, sizeof(*class_value_to_cil));
	if (!class_value_to_cil)
		goto exit;

	perm_value_to_cil =
		calloc(db->num_classes + 1, sizeof(*perm_value_to_cil));
	if (!perm_value_to_cil)
		goto exit;
	for (i = 1; i < db->num_classes + 1; i++) {
		perm_value_to_cil[i] = calloc(PERMS_PER_CLASS + 1,
					      sizeof(*perm_value_to_cil[i]));
		if (!perm_value_to_cil[i])
			goto exit;
	}

	rc = __cil_policydb_init(pdb, db, class_value_to_cil,
```

`cil_binary_create_allocated_pdb` 接收数据库与已分配策略库后，为类型与属性、类、每类权限分别分配“libsepol 值到 CIL 节点”的反查数组，因为 libsepol 值从 1 开始而数组多分配一项；若任一分配失败即跳转清理。随后才初始化策略库并遍历 AST 填充规则，这些反查表用于把生成结果回指到源节点。
