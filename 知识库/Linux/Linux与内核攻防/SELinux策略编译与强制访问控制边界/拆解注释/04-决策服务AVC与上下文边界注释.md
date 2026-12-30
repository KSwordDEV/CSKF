# SELinux 访问向量决策、AVC 缓存、上下文接口与状态查询注释

本篇围绕 SELinux 标签 `v3.12.2` 固定提交中 libsepol 的访问向量计算与原因返回、MLS 范围校验、条件表达式求值、约束表达式辅助函数、avtab 插入，以及 libselinux 的 AVC 缓存结构、`avc_has_perm` 判定路径、`selinux_check_access`、`security_compute_av/create/relabel`、进程属性写入、策略版本与 reject_unknown 读取、配置解析与 `sestatus`，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 libsepol、libselinux、libsemanage 或任何策略加载与内核查询，未访问任何 `selinuxfs` 节点；全部机制判断未执行、未实测。行号均相对 `上游原文/selinux-v3.12.2/`。本篇节选 19 处。

## 一、访问向量决策、MLS、条件与 avtab

### 1. context_struct_compute_av 的 TE 访问向量计算

原文件 `libsepol/src/services.c` L948-1015：
```c
static int context_struct_compute_av(context_struct_t *scontext,
				     context_struct_t *tcontext,
				     sepol_security_class_t tclass,
				     sepol_access_vector_t requested,
				     struct sepol_av_decision *avd,
				     unsigned int *reason, char **r_buf,
				     unsigned int flags)
{
	constraint_node_t *constraint;
	struct role_allow *ra;
	avtab_key_t avkey;
	class_datum_t *tclass_datum;
	avtab_ptr_t node;
	ebitmap_t *sattr, *tattr;
	ebitmap_node_t *snode, *tnode;
	unsigned int i, j;

	if (!tclass || tclass > policydb->p_classes.nprim) {
		ERR(NULL, "unrecognized class %d", tclass);
		return -EINVAL;
	}
	tclass_datum = policydb->class_val_to_struct[tclass - 1];

	/* 
	 * Initialize the access vectors to the default values.
	 */
	avd->allowed = 0;
	avd->decided = 0xffffffff;
	avd->auditallow = 0;
	avd->auditdeny = 0xffffffff;
	avd->seqno = latest_granting;
	if (reason)
		*reason = 0;

	/*
	 * If a specific type enforcement rule was defined for
	 * this permission check, then use it.
	 */
	avkey.target_class = tclass;
	avkey.specified = AVTAB_AV;
	sattr = &policydb->type_attr_map[scontext->type - 1];
	tattr = &policydb->type_attr_map[tcontext->type - 1];
	ebitmap_for_each_positive_bit(sattr, snode, i) {
		ebitmap_for_each_positive_bit(tattr, tnode, j) {
			avkey.source_type = i + 1;
			avkey.target_type = j + 1;
			for (node = avtab_search_node(&policydb->te_avtab,
						      &avkey);
			     node != NULL; node = avtab_search_node_next(
						   node, avkey.specified)) {
				if (node->key.specified == AVTAB_ALLOWED)
					avd->allowed |= node->datum.data;
				else if (node->key.specified ==
					 AVTAB_AUDITALLOW)
					avd->auditallow |= node->datum.data;
				else if (node->key.specified == AVTAB_AUDITDENY)
					avd->auditdeny &= node->datum.data;
			}

			/* Check conditional av table for additional permissions */
			cond_compute_av(&policydb->te_cond_avtab, &avkey, avd);
		}
	}

	if (requested & ~avd->allowed) {
		if (reason)
			*reason |= SEPOL_COMPUTEAV_TE;
		requested &= avd->allowed;
```

`context_struct_compute_av` 先拒绝超出类符号表范围的 `tclass`，把 `allowed`、`auditallow` 清 0，`decided` 与 `auditdeny` 置全 1，并记录 `latest_granting` 作为序号。随后对源与目标的类型属性位图做双重遍历，在 `te_avtab` 中查找对应类别的允许、审计允许与审计拒绝项并合并权限位，同时查询 `te_cond_avtab`；若请求权限不含于允许位，则置 `SEPOL_COMPUTEAV_TE` 原因位并把请求裁剪到允许集合。

