# SELinux 传统策略语言前端、模块链接展开与 neverallow 断言注释

本篇围绕 SELinux 标签 `v3.12.2` 固定提交中 checkpolicy 与 checkmodule 的命令行选项、策略扫描关键字、base_policy 与 avrule 语法规则、`define_neveraudit`、optional 块状态栈，以及 libsepol 的模块包写出、`link_modules`、`expand_module`、`policydb_optimize` 与 neverallow 断言报告，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 checkpolicy、checkmodule、libsepol 或任何策略编译器，未编译或链接任何策略模块；全部机制判断未执行、未实测。行号均相对 `上游原文/selinux-v3.12.2/`。本篇节选 15 处。

## 一、命令行前端、词法与语法规则

### 1. checkpolicy 手册页的选项与用途

原文件 `checkpolicy/checkpolicy.8` L1-60：
```troff
.TH CHECKPOLICY 8
.SH NAME
checkpolicy \- SELinux policy compiler
.SH SYNOPSIS
.B checkpolicy
.I "[\-b[F]] [\-C] [\-d] [\-U handle_unknown (allow,deny,reject)] [\-M] [\-N] [\-L] [\-c policyvers] [\-o output_file|\-] [\-S] [\-t target_platform (selinux,xen)] [\-O] [\-E] [\-V] [input_file]"
.br
.SH "DESCRIPTION"
This manual page describes the
.BR checkpolicy
command.
.PP
.B checkpolicy
is a program that checks and compiles a SELinux security policy configuration
into a binary representation that can be loaded into the kernel.
If no input file name is specified,
.B checkpolicy
will attempt to read from policy.conf or policy, depending on whether the \-b
flag is specified.

.SH OPTIONS
.TP
.B \-b,\-\-binary
Read an existing binary policy file rather than a source policy.conf file.
.TP
.B \-F,\-\-conf
Write policy.conf file rather than binary policy file. Can only be used with binary policy file.
.TP
.B \-C,\-\-cil
Write CIL policy file rather than binary policy file.
.TP
.B \-d,\-\-debug
Enter debug mode after loading the policy.
.TP
.B \-U,\-\-handle-unknown <action>
Specify how the kernel should handle unknown classes or permissions (deny, allow or reject).
.TP
.B \-M,\-\-mls
Enable the MLS policy when checking and compiling the policy.
.TP
.B \-N,\-\-disable-neverallow
Do not check neverallow rules.
.TP
.B \-L,\-\-line-marker-for-allow
Output line markers for allow rules, in addition to neverallow rules. This option increases the size
of the output CIL policy file, but the additional line markers helps debugging, especially
neverallow failure reports. Can only be used when writing a CIL policy file.
.TP
.B \-m,\-\-multiple\-decls
Allow types and attributes to be re-declared.
.TP
.B \-c policyvers
Specify the policy version, defaults to the latest.
.TP
.B \-o,\-\-output filename
Write a policy file (binary, policy.conf, or CIL policy)
to the specified filename. If - is given as filename,
write it to standard output.
.TP
.B \-S,\-\-sort
```

手册页把 checkpolicy 定义为检查并把 SELinux 策略配置编译为二进制表示的程序，未给输入文件时按 `-b` 是否出现读取 policy.conf 或 policy。选项表列出二进制模式、写出 policy.conf、写出 CIL、调试、`-U` 处理未知类与权限、`-M` 启用 MLS、`-N` 跳过 neverallow 检查、`-L` 额外输出行标记、`-m` 允许重复声明与 `-c` 指定策略版本等，并说明部分选项只能与二进制或 CIL 输出组合。

### 2. checkpolicy 的长选项表与版本默认值