### 2. sepol_compute_av_reason 的 SID 查找与错误返回

原文件 `libsepol/src/services.c` L1131-1156：
```c
int sepol_compute_av_reason(sepol_security_id_t ssid, sepol_security_id_t tsid,
			    sepol_security_class_t tclass,
			    sepol_access_vector_t requested,
			    struct sepol_av_decision *avd, unsigned int *reason)
{
	context_struct_t *scontext = NULL, *tcontext = NULL;
	int rc = 0;

	scontext = sepol_sidtab_search(sidtab, ssid);
	if (!scontext) {
		ERR(NULL, "unrecognized source SID %d", ssid);
		rc = -EINVAL;
		goto out;
	}
	tcontext = sepol_sidtab_search(sidtab, tsid);
	if (!tcontext) {
		ERR(NULL, "unrecognized target SID %d", tsid);
		rc = -EINVAL;
		goto out;
	}

	rc = context_struct_compute_av(scontext, tcontext, tclass, requested,
				       avd, reason, NULL, 0);
out:
	return rc;
}
```

`sepol_compute_av_reason` 用源 SID 与目标 SID 在 `sidtab` 中查找安全上下文，任一未找到即记录未识别 SID 并返回 `-EINVAL`；找到后调用 `context_struct_compute_av`，把原因位指针与空原因缓冲区传入。`sepol_compute_av` 只是把局部原因变量传给该函数并返回结果，因此普通调用者拿不到具体拒绝原因文本。

### 3. sepol_compute_av 的简化包装

原文件 `libsepol/src/services.c` L1204-1212：
```c
int sepol_compute_av(sepol_security_id_t ssid, sepol_security_id_t tsid,
		     sepol_security_class_t tclass,
		     sepol_access_vector_t requested,
		     struct sepol_av_decision *avd)
{
	unsigned int reason = 0;
	return sepol_compute_av_reason(ssid, tsid, tclass, requested, avd,
				       &reason);
}
```

`sepol_compute_av` 声明局部 `reason` 变量并直接调用 `sepol_compute_av_reason`，返回值原样上交。它不解析原因位，也不申请原因字符串缓冲，适合只需要 `decided`、`allowed`、`auditallow`、`auditdeny` 与序号的调用场景；需要原因文本的调用方应使用带 `reason_buffer` 的接口。

### 4. mls_context_isvalid 的级别与类别关联检查

原文件 `libsepol/src/mls.c` L239-285：
```c
int mls_context_isvalid(const policydb_t *p, const context_struct_t *c)
{
	level_datum_t *levdatum;
	user_datum_t *usrdatum;
	unsigned int i, l;
	ebitmap_node_t *cnode;
	hashtab_key_t key;

	if (!p->mls)
		return 1;

	/*
	 * MLS range validity checks: high must dominate low, low level must
	 * be valid (category set <-> sensitivity check), and high level must
	 * be valid (category set <-> sensitivity check)
	 */
	if (!mls_level_dom(&c->range.level[1], &c->range.level[0]))
		/* High does not dominate low. */
		return 0;

	for (l = 0; l < 2; l++) {
		if (!c->range.level[l].sens ||
		    c->range.level[l].sens > p->p_levels.nprim)
			return 0;

		key = p->p_sens_val_to_name[c->range.level[l].sens - 1];
		if (!key)
			return 0;

		levdatum =
			(level_datum_t *)hashtab_search(p->p_levels.table, key);
		if (!levdatum)
			return 0;

		ebitmap_for_each_positive_bit(&c->range.level[l].cat, cnode,
					      i) {
			if (i > p->p_cats.nprim)
				return 0;
			if (!ebitmap_get_bit(&levdatum->level->cat, i))
				/*
				 * Category may not be associated with
				 * sensitivity in low level.
				 */
				return 0;
		}
	}

```

非 MLS 策略下该函数直接返回 1；启用 MLS 时先要求高范围级别支配低级别，再分别检查两级：敏感级必须非零且不超过符号表数量，名字在名称数组中存在，符号表能查到对应 `level_datum_t`，且级别内每个类别编号不超过类别总数并属于该敏感级允许的类别位图。任一项不满足即返回 0，属于结构合法性而非实例授权判断。