原文件 `checkpolicy/checkpolicy.c` L394-436：
```c
		     optimize = 0, disable_neverallow = 0;
	unsigned int line_marker_for_allow = 0;
	unsigned int multiple_decls = 0;
	unsigned int handle_unknown_set = 0;
	struct val_to_name v;
	int ret, ch, fd, target = SEPOL_TARGET_SELINUX;
	unsigned int policyvers = 0;
	unsigned int policyvers_min = POLICYDB_VERSION_MIN;
	unsigned int policyvers_max = POLICYDB_VERSION_MAX;
	unsigned int nel, uret;
	struct stat sb;
	void *map;
	FILE *outfp = NULL;
	char *name;
	int state;
	int show_version = 0;
	char *reason_buf = NULL;
	unsigned int reason;
	int flags;
	struct policy_file pf;
	const struct option long_options[] = {
		{ "output", required_argument, NULL, 'o' },
		{ "target", required_argument, NULL, 't' },
		{ "binary", no_argument, NULL, 'b' },
		{ "debug", no_argument, NULL, 'd' },
		{ "version", no_argument, NULL, 'V' },
		{ "handle-unknown", required_argument, NULL, 'U' },
		{ "mls", no_argument, NULL, 'M' },
		{ "disable-neverallow", no_argument, NULL, 'N' },
		{ "cil", no_argument, NULL, 'C' },
		{ "conf", no_argument, NULL, 'F' },
		{ "sort", no_argument, NULL, 'S' },
		{ "optimize", no_argument, NULL, 'O' },
		{ "werror", no_argument, NULL, 'E' },
		{ "line-marker-for-allow", no_argument, NULL, 'L' },
		{ "multiple-decls", no_argument, NULL, 'm' },
		{ "help", no_argument, NULL, 'h' },
		{ NULL, 0, NULL, 0 }
	};

	while ((ch = getopt_long(argc, argv, "o:t:dbU:MNCFSVc:OELmh",
				 long_options, NULL)) != -1) {
		switch (ch) {
```

`checkpolicy.c` 在 `main` 内定义 `long_options`，包含输出、目标平台、二进制、调试、版本、`handle-unknown`、MLS、禁用 neverallow、CIL、conf、sort、optimize、werror、行标记与 multiple-decls 等；`policyvers` 默认 0 表示取最新，允许区间由 `POLICYDB_VERSION_MIN` 与 `POLICYDB_VERSION_MAX` 限定。`handle_unknown` 默认 `SEPOL_DENY_UNKNOWN`，目标平台默认 SELinux。

### 3. checkmodule 的输入类型与选项

原文件 `checkpolicy/checkmodule.c` L151-215：
```c
int main(int argc, char **argv)
{
	const char *file = txtfile, *outfile = NULL;
	unsigned int binary = 0, cil = 0, disable_neverallow = 0;
	unsigned int line_marker_for_allow = 0;
	unsigned int policy_type = POLICY_BASE;
	unsigned int policyvers = MOD_POLICYDB_VERSION_MAX;
	unsigned int handle_unknown_set = 0;
	int ch;
	int show_version = 0;
	policydb_t modpolicydb;
	const struct option long_options[] = {
		{ "help", no_argument, NULL, 'h' },
		{ "output", required_argument, NULL, 'o' },
		{ "binary", no_argument, NULL, 'b' },
		{ "version", no_argument, NULL, 'V' },
		{ "handle-unknown", required_argument, NULL, 'U' },
		{ "mls", no_argument, NULL, 'M' },
		{ "disable-neverallow", no_argument, NULL, 'N' },
		{ "line-marker-for-allow", no_argument, NULL, 'L' },
		{ "cil", no_argument, NULL, 'C' },
		{ "werror", no_argument, NULL, 'E' },
		{ NULL, 0, NULL, 0 }
	};

	while ((ch = getopt_long(argc, argv, "ho:bVEU:mMNCc:L", long_options,
				 NULL)) != -1) {
		switch (ch) {
		case 'h':
			usage(argv[0]);
			break;
		case 'o':
			outfile = optarg;
			break;
		case 'b':
			binary = 1;
			file = binfile;
			break;
		case 'V':
			show_version = 1;
			break;
		case 'E':
			werror = 1;
			break;
		case 'U':
			handle_unknown_set = 1;
			if (!strcasecmp(optarg, "deny")) {
				handle_unknown = DENY_UNKNOWN;
				break;
			}
			if (!strcasecmp(optarg, "reject")) {
				handle_unknown = REJECT_UNKNOWN;
				break;
			}
			if (!strcasecmp(optarg, "allow")) {
				handle_unknown = ALLOW_UNKNOWN;
				break;
			}
			usage(argv[0]);
		case 'm':
			policy_type = POLICY_MOD;
			break;
		case 'M':
			mlspol = 1;
			break;
```