### 5. cond_evaluate_expr 的条件表达式求值

原文件 `libsepol/src/conditional.c` L209-260：
```c
int cond_evaluate_expr(policydb_t *p, cond_expr_t *expr)
{
	cond_expr_t *cur;
	int s[COND_EXPR_MAXDEPTH];
	int sp = -1;

	s[0] = -1;

	for (cur = expr; cur != NULL; cur = cur->next) {
		switch (cur->expr_type) {
		case COND_BOOL:
			if (sp == (COND_EXPR_MAXDEPTH - 1))
				return -1;
			sp++;
			s[sp] = p->bool_val_to_struct[cur->boolean - 1]->state;
			break;
		case COND_NOT:
			if (sp < 0)
				return -1;
			s[sp] = !s[sp];
			break;
		case COND_OR:
			if (sp < 1)
				return -1;
			sp--;
			s[sp] |= s[sp + 1];
			break;
		case COND_AND:
			if (sp < 1)
				return -1;
			sp--;
			s[sp] &= s[sp + 1];
			break;
		case COND_XOR:
			if (sp < 1)
				return -1;
			sp--;
			s[sp] ^= s[sp + 1];
			break;
		case COND_EQ:
			if (sp < 1)
				return -1;
			sp--;
			s[sp] = (s[sp] == s[sp + 1]);
			break;
		case COND_NEQ:
			if (sp < 1)
				return -1;
			sp--;
			s[sp] = (s[sp] != s[sp + 1]);
			break;
		default:
```

`cond_evaluate_expr` 对条件表达式树按操作符求值，布尔或可调项的值来自符号表数据，组合运算按逻辑与、或、非及括号计算，返回 0 或 1。它只读取当前布尔状态，不改变策略；后续 `evaluate_cond_node` 会用新结果与节点已保存状态比较，决定是否更新条件访问表中的表项与列表。

### 6. constraint_expr_init 与 destroy 的资源管理

原文件 `libsepol/src/constraint.c` L28-51：
```c
int constraint_expr_init(constraint_expr_t *expr)
{
	memset(expr, 0, sizeof(*expr));
	ebitmap_init(&expr->names);
	if ((expr->type_names = malloc(sizeof(*expr->type_names))) == NULL) {
		return -1;
	}
	type_set_init(expr->type_names);
	return 0;
}

void constraint_expr_destroy(constraint_expr_t *expr)
{
	constraint_expr_t *next;

	while (expr != NULL) {
		next = expr->next;
		ebitmap_destroy(&expr->names);
		type_set_destroy(expr->type_names);
		free(expr->type_names);
		free(expr);
		expr = next;
	}
}
```

`constraint_expr_init` 清零表达式节点、初始化名字位图并为 `type_names` 分配类型集合结构，分配失败返回 -1；`constraint_expr_destroy` 沿 `next` 链逐节点释放名字位图、类型集合与节点本身。该文件只提供表达式节点的构造与释放辅助，不含约束匹配或求值逻辑。

### 7. avtab_insert 的重复项拒绝与链式插入

原文件 `libsepol/src/avtab.c` L136-176：
```c
int avtab_insert(avtab_t *h, avtab_key_t *key, avtab_datum_t *datum)
{
	int hvalue;
	avtab_ptr_t prev, cur, newnode;
	uint16_t specified = key->specified &
			     ~(AVTAB_ENABLED | AVTAB_ENABLED_OLD);

	if (!h || !h->htable)
		return SEPOL_ENOMEM;

	hvalue = avtab_hash(key, h->mask);
	for (prev = NULL, cur = h->htable[hvalue]; cur;
	     prev = cur, cur = cur->next) {
		if (key->source_type == cur->key.source_type &&
		    key->target_type == cur->key.target_type &&
		    key->target_class == cur->key.target_class &&
		    (specified & cur->key.specified)) {
			/* Extended permissions are not necessarily unique */
			if (specified &
			    (AVTAB_XPERMS | AVTAB_XPERMS_NEVERALLOW))
				break;
			return SEPOL_EEXIST;
		}
		if (key->source_type < cur->key.source_type)
			break;
		if (key->source_type == cur->key.source_type &&
		    key->target_type < cur->key.target_type)
			break;
		if (key->source_type == cur->key.source_type &&
		    key->target_type == cur->key.target_type &&
		    key->target_class < cur->key.target_class)
			break;
	}

	newnode = avtab_insert_node(h, hvalue, prev, key, datum);
	if (!newnode)
		return SEPOL_ENOMEM;

	return 0;
}

```