`checkmodule` 默认从文本文件读入、输出类型为 `POLICY_BASE`、模块策略版本取 `MOD_POLICYDB_VERSION_MAX`；长选项支持 `-o` 输出、`-b` 读二进制、`-U` 三值、`-m` 生成模块、`-M` 启用 MLS、`-N` 禁用 neverallow、`-C` 输出 CIL 与 `-E` 把警告当错误。`-U` 只接受 deny、reject、allow，其他参数直接调用 usage 退出。

### 4. 策略扫描器的关键字识别

原文件 `checkpolicy/policy_scan.l` L97-150：
```lex
COMMON |
common				{ return(COMMON); }
CLASS |
class				{ return(CLASS); }
CONSTRAIN |
constrain			{ return(CONSTRAIN); }
VALIDATETRANS |
validatetrans			{ return(VALIDATETRANS); }
INHERITS |
inherits			{ return(INHERITS); }
SID |
sid				{ return(SID); }
ROLE |
role				{ return(ROLE); }
ROLES |
roles				{ return(ROLES); }
ROLEATTRIBUTE |
roleattribute			{ return(ROLEATTRIBUTE);}
ATTRIBUTE_ROLE |
attribute_role			{ return(ATTRIBUTE_ROLE);}
TYPES |
types				{ return(TYPES); }
TYPEALIAS |
typealias			{ return(TYPEALIAS); }
TYPEATTRIBUTE |
typeattribute			{ return(TYPEATTRIBUTE); }
TYPEBOUNDS |
typebounds			{ return(TYPEBOUNDS); }
TYPE |
type				{ return(TYPE); }
BOOL |
bool                            { return(BOOL); }
TUNABLE |
tunable				{ return(TUNABLE); }
IF |
if				{ return(IF); }
ELSE |
else				{ return(ELSE); }
ALIAS |
alias				{ return(ALIAS); }
ATTRIBUTE |
attribute			{ return(ATTRIBUTE); }
EXPANDATTRIBUTE |
expandattribute                 { return(EXPANDATTRIBUTE); }
TYPE_TRANSITION |
type_transition			{ return(TYPE_TRANSITION); }
TYPE_MEMBER |
type_member			{ return(TYPE_MEMBER); }
TYPE_CHANGE |
type_change			{ return(TYPE_CHANGE); }
ROLE_TRANSITION |
role_transition			{ return(ROLE_TRANSITION); }
RANGE_TRANSITION |
range_transition		{ return(RANGE_TRANSITION); }
```

扫描器把 `common`、`class`、`constrain`、`validatetrans`、`sid`、`role`、`type`、`bool`、`tunable`、`if`、`else`、`attribute`、`type_transition`、`type_member`、`type_change`、`role_transition`、`range_transition` 等词分别返回对应记号，并维护 `source_file`、`source_lineno` 与 `policydb_lineno`。换行规则把上一行存入环形缓冲区 `linebuf` 并递增行号，用于后续错误定位。

### 5. base_policy 的顶层语句顺序

原文件 `checkpolicy/policy_parse.y` L168-213：
```yacc
policy			: base_policy
                        | module_policy
                        ;
base_policy             : { if (define_policy(pass, 0) == -1) YYABORT; }
                          classes initial_sids access_vectors
                          { if (pass == 1) { if (policydb_index_classes(policydbp)) YYABORT; }
                            else if (pass == 2) { if (policydb_index_others(NULL, policydbp, 0)) YYABORT; }}
			  opt_default_rules opt_mls te_rbac users opt_constraints 
                         { if (pass == 1) { if (policydb_index_bools(policydbp)) YYABORT; }
			   else if (pass == 2) { if (policydb_index_others(NULL, policydbp, 0)) YYABORT; }}
			  initial_sid_contexts opt_fs_uses opt_genfs_contexts net_contexts opt_dev_contexts opt_ibpkey_contexts opt_ibendport_contexts
			  { if (check_type_bounds()) YYABORT; }
			;
classes			: class_def 
			| classes class_def
			;
class_def		: CLASS identifier
			{if (define_class()) YYABORT;}
			;
initial_sids 		: initial_sid_def 
			| initial_sids initial_sid_def
			;
initial_sid_def		: SID identifier
                        {if (define_initial_sid()) YYABORT;}
			;
access_vectors		: opt_common_perms av_perms
			;
opt_common_perms        : common_perms
                        |
                        ;
common_perms		: common_perms_def
			| common_perms common_perms_def
			;
common_perms_def	: COMMON identifier '{' identifier_list '}'
			{if (define_common_perms()) YYABORT;}
			;
av_perms		: av_perms_def
			| av_perms av_perms_def
			;
av_perms_def		: CLASS identifier '{' identifier_list '}'
			{if (define_av_perms(FALSE)) YYABORT;}
                        | CLASS identifier INHERITS identifier 
			{if (define_av_perms(TRUE)) YYABORT;}
                        | CLASS identifier INHERITS identifier '{' identifier_list '}'
			{if (define_av_perms(TRUE)) YYABORT;}
			;
```

顶层 `policy` 可选 base 或 module；`base_policy` 按顺序解析类、初始 SID、访问向量、默认规则、MLS、te_rbac、用户、约束与各上下文，并在 pass 1 调用 `policydb_index_classes`、pass 2 调用 `policydb_index_others`，末尾执行 `check_type_bounds`。`class_def`、`common_perms_def`、`av_perms_def` 分别调用 `define_class`、`define_common_perms`、`define_av_perms`，后者带 `inherits` 分支。

### 6. te_avtab 规则的语法分支

原文件 `checkpolicy/policy_parse.y` L489-523：
```yacc
te_avtab_def		: allow_def
			| auditallow_def
			| auditdeny_def
			| dontaudit_def
			| neverallow_def
			| xperm_allow_def
			| xperm_auditallow_def
			| xperm_dontaudit_def
			| xperm_neverallow_def
			;
allow_def		: ALLOW names names ':' names names  ';'
			{if (define_te_avtab(AVRULE_ALLOWED)) YYABORT; }
		        ;
auditallow_def		: AUDITALLOW names names ':' names names ';'
			{if (define_te_avtab(AVRULE_AUDITALLOW)) YYABORT; }
		        ;
auditdeny_def		: AUDITDENY names names ':' names names ';'
			{if (define_te_avtab(AVRULE_AUDITDENY)) YYABORT; }
		        ;
dontaudit_def		: DONTAUDIT names names ':' names names ';'
			{if (define_te_avtab(AVRULE_DONTAUDIT)) YYABORT; }
		        ;
neverallow_def		: NEVERALLOW names names ':' names names  ';'
			{if (define_te_avtab(AVRULE_NEVERALLOW)) YYABORT; }
		        ;
xperm_allow_def		: ALLOWXPERM names names ':' names identifier xperms ';'
			{if (define_te_avtab_extended_perms(AVRULE_XPERMS_ALLOWED)) YYABORT; }
		        ;
xperm_auditallow_def	: AUDITALLOWXPERM names names ':' names identifier xperms ';'
			{if (define_te_avtab_extended_perms(AVRULE_XPERMS_AUDITALLOW)) YYABORT; }
		        ;
xperm_dontaudit_def	: DONTAUDITXPERM names names ':' names identifier xperms ';'
			{if (define_te_avtab_extended_perms(AVRULE_XPERMS_DONTAUDIT)) YYABORT; }
		        ;
xperm_neverallow_def	: NEVERALLOWXPERM names names ':' names identifier xperms ';'
```

`te_avtab_def` 汇集 allow、auditallow、neverallow 以及带扩展权限的 xperm 版本；`allow_def` 与 `neverallow_def` 都解析源与目标名称、冒号类名与权限名列表，xperm 版本另外解析 ioctl 命令或权限x 标识。语法层只识别语句形状，具体合法性、作用域与声明检查在 `define_*` 与后续 pass 中完成。

### 7. define_neveraudit 的类型与作用域检查