`avtab_insert` 按键哈希定位桶，遍历链时若发现相同键则直接返回错误，避免同一访问向量键重复写入；找到插入点后调用 `avtab_insert_node` 创建节点，扩展权限项会另行分配权限结构。该函数要求键唯一，而相邻的 `avtab_insert_nonunique` 允许同一键多次出现，两者分别服务于不同构建阶段。

## 二、libselinux AVC 与决策客户端

### 8. AVC 缓存槽位、节点与回调结构

原文件 `libselinux/src/avc.c` L16-50：
```c
#define AVC_CACHE_SLOTS 512
#define AVC_CACHE_MAXNODES 410

struct avc_entry {
	security_id_t ssid;
	security_id_t tsid;
	security_class_t tclass;
	struct av_decision avd;
	security_id_t create_sid;
	int used; /* used recently */
};

struct avc_node {
	struct avc_entry ae;
	struct avc_node *next;
};

struct avc_cache {
	struct avc_node *slots[AVC_CACHE_SLOTS];
	uint32_t lru_hint; /* LRU hint for reclaim scan */
	uint32_t active_nodes;
	uint32_t latest_notif; /* latest revocation notification */
};

struct avc_callback_node {
	int (*callback)(uint32_t event, security_id_t ssid, security_id_t tsid,
			security_class_t tclass, access_vector_t perms,
			access_vector_t *out_retained);
	uint32_t events;
	security_id_t ssid;
	security_id_t tsid;
	security_class_t tclass;
	access_vector_t perms;
	struct avc_callback_node *next;
};
```

`AVC_CACHE_SLOTS` 为 512、`AVC_CACHE_MAXNODES` 为 410；`avc_entry` 保存源/目标 SID、类、决策结果、创建 SID 与最近使用标记，`avc_node` 在条目外再挂链表指针，`avc_cache` 用槽位数组、LRU 提示、活动节点数与最新撤销通知序号描述全局缓存。回调节点记录事件掩码、SID 与类条件及回调函数，供撤销通知时分发。

### 9. avc_has_perm_noaudit 的引用缓存、查询与降级

原文件 `libselinux/src/avc.c` L823-898：
```c
int avc_has_perm_noaudit(security_id_t ssid, security_id_t tsid,
			 security_class_t tclass, access_vector_t requested,
			 struct avc_entry_ref *aeref, struct av_decision *avd)
{
	struct avc_entry *ae;
	int rc = 0;
	struct avc_entry entry;
	access_vector_t denied;
	struct avc_entry_ref ref;

	if (avd)
		avd_init(avd);

	if (!avc_using_threads && !avc_app_main_loop) {
		(void)selinux_status_updated();
	}

	if (!aeref) {
		avc_entry_ref_init(&ref);
		aeref = &ref;
	}

	avc_get_lock(avc_lock);
	avc_cache_stats_incr(entry_lookups);
	ae = aeref->ae;
	if (ae) {
		if (ae->ssid == ssid && ae->tsid == tsid &&
		    ae->tclass == tclass &&
		    ((ae->avd.decided & requested) == requested)) {
			avc_cache_stats_incr(entry_hits);
			ae->used = 1;
		} else {
			avc_cache_stats_incr(entry_discards);
			ae = NULL;
		}
	}

	if (!ae) {
		avc_cache_stats_incr(entry_misses);
		rc = avc_lookup(ssid, tsid, tclass, requested, aeref);
		if (rc) {
			rc = security_compute_av_flags_raw(ssid->ctx, tsid->ctx,
							   tclass, requested,
							   &entry.avd);
			if (rc && errno == EINVAL && !avc_enforcing) {
				rc = errno = 0;
				goto out;
			}
			if (rc)
				goto out;
			rc = avc_insert(ssid, tsid, tclass, &entry, aeref);
			if (rc)
				goto out;
		}
		ae = aeref->ae;
	}

	if (avd)
		memcpy(avd, &ae->avd, sizeof(*avd));

	denied = requested & ~(ae->avd.allowed);

	if (!requested || denied) {
		if (!avc_enforcing ||
		    (ae->avd.flags & SELINUX_AVD_FLAGS_PERMISSIVE))
			ae->avd.allowed |= requested;
		else {
			errno = EACCES;
			rc = -1;
		}
	}

out:
	avc_release_lock(avc_lock);
	return rc;
}
```

`avc_has_perm_noaudit` 先检查调用方传入的条目引用是否匹配 SID、类与已决策权限，命中则标记最近使用，否则查哈希缓存；仍未命中时调用 `security_compute_av_flags_raw` 向内核查询并插入缓存。计算拒绝位后，若不在强制模式、决策带 permissive 标志或请求为空，则把请求并入允许位；否则置 `EACCES` 并返回 -1。EINVAL 且非强制模式下按允许处理并置错误号为 0。

### 10. avc_has_perm 的审计包装

原文件 `libselinux/src/avc.c` L900-912：
```c
int avc_has_perm(security_id_t ssid, security_id_t tsid,
		 security_class_t tclass, access_vector_t requested,
		 struct avc_entry_ref *aeref, void *auditdata)
{
	struct av_decision avd;
	int errsave, rc;

	rc = avc_has_perm_noaudit(ssid, tsid, tclass, requested, aeref, &avd);
	errsave = errno;
	avc_audit(ssid, tsid, tclass, requested, &avd, rc, auditdata);
	errno = errsave;
	return rc;
}
```

`avc_has_perm` 调用无审计版本取得决策与返回码，保存 `errno`，无论允许与否都调用 `avc_audit` 生成审计记录，最后恢复 `errno` 并返回原返回码。该分层把权限判定与审计输出分开，调用方可选择只判定不写审计的接口。

### 11. selinux_check_access 的上下文到类权限转换

原文件 `libselinux/src/checkAccess.c` L29-87：
```c
int selinux_check_access(const char *scon, const char *tcon, const char *class,
			 const char *perm, void *aux)
{
	int rc;
	security_id_t scon_id;
	security_id_t tcon_id;
	security_class_t sclass;
	access_vector_t av;

	__selinux_once(once, avc_init_once);

	if (selinux_enabled != 1)
		return 0;

	if (!avc_ok) {
		errno = EINVAL;
		return -1;
	}

	rc = avc_context_to_sid(scon, &scon_id);
	if (rc < 0)
		return rc;

	rc = avc_context_to_sid(tcon, &tcon_id);
	if (rc < 0)
		return rc;

	(void)selinux_status_updated();

	selinux_string_to_class_perm(class, perm, &sclass, &av);
	if (sclass == 0) {
		rc = errno;
		if (rc != EINVAL) {
			/* The lookup failed; the class is not unknown. */
			avc_log(SELINUX_ERROR, "Cannot look up class %s: %m",
				class);
			errno = rc;
			return -1;
		}
		avc_log(SELINUX_ERROR, "Unknown class %s", class);

		if (allow_unknown())
			return 0;
		errno = rc;
		return -1;
	}

	if (av == 0) {
		rc = errno;
		avc_log(SELINUX_ERROR, "Unknown permission %s for class %s",
			perm, class);
		if (allow_unknown())
			return 0;
		errno = rc;
		return -1;
	}

	return avc_has_perm(scon_id, tcon_id, sclass, av, NULL, aux);
}
```

`selinux_check_access` 首次调用时初始化 AVC；SELinux 未启用直接返回 0。随后把源与目标上下文字符串转为 SID，刷新状态并解析类名与权限名；类或权限未知时记录错误，若配置允许未知则返回 0，否则返回 -1 并保留错误号。两者都合法时调用 `avc_has_perm` 完成判定，`aux` 透传给审计。