原文件 `checkpolicy/policy_define.c` L302-344：
```c
int define_neveraudit(void)
{
	char *type = NULL;
	struct type_datum *t;
	int rc = 0;

	type = queue_remove(id_queue);

	if (!type) {
		yyerror2("forgot to include type in neveraudit definition?");
		rc = -1;
		goto out;
	}

	if (pass == 1)
		goto out;

	if (!is_id_in_scope(SYM_TYPES, type)) {
		yyerror2("type %s is not within scope", type);
		rc = -1;
		goto out;
	}

	t = hashtab_search(policydbp->p_types.table, type);
	if (!t) {
		yyerror2("type is not defined: %s", type);
		rc = -1;
		goto out;
	}

	if (t->flavor == TYPE_ATTRIB) {
		yyerror2("attributes may not be neveraudit: %s", type);
		rc = -1;
		goto out;
	}

	if (set_local_type_flags(t, TYPE_FLAGS_NEVERAUDIT))
		rc = -1;

out:
	free(type);
	return rc;
}
```

`define_neveraudit` 从队列取出类型名，缺少类型时用 `yyerror2` 报告；在第一遍 pass 只返回，第二遍才用 `is_id_in_scope` 检查作用域、在类型符号表查找类型。属性不允许设为 neveraudit，只有普通类型才由 `set_local_type_flags` 写入 `TYPE_FLAGS_NEVERAUDIT`。该函数展示声明检查如何按遍数延迟执行。

### 8. optional 块的分支约束与声明编号

原文件 `checkpolicy/module_compiler.c` L1324-1374：
```c
int begin_optional(int pass)
{
	avrule_block_t *block = NULL;
	avrule_decl_t *decl;

	/* A block is tied to the blocks around it by their requirements
	 * alone, which end_avrule_block() copies into it.  An else branch
	 * applies when the requirements of its first branch are not met,
	 * which no requirement can say, and nothing else in a block or in
	 * the module format records the branch that a block is in: the
	 * block would be enabled, or its own else branch would, whether
	 * or not this else branch applies. */
	if (stack_top->in_else) {
		yyerror("an optional block cannot be in the else branch of an optional block");
		return -1;
	}
	if (pass == 1) {
		/* allocate a new avrule block for this optional block */
		if ((block = avrule_block_create()) == NULL ||
		    (decl = avrule_decl_create(next_decl_id)) == NULL) {
			goto cleanup;
		}
		block->flags |= AVRULE_OPTIONAL;
		block->branch_list = decl;
		last_block->next = block;
	} else {
		/* select the next block from the chain built during pass 1 */
		block = last_block->next;
		assert(block != NULL && block->branch_list != NULL &&
		       block->branch_list->decl_id == next_decl_id);
		decl = block->branch_list;
	}
	if (push_stack(1, block, decl) == -1) {
		goto cleanup;
	}
	stack_top->last_avrule = NULL;
	last_block = block;
	next_decl_id++;
	return 0;
cleanup:
	yyerror("Out of memory!");
	avrule_block_destroy(block);
	return -1;
}

int end_optional(int pass __attribute__((unused)))
{
	/* once nested conditionals are allowed, do the stack unfolding here */
	pop_stack();
	return 0;
}
```

`begin_optional` 拒绝位于另一个 optional 的 else 分支中的 optional 块，注释说明模块格式不记录块所在的 else 分支；pass 1 新建 `avrule_block` 与 `avrule_decl` 并置 `AVRULE_OPTIONAL`，pass 2 复用 pass 1 建好的块，最后压栈、重置 `last_avrule` 并递增声明编号。`end_optional` 仅弹出栈顶。

## 二、模块包、链接、展开与优化

### 9. 模块包写出的分段计数与限制