### 12. security_compute_av_flags_raw 的返回解析与位图映射

原文件 `libselinux/src/compute_av.c` L13-70：
```c
int security_compute_av_flags_raw(const char *scon, const char *tcon,
				  security_class_t tclass,
				  access_vector_t requested,
				  struct av_decision *avd)
{
	char path[PATH_MAX];
	char *buf;
	size_t len;
	int fd, ret;
	security_class_t kclass;

	if (!selinux_mnt) {
		errno = ENOENT;
		return -1;
	}

	snprintf(path, sizeof path, "%s/access", selinux_mnt);
	fd = open(path, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return -1;

	len = selinux_page_size;
	buf = malloc(len);
	if (!buf) {
		ret = -1;
		goto out;
	}

	kclass = unmap_class(tclass);

	ret = snprintf(buf, len, "%s %s %hu %x", scon, tcon, kclass,
		       unmap_perm(tclass, requested));
	if (ret < 0 || (size_t)ret >= len) {
		errno = EOVERFLOW;
		ret = -1;
		goto out;
	}

	ret = write(fd, buf, strlen(buf));
	if (ret < 0)
		goto out;

	memset(buf, 0, len);
	ret = read(fd, buf, len - 1);
	if (ret < 0)
		goto out;

	ret = sscanf(buf, "%x %x %x %x %u %x", &avd->allowed, &avd->decided,
		     &avd->auditallow, &avd->auditdeny, &avd->seqno,
		     &avd->flags);
	if (ret < 5) {
		ret = -1;
		goto out;
	} else if (ret < 6)
		avd->flags = 0;

	/*
	 * If the tclass could not be mapped to a kernel class at all, the
```

该函数把上下文、类与请求权限提交给内核接口，读取返回字符串并用 `sscanf` 解析十六进制 `allowed`、`decided`、`auditallow`、`auditdeny` 以及 `seqno` 与 `flags`；若内核未给出 flags 则补 0，随后调用 `map_decision` 按当前用户态权限位布局转换决策位。解析或调用失败返回错误，不填充半成品决策。

### 13. security_compute_create 的名称与 raw 分支

原文件 `libselinux/src/compute_create.c` L111-149：
```c
int security_compute_create_raw(const char *scon, const char *tcon,
				security_class_t tclass, char **newcon)
{
	return security_compute_create_name_raw(scon, tcon, tclass, NULL,
						newcon);
}

int security_compute_create_name(const char *scon, const char *tcon,
				 security_class_t tclass, const char *objname,
				 char **newcon)
{
	int ret;
	char *rscon;
	char *rtcon;
	char *rnewcon;

	if (selinux_trans_to_raw_context(scon, &rscon))
		return -1;
	if (selinux_trans_to_raw_context(tcon, &rtcon)) {
		freecon(rscon);
		return -1;
	}

	ret = security_compute_create_name_raw(rscon, rtcon, tclass, objname,
					       &rnewcon);
	freecon(rscon);
	freecon(rtcon);
	if (!ret) {
		ret = selinux_raw_to_trans_context(rnewcon, newcon);
		freecon(rnewcon);
	}

	return ret;
}

int security_compute_create(const char *scon, const char *tcon,
			    security_class_t tclass, char **newcon)
{
	return security_compute_create_name(scon, tcon, tclass, NULL, newcon);
```

`security_compute_create_raw` 以空对象名调用 `security_compute_create_name_raw`；`security_compute_create_name` 先把输入上下文转为内部形式，再携带对象名调用 raw 实现，并把结果上下文写回 `newcon`；`security_compute_create` 再以空名包装。三个入口的差别只在是否携带对象名与是否转换上下文表示。

### 14. security_compute_relabel 的上下文转换与结果写回

原文件 `libselinux/src/compute_relabel.c` L66-91：
```c
int security_compute_relabel(const char *scon, const char *tcon,
			     security_class_t tclass, char **newcon)
{
	int ret;
	char *rscon;
	char *rtcon;
	char *rnewcon;

	if (selinux_trans_to_raw_context(scon, &rscon))
		return -1;
	if (selinux_trans_to_raw_context(tcon, &rtcon)) {
		freecon(rscon);
		return -1;
	}

	ret = security_compute_relabel_raw(rscon, rtcon, tclass, &rnewcon);

	freecon(rscon);
	freecon(rtcon);
	if (!ret) {
		ret = selinux_raw_to_trans_context(rnewcon, newcon);
		freecon(rnewcon);
	}

	return ret;
}
```

`security_compute_relabel` 把源与目标上下文转换为内部表示，调用 `security_compute_relabel_raw` 计算重标后的新上下文，再把结果写入 `newcon` 并返回其返回码；转换或计算失败不写入结果。底层 raw 函数负责与内核接口交换查询并解析返回字符串。

## 三、进程属性、版本读取、配置与状态查询

### 15. setprocattrcon_raw 的去重、写入与清空

原文件 `libselinux/src/procattr.c` L200-245：
```c
static int setprocattrcon_raw(const char *context, const char *attr,
			      char **prev_context)
{
	int fd;
	ssize_t ret;
	int errno_hold;
	char *context2 = NULL;

	__selinux_once(once, init_procattr);
	init_thread_destructor();

	if (!context && !*prev_context)
		return 0;
	if (context && *prev_context && *prev_context != UNSET &&
	    !strcmp(context, *prev_context))
		return 0;

	fd = openattr(0, attr, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return -1;
	if (context) {
		ret = -1;
		context2 = strdup(context);
		if (!context2)
			goto out;
		do {
			ret = write(fd, context2, strlen(context2) + 1);
		} while (ret < 0 && errno == EINTR);
	} else {
		do {
			ret = write(fd, NULL, 0); /* clear */
		} while (ret < 0 && errno == EINTR);
	}
out:
	errno_hold = errno;
	close(fd);
	errno = errno_hold;
	if (ret < 0) {
		free(context2);
		return -1;
	} else {
		if (*prev_context != UNSET)
			free(*prev_context);
		*prev_context = context2;
		return 0;
	}
```

`setprocattrcon_raw` 在上下文与上次值都为空时直接返回 0；若新值与已保存值相同也跳过写入。否则以读写方式打开进程属性文件：有上下文时复制字符串并连同结尾零字节写入，无上下文时写零长度以清空；写入遇 `EINTR` 重试，失败保留错误号并返回 -1，成功则释放旧缓存并保存新字符串（`UNSET` 不释放）。

### 16. security_policyvers 读取 policyvers 节点与缺省回退

原文件 `libselinux/src/policyvers.c` L12-42：
```c
int security_policyvers(void)
{
	int fd, ret;
	char path[PATH_MAX];
	char buf[20];
	unsigned vers = DEFAULT_POLICY_VERSION;

	if (!selinux_mnt) {
		errno = ENOENT;
		return -1;
	}

	snprintf(path, sizeof path, "%s/policyvers", selinux_mnt);
	fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0) {
		if (errno == ENOENT)
			return vers;
		else
			return -1;
	}
	memset(buf, 0, sizeof buf);
	ret = read(fd, buf, sizeof buf - 1);
	close(fd);
	if (ret < 0)
		return -1;

	if (sscanf(buf, "%u", &vers) != 1)
		return -1;

	return vers;
}
```

`security_policyvers` 在挂载点为空时返回 `ENOENT`；否则打开 `policyvers` 节点读取并关闭，返回 `sscanf` 解析出的无符号版本号。若节点不存在（`ENOENT`）则返回默认值 `DEFAULT_POLICY_VERSION`，其他打开、读取或解析失败返回 -1。该函数只汇报内核接口值，不校验与编译期最大版本的关系。

### 17. security_reject_unknown 读取 reject_unknown 节点

原文件 `libselinux/src/reject_unknown.c` L12-38：
```c
int security_reject_unknown(void)
{
	int fd, ret, reject_unknown = 0;
	char path[PATH_MAX];
	char buf[20];

	if (!selinux_mnt) {
		errno = ENOENT;
		return -1;
	}

	snprintf(path, sizeof(path), "%s/reject_unknown", selinux_mnt);
	fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;

	memset(buf, 0, sizeof(buf));
	ret = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (ret < 0)
		return -1;

	if (sscanf(buf, "%d", &reject_unknown) != 1)
		return -1;

	return reject_unknown;
}
```