原文件 `libsepol/src/module.c` L890-940：
```c
int sepol_module_package_write(sepol_module_package_t *p,
			       struct sepol_policy_file *spf)
{
	struct policy_file *file = &spf->pf;
	policy_file_t polfile;
	uint32_t buf[5], offsets[5], len, nsec = 0;
	int i;

	if (p->policy) {
		/* compute policy length */
		policy_file_init(&polfile);
		polfile.type = PF_LEN;
		polfile.handle = file->handle;
		if (policydb_write(&p->policy->p, &polfile))
			return -1;
		len = polfile.len;
		if (!polfile.len)
			return -1;
		nsec++;

	} else {
		/* We don't support writing a package without a module at this point */
		return -1;
	}

	/* seusers and user_extra only supported in base at the moment */
	if ((p->seusers || p->user_extra) &&
	    (p->policy->p.policy_type != SEPOL_POLICY_BASE)) {
		ERR(file->handle,
		    "seuser and user_extra sections only supported in base");
		return -1;
	}

	if (p->file_contexts)
		nsec++;

	if (p->seusers)
		nsec++;

	if (p->user_extra)
		nsec++;

	if (p->netfilter_contexts)
		nsec++;

	buf[0] = cpu_to_le32(SEPOL_MODULE_PACKAGE_MAGIC);
	buf[1] = cpu_to_le32(p->version);
	buf[2] = cpu_to_le32(nsec);
	if (put_entry(buf, sizeof(uint32_t), 3, file) != 3)
		return -1;

```

`sepol_module_package_write` 先以 `PF_LEN` 计算策略体长度，没有策略体直接返回失败；seusers 与 user_extra 只允许出现在 base 包中，否则报错；随后统计 file_contexts、seusers、user_extra、netfilter_contexts 四个可选段并写出包魔数、版本与段数。该函数不在写出前重新编译模块。

### 10. link_modules 的类型、MLS 与版本前提

原文件 `libsepol/src/link.c` L2501-2560：
```c
int link_modules(sepol_handle_t *handle, policydb_t *b, policydb_t **mods,
		 int len, int verbose)
{
	int i, ret, retval = -1;
	policy_module_t **modules = NULL;
	link_state_t state;
	uint32_t num_mod_decls = 0;

	memset(&state, 0, sizeof(state));
	state.base = b;
	state.verbose = verbose;
	state.handle = handle;

	if (b->policy_type != POLICY_BASE) {
		ERR(state.handle, "Target of link was not a base policy.");
		return -1;
	}

	/* first allocate some space to hold the maps from module
	 * symbol's value to the destination symbol value; then do
	 * other preparation work */
	if ((modules = (policy_module_t **)calloc(len, sizeof(*modules))) ==
	    NULL) {
		ERR(state.handle, "Out of memory!");
		return -1;
	}
	for (i = 0; i < len; i++) {
		if (mods[i]->policy_type != POLICY_MOD) {
			ERR(state.handle,
			    "Tried to link in a policy that was not a module.");
			goto cleanup;
		}

		if (mods[i]->mls != b->mls) {
			if (b->mls)
				ERR(state.handle,
				    "Tried to link in a non-MLS module with an MLS base.");
			else
				ERR(state.handle,
				    "Tried to link in an MLS module with a non-MLS base.");
			goto cleanup;
		}

		if (mods[i]->policyvers > b->policyvers) {
			WARN(state.handle,
			     "Upgrading policy version from %u to %u",
			     b->policyvers, mods[i]->policyvers);
			b->policyvers = mods[i]->policyvers;
		}

		if ((modules[i] = (policy_module_t *)calloc(
			     1, sizeof(policy_module_t))) == NULL) {
			ERR(state.handle, "Out of memory!");
			goto cleanup;
		}
		modules[i]->policy = mods[i];
		if (prepare_module(&state, modules[i]) == -1) {
			goto cleanup;
		}
		num_mod_decls += modules[i]->num_decls;
```

`link_modules` 要求目标为 `POLICY_BASE`，逐模块确认类型为 `POLICY_MOD`、MLS 开关与 base 一致；若模块策略版本高于 base，则发出警告并把 base 版本提升到模块版本。随后为每个模块分配 `policy_module_t` 并调用 `prepare_module`，最后累计声明数量。不满足类型或 MLS 前提时直接失败，而不是尝试转换。

### 11. expand_module 的输出属性与映射表分配