`security_reject_unknown` 在挂载点为空时返回 `ENOENT`，打开 `reject_unknown` 节点读取最多 19 字节文本并用 `sscanf` 解析为整数返回；打开、读取或解析失败均返回 -1。函数没有默认值回退，调用方需自行区分“不支持”与“值为 0”。

### 18. selinux_getenforcemode 的配置文件优先规则

原文件 `libselinux/src/selinux_config.c` L117-160：
```c
int selinux_getenforcemode(int *enforce)
{
	FILE *cfg = open_selinux_config();
	char *buf = NULL;
	size_t buf_len = 0;
	int ret = -1, mode;
	const size_t len = sizeof(SELINUXTAG) - 1;

	if (!cfg)
		return -1;

	__fsetlocking(cfg, FSETLOCKING_BYCALLER);

	/*
	 * The first line that begins with the tag as it is written here
	 * decides.  Only a file without such a line is read as for
	 * SELINUXTYPE=, where white space before the tag and any case are
	 * accepted: its first line of that kind decides then.
	 */
	while (getline(&buf, &buf_len, cfg) > 0) {
		const bool exact = !strncmp(buf, SELINUXTAG, len);
		const char *tag = buf;

		if (!exact) {
			if (ret == 0)
				continue;
			while (isspace((unsigned char)*tag))
				tag++;
			if (strncasecmp(tag, SELINUXTAG, len))
				continue;
		}

		tag += len;
		while (isspace((unsigned char)*tag))
			tag++;

		if (!strncasecmp(tag, "enforcing", sizeof("enforcing") - 1))
			mode = 1;
		else if (!strncasecmp(tag, "permissive",
				      sizeof("permissive") - 1))
			mode = 0;
		else if (!strncasecmp(tag, "disabled", sizeof("disabled") - 1))
			mode = -1;
		else
```

`selinux_getenforcemode` 打开 SELinux 配置文件逐行读取 `SELINUXTAG`：仅当行首与标记完全一致时视为精确匹配，其值 enforcing、permissive、disabled 分别映射 1、0、-1 并立即决定结果；只有文件中不存在精确匹配行时，才在已取到结果后跳过、对带前导空白或大小写不同的同类行做不区分大小写匹配。该优先级决定了 `sestatus` 中“配置文件模式”的显示来源。

### 19. sestatus 的模式显示分支

原文件 `policycoreutils/sestatus/sestatus.c` L335-385：
```c
	printf_tab("Loaded policy name:");
	pol_path = strdup(selinux_policy_root());
	if (pol_path) {
		pol_name = basename(pol_path);
		puts(pol_name);
		free(pol_path);
	} else {
		printf("error (%s)\n", strerror(errno));
	}

	printf_tab("Current mode:");
	rc = security_getenforce();
	switch (rc) {
	case 1:
		printf("enforcing\n");
		break;
	case 0:
		printf("permissive\n");
		break;
	default:
		printf("unknown (%s)\n", strerror(errno));
		break;
	}

	printf_tab("Mode from config file:");
	if (selinux_getenforcemode(&rc) == 0) {
		switch (rc) {
		case 1:
			printf("enforcing\n");
			break;
		case 0:
			printf("permissive\n");
			break;
		case -1:
			printf("disabled\n");
			break;
		}
	} else {
		printf("error (%s)\n", strerror(errno));
	}

	printf_tab("Policy MLS status:");
	rc = is_selinux_mls_enabled();
	switch (rc) {
	case 0:
		printf("disabled\n");
		break;
	case 1:
		printf("enabled\n");
		break;
	default:
```

该段先取 `selinux_policy_root()` 的末级目录名显示加载的策略名；再用 `security_getenforce()` 的 1、0 与其他值分别显示 enforcing、permissive、unknown；随后用 `selinux_getenforcemode` 的 1、0、-1 显示配置文件中的 enforcing、permissive、disabled；最后用 `is_selinux_mls_enabled()` 显示 MLS 开关。每处失败都按错误分支打印错误信息。