原文件 `libsepol/src/expand.c` L3423-3490：
```c
int expand_module(sepol_handle_t *handle, policydb_t *base, policydb_t *out,
		  int verbose, int check)
{
	int retval = -1;
	unsigned int i;
	expand_state_t state;
	avrule_block_t *curblock;
	int repeats = 0;

	/* Flag the cond_node of tunables, so that the rules of avtrue_list
	 * or avfalse_list of a tunable, depending on its state value, would
	 * be added to te_avtab permanently. Whereas the disabled unused
	 * branch would be discarded.
	 *
	 * Originally this function is called at the very end of link phase,
	 * however, we need to keep the linked policy intact for analysis
	 * purpose. */
	discard_tunables(handle, base);

	expand_state_init(&state);

	state.verbose = verbose;
	state.typemap = NULL;
	state.base = base;
	state.out = out;
	state.handle = handle;

	if (base->policy_type != POLICY_BASE) {
		ERR(handle, "Target of expand was not a base policy.");
		return -1;
	}

	state.out->policy_type = POLICY_KERN;
	state.out->policyvers = POLICYDB_VERSION_MAX;
	if (state.base->name) {
		state.out->name = strdup(state.base->name);
		if (!state.out->name) {
			ERR(handle, "Out of memory!");
			goto cleanup;
		}
	}

	/* Copy mls state from base to out */
	out->mls = base->mls;
	out->handle_unknown = base->handle_unknown;

	/* Copy target from base to out */
	out->target_platform = base->target_platform;

	/* Copy policy capabilities */
	if (ebitmap_cpy(&out->policycaps, &base->policycaps)) {
		ERR(handle, "Out of memory!");
		goto cleanup;
	}

	if ((state.typemap = (uint32_t *)calloc(state.base->p_types.nprim,
						sizeof(uint32_t))) == NULL) {
		ERR(handle, "Out of memory!");
		goto cleanup;
	}

	state.boolmap =
		(uint32_t *)calloc(state.base->p_bools.nprim, sizeof(uint32_t));
	if (!state.boolmap) {
		ERR(handle, "Out of memory!");
		goto cleanup;
	}

```

`expand_module` 先 `discard_tunables` 丢弃未启用 tunable 分支，要求输入为 `POLICY_BASE`，输出类型定为 `POLICY_KERN`、策略版本设为 `POLICYDB_VERSION_MAX`，并复制名称、MLS 开关、`handle_unknown`、目标平台与策略能力。随后按类型与布尔数量分配 `typemap`、`boolmap`，任一步失败即清理返回。

### 12. policydb_optimize 的内核策略前提

原文件 `libsepol/src/optimize.c` L522-541：
```c
int policydb_optimize(policydb_t *p)
{
	struct type_vec *type_map;

	if (p->policy_type != POLICY_KERN)
		return -1;

	avtab_map(&p->te_avtab, remove_junk_permissions, p);
	avtab_map(&p->te_cond_avtab, remove_junk_permissions, p);

	type_map = build_type_map(p);
	if (!type_map)
		return -1;

	optimize_avtab(p, type_map);
	optimize_cond_avtab(p, type_map);

	destroy_type_map(p, type_map);
	return 0;
}
```

`policydb_optimize` 只接受 `POLICY_KERN`，对 `te_avtab` 与 `te_cond_avtab` 调用 `remove_junk_permissions` 去掉无效权限位，再构建类型映射表，调用 `optimize_avtab` 与 `optimize_cond_avtab` 合并冗余规则，最后释放映射表。非内核策略直接返回 -1，说明优化步骤位于展开之后而非模块链接阶段。

### 13. sepol_link_modules 与 sepol_expand_module 的薄包装

原文件 `libsepol/src/module.c` L1011-1022：
```c
int sepol_link_modules(sepol_handle_t *handle, sepol_policydb_t *base,
		       sepol_policydb_t **modules, size_t len, int verbose)
{
	return link_modules(handle, &base->p, (policydb_t **)modules, len,
			    verbose);
}

int sepol_expand_module(sepol_handle_t *handle, sepol_policydb_t *base,
			sepol_policydb_t *out, int verbose, int check)
{
	return expand_module(handle, &base->p, &out->p, verbose, check);
}
```

两个公开包装只把 `sepol_policydb_t` 取内层 `policydb_t` 后分别转调 `link_modules` 与 `expand_module`，其余参数原样传入并返回结果。它们不做额外的版本检查、权限检查或错误转换，因此上层调用方看到的错误码与链接、展开内部一致。

## 三、neverallow 断言与失败报告

### 14. neverallow 失败信息的三级格式

原文件 `libsepol/src/assertion.c` L40-75：
```c
static const char *policy_name(const policydb_t *p)
{
	return p->name ?: "policy.conf";
}

static void report_failure(sepol_handle_t *handle, const policydb_t *p,
			   const avrule_t *narule, unsigned int stype,
			   unsigned int ttype, const class_perm_node_t *curperm,
			   uint32_t perms)
{
	char *permstr = sepol_av_to_string(p, curperm->tclass, perms);

	if (narule->source_filename) {
		ERR(handle,
		    "neverallow on line %lu of %s (or line %lu of %s) violated by allow %s %s:%s {%s };",
		    narule->source_line, narule->source_filename, narule->line,
		    policy_name(p), p->p_type_val_to_name[stype],
		    p->p_type_val_to_name[ttype],
		    p->p_class_val_to_name[curperm->tclass - 1],
		    permstr ?: "<format-failure>");
	} else if (narule->line) {
		ERR(handle,
		    "neverallow on line %lu violated by allow %s %s:%s {%s };",
		    narule->line, p->p_type_val_to_name[stype],
		    p->p_type_val_to_name[ttype],
		    p->p_class_val_to_name[curperm->tclass - 1],
		    permstr ?: "<format-failure>");
	} else {
		ERR(handle, "neverallow violated by allow %s %s:%s {%s };",
		    p->p_type_val_to_name[stype], p->p_type_val_to_name[ttype],
		    p->p_class_val_to_name[curperm->tclass - 1],
		    permstr ?: "<format-failure>");
	}

	free(permstr);
}
```

`report_failure` 先用 `sepol_av_to_string` 把权限位转为字符串，再按 neverallow 是否带源文件名、是否带行号分别输出三种格式：同时有文件和行号时写成“第几行某文件（或某策略第几行）被 allow 违反”，只有行号时写行号，两者都没有则只写类型、类与权限集合；权限字符串格式化失败时以占位文本代替。该处决定构建日志中 neverallow 违规的可读形态。

### 15. check_assertions 遍历 neverallow 并累计失败

原文件 `libsepol/src/assertion.c` L902-956：
```c
int check_assertion(policydb_t *p, const avrule_t *narule)
{
	int rc;
	struct avtab_match_args args = {
		.handle = NULL,
		.p = p,
		.narule = narule,
		.errors = 0,
	};

	args.conditional = false;
	rc = avtab_map(&p->te_avtab, check_assertion_avtab_match, &args);

	if (rc == 0) {
		args.conditional = true;
		rc = avtab_map(&p->te_cond_avtab, check_assertion_avtab_match,
			       &args);
	}

	return rc;
}

int check_assertions(sepol_handle_t *handle, policydb_t *p,
		     const avrule_t *narules)
{
	int rc;
	const avrule_t *a;
	unsigned long errors = 0;

	for (a = narules; a != NULL; a = a->next) {
		if (!(a->specified &
		      (AVRULE_NEVERALLOW | AVRULE_XPERMS_NEVERALLOW)))
			continue;
		rc = check_assertion(p, a);
		if (rc < 0) {
			ERR(handle,
			    "Error occurred while checking neverallows");
			return -1;
		}
		if (rc) {
			rc = report_assertion_failures(handle, p, a);
			if (rc < 0) {
				ERR(handle,
				    "Error occurred while checking neverallows");
				return -1;
			}
			errors += rc;
		}
	}

	if (errors)
		ERR(handle, "%lu neverallow failures occurred", errors);

	return errors ? -1 : 0;
}
```

`check_assertion` 先对 `te_avtab` 做匹配，若未发现再对 `te_cond_avtab` 做匹配；`check_assertions` 只检查带 `AVRULE_NEVERALLOW` 或 `AVRULE_XPERMS_NEVERALLOW` 标志的规则，命中时调用 `report_assertion_failures` 累计错误数。循环结束后若错误数非零，记录“共多少次 neverallow 失败”并返回 -1，否则返回 0；内部错误则立即返回 -1。
