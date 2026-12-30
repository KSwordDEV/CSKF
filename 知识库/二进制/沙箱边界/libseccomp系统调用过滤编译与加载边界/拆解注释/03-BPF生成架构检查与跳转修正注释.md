# 拆解注释 03：BPF 生成、架构检查、跳转修正与块去重

本篇围绕 libseccomp 标签 `v2.6.2`（annotated tag 对象 `3a988efc60b8edf266c343e0ce1c487741430448`，解引用提交 `72d90906ebcc6a2706868d58404e10a3086ed142`，提交日期 2026-11-20）的 BPF 生成器 `src/gen_bpf.c`、其接口声明 `src/gen_bpf.h`、内核常量兜底定义 `src/system.h` 以及 x32 架构定义 `src/arch-x32.h`、`src/arch-x32.c`，节选 25 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/libseccomp-v2.6.2/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符；本篇对 `src/system.h` 的节选区间已避开登记在 [上游原文/README.md](../上游原文/README.md) 第七节的那一行上游自带标记词。全部内容为静态阅读，未安装、未编译、未启动或执行 libseccomp 或任何依赖，未生成、导出或加载任何 BPF 程序，所有结论未执行、未实测。生成器在规则库中的输入结构见 [02-规则树参数链优先级与事务注释.md](02-规则树参数链优先级与事务注释.md)。

## 一、BPF 程序结构与生成器常量

### 1. bpf_program 结构与程序大小宏

原文件 `src/gen_bpf.h` L31-42：
```c
/* NOTE - do not change this structure, it is part of the prctl() API */
struct bpf_program {
	uint16_t blk_cnt;
	bpf_instr_raw *blks;
};
#define BPF_PGM_SIZE(x) \
	((x)->blk_cnt * sizeof(*((x)->blks)))

int gen_bpf_generate(const struct db_filter_col *col,
		     struct bpf_program **prgm_ptr);
void gen_bpf_release(struct bpf_program *program);

```

注释明确该结构是 `prctl()` API 的一部分，不得改动。`struct bpf_program` 只有 `uint16_t blk_cnt` 与 `bpf_instr_raw *blks` 两个字段，`BPF_PGM_SIZE(x)` 展开为 `blk_cnt * sizeof(*blks)`，即以 8 字节指令为单位的程序长度。`blk_cnt` 是 16 位，因此单个过滤器最多 65,535 条指令，这正是 `src/gen_bpf.c` L436-439 用 `UINT16_MAX` 做溢出检查的原因。

### 2. 分配增量、累加器状态、跳转类型与指令结构

原文件 `src/gen_bpf.c` L45-116：
```c
/* allocation increments */
#define AINC_BLK			2
#define AINC_PROG			64

/* binary tree definitions */
#define SYSCALLS_PER_NODE		(4)
#define BTREE_HSH_INVALID		(UINT64_MAX)
#define BTREE_SYSCALL_INVALID		(UINT_MAX)

struct acc_state {
	int32_t offset;
	uint32_t mask;
};
#define _ACC_STATE(x,y) \
	(struct acc_state){ .offset = (x), .mask = (y) }
#define _ACC_STATE_OFFSET(x) \
	_ACC_STATE(x,ARG_MASK_MAX)
#define _ACC_STATE_UNDEF \
	_ACC_STATE_OFFSET(-1)
#define _ACC_CMP_EQ(x,y) \
	((x).offset == (y).offset && (x).mask == (y).mask)

enum bpf_jump_type {
	TGT_NONE = 0,
	TGT_K,				/* immediate "k" value */
	TGT_NXT,			/* fall through to the next block */
	TGT_IMM,			/* resolved immediate value */
	TGT_PTR_DB,			/* pointer to part of the filter db */
	TGT_PTR_BLK,			/* pointer to an instruction block */
	TGT_PTR_HSH,			/* pointer to a block hash table */
};

struct bpf_jump {
	union {
		uint8_t imm_j;
		uint32_t imm_k;
		uint64_t hash;
		struct db_arg_chain_tree *db;
		struct bpf_blk *blk;
		unsigned int nxt;
	} tgt;
	enum bpf_jump_type type;
};
#define _BPF_OP(a,x) \
	(_htot16(a,x))
#define _BPF_JMP_NO \
	((struct bpf_jump) { .type = TGT_NONE })
#define _BPF_JMP_NXT(x) \
	((struct bpf_jump) { .type = TGT_NXT, .tgt = { .nxt = (x) } })
#define _BPF_JMP_IMM(x) \
	((struct bpf_jump) { .type = TGT_IMM, .tgt = { .imm_j = (x) } })
#define _BPF_JMP_DB(x) \
	((struct bpf_jump) { .type = TGT_PTR_DB, .tgt = { .db = (x) } })
#define _BPF_JMP_BLK(x) \
	((struct bpf_jump) { .type = TGT_PTR_BLK, .tgt = { .blk = (x) } })
#define _BPF_JMP_HSH(x) \
	((struct bpf_jump) { .type = TGT_PTR_HSH, .tgt = { .hash = (x) } })
#define _BPF_K(a,x) \
	((struct bpf_jump) { .type = TGT_K, .tgt = { .imm_k = _htot32(a,x) } })
#define _BPF_JMP_MAX			255
#define _BPF_JMP_MAX_RET		255

struct bpf_instr {
	uint16_t op;
	struct bpf_jump jt;
	struct bpf_jump jf;
	struct bpf_jump k;
};
#define _BPF_OFFSET_SYSCALL		(offsetof(struct seccomp_data, nr))
#define _BPF_SYSCALL(a)			_BPF_K(a,_BPF_OFFSET_SYSCALL)
#define _BPF_OFFSET_ARCH		(offsetof(struct seccomp_data, arch))
#define _BPF_ARCH(a)			_BPF_K(a,_BPF_OFFSET_ARCH)
```

`AINC_BLK` 为 2、`AINC_PROG` 为 64，是指令块与程序的扩容步长；`SYSCALLS_PER_NODE` 为 4，是二叉树每个节点承载的系统调用数；`BTREE_HSH_INVALID` 与 `BTREE_SYSCALL_INVALID` 是二叉树的无效哨兵。`struct acc_state` 用 `offset` 与 `mask` 描述 BPF 累加器当前装载的是哪个字段以及施加了哪个掩码，`_ACC_STATE_UNDEF` 用 `offset = -1` 表示未知。`enum bpf_jump_type` 给出六种跳转目标：立即数、下一块、已解析立即数、指向规则库节点、指向指令块、指向哈希表。`_BPF_JMP_MAX` 与 `_BPF_JMP_MAX_RET` 都是 255，对应 `jt`/`jf` 的 8 位宽度。`_BPF_OFFSET_SYSCALL` 与 `_BPF_OFFSET_ARCH` 分别取 `struct seccomp_data` 的 `nr` 与 `arch` 偏移。

### 3. 指令块、哈希桶与生成器状态

原文件 `src/gen_bpf.c` L118-176：
```c
struct bpf_blk {
	/* bpf instructions */
	struct bpf_instr *blks;
	unsigned int blk_cnt;
	unsigned int blk_alloc;

	/* accumulator state */
	struct acc_state acc_start;
	struct acc_state acc_end;

	/* priority - higher is better */
	unsigned int priority;

	/* status flags */
	bool flag_hash;			/* added to the hash table */
	bool flag_dup;			/* duplicate block and in use */
	bool flag_unique;		/* ->blks is unique to this block */

	/* original db_arg_chain_tree node */
	const struct db_arg_chain_tree *node;

	/* used during block assembly */
	uint64_t hash;
	struct bpf_blk *hash_nxt;
	struct bpf_blk *prev, *next;
	struct bpf_blk *lvl_prv, *lvl_nxt;
};
#define _BLK_MSZE(x) \
	((x)->blk_cnt * sizeof(*((x)->blks)))

struct bpf_hash_bkt {
	struct bpf_blk *blk;
	struct bpf_hash_bkt *next;
	unsigned int found;
};

#define _BPF_HASH_BITS			8
#define _BPF_HASH_SIZE			(1 << _BPF_HASH_BITS)
#define _BPF_HASH_MASK			(_BPF_HASH_BITS - 1)
struct bpf_state {
	/* block hash table */
	struct bpf_hash_bkt *htbl[_BPF_HASH_SIZE];

	/* filter attributes */
	const struct db_filter_attr *attr;
	/* bad arch action */
	uint64_t bad_arch_hsh;
	/* default action */
	uint64_t def_hsh;

	/* bpf program */
	struct bpf_program *bpf;

	/* WARNING - the following variables are temporary use only */
	const struct arch_def *arch;
	struct bpf_blk *b_head;
	struct bpf_blk *b_tail;
	struct bpf_blk *b_new;
};
```

`struct bpf_blk` 保存指令数组、已用与已分配条数、起止累加器状态、优先级、三个状态标志（是否已入哈希表、是否为重复块、指令数组是否独占）、原始规则库节点指针，以及装配阶段使用的哈希值与三组链表指针。`struct bpf_hash_bkt` 是哈希桶，`found` 字段用于标记该桶是否已在链表中出现过，这在 `_gen_bpf_acc_cond_reload` 中决定重载块是否需要真正插入。`_BPF_HASH_BITS` 为 8，即哈希表有 256 个桶，`_BPF_HASH_MASK` 是桶索引掩码。`struct bpf_state` 汇总哈希表、过滤器属性、坏架构与默认动作的哈希、最终程序指针以及装配期的临时指针。

## 二、指令块追加、哈希去重与动作块

### 4. _bpf_append_blk 的溢出检查与失败清空

原文件 `src/gen_bpf.c` L426-501：
```c
static int _bpf_append_blk(struct bpf_program *prg, const struct bpf_blk *blk)
{
	int rc;
	bpf_instr_raw *i_new;
	bpf_instr_raw *i_iter;
	unsigned int old_cnt = prg->blk_cnt;
	unsigned int iter;
	size_t old_size, new_size;

	/* check for overflow of the blocks in use count */
	if ((unsigned int)prg->blk_cnt + blk->blk_cnt > UINT16_MAX) {
		rc = -E2BIG;
		goto bpf_append_blk_failure;
	}

	/* (re)allocate the program memory */
	old_size = BPF_PGM_SIZE(prg);
	prg->blk_cnt += blk->blk_cnt;
	new_size = BPF_PGM_SIZE(prg);
	i_new = zrealloc(prg->blks, old_size, new_size);
	if (i_new == NULL) {
		rc = -ENOMEM;
		goto bpf_append_blk_failure;
	}
	prg->blks = i_new;

	/* transfer and translate the blocks to raw instructions */
	for (iter = 0; iter < blk->blk_cnt; iter++) {
		i_iter = &(prg->blks[old_cnt + iter]);

		i_iter->code = blk->blks[iter].op;
		switch (blk->blks[iter].jt.type) {
		case TGT_NONE:
			i_iter->jt = 0;
			break;
		case TGT_IMM:
			/* jump to the value specified */
			i_iter->jt = blk->blks[iter].jt.tgt.imm_j;
			break;
		default:
			/* fatal error - we should never get here */
			rc = -EFAULT;
			goto bpf_append_blk_failure;
		}
		switch (blk->blks[iter].jf.type) {
		case TGT_NONE:
			i_iter->jf = 0;
			break;
		case TGT_IMM:
			/* jump to the value specified */
			i_iter->jf = blk->blks[iter].jf.tgt.imm_j;
			break;
		default:
			/* fatal error - we should never get here */
			rc = -EFAULT;
			goto bpf_append_blk_failure;
		}
		switch (blk->blks[iter].k.type) {
		case TGT_K:
			i_iter->k = blk->blks[iter].k.tgt.imm_k;
			break;
		default:
			/* fatal error - we should never get here */
			rc = -EFAULT;
			goto bpf_append_blk_failure;
		}
	}

	return prg->blk_cnt;

bpf_append_blk_failure:
	prg->blk_cnt = 0;
	free(prg->blks);
	prg->blks = NULL;
	return rc;
}
```

函数先检查 `prg->blk_cnt + blk->blk_cnt > UINT16_MAX`，命中则返回 `-E2BIG`；随后 `zrealloc` 扩容并逐条把内部指令翻译成原始指令：`code` 直接取 `op`，`jt`/`jf` 只接受 `TGT_NONE` 与 `TGT_IMM`，其余类型返回 `-EFAULT`；`k` 只接受 `TGT_K`，其余同样返回 `-EFAULT`。这是生成器中唯一把抽象跳转落成 8 字节原始指令的地方，也解释了为什么 `_gen_bpf_build_bpf` 必须在最后阶段把所有 `TGT_PTR_HSH` 与 `TGT_NXT` 全部解析完。失败路径把 `blk_cnt` 置 0、释放并置空 `blks`，即整个程序被作废。

### 5. _hsh_add_bkt 的三段哈希与重复块去重

原文件 `src/gen_bpf.c` L564-614：
```c
static int _hsh_add_bkt(struct bpf_state *state, struct bpf_blk **blk_p,
			struct bpf_hash_bkt **bkt_p,
			unsigned int found)
{
	uint64_t h_val, h_val_tmp[3];
	struct bpf_hash_bkt *h_new, *h_iter, *h_prev = NULL;
	struct bpf_blk *blk = *blk_p;
	struct bpf_blk *b_iter;

	if (blk->flag_hash)
		return 0;

	h_new = zmalloc(sizeof(*h_new));
	if (h_new == NULL)
		return -ENOMEM;

	/* generate the hash */
	h_val_tmp[0] = hash(blk->blks, _BLK_MSZE(blk));
	h_val_tmp[1] = hash(&blk->acc_start, sizeof(blk->acc_start));
	h_val_tmp[2] = hash(&blk->acc_end, sizeof(blk->acc_end));
	h_val = hash(h_val_tmp, sizeof(h_val_tmp));
	blk->hash = h_val;
	blk->flag_hash = true;
	blk->node = NULL;
	h_new->blk = blk;
	h_new->found = (found ? 1 : 0);

	/* insert the block into the hash table */
hsh_add_restart:
	h_iter = state->htbl[h_val & _BPF_HASH_MASK];
	if (h_iter != NULL) {
		do {
			if ((h_iter->blk->hash == h_val) &&
			    (_BLK_MSZE(h_iter->blk) == _BLK_MSZE(blk)) &&
			    (memcmp(h_iter->blk->blks, blk->blks,
				    _BLK_MSZE(blk)) == 0) &&
			    _ACC_CMP_EQ(h_iter->blk->acc_start,
					blk->acc_start) &&
			    _ACC_CMP_EQ(h_iter->blk->acc_end,
					blk->acc_end)) {
				/* duplicate block */
				free(h_new);

				/* store the duplicate block */
				b_iter = h_iter->blk;
				while (b_iter->hash_nxt != NULL)
					b_iter = b_iter->hash_nxt;
				b_iter->hash_nxt = blk;

				/* in some cases we want to return the
				 * duplicate block */
```

哈希值由三部分再哈希得到：指令数组内容、起始累加器状态、结束累加器状态。这意味着两条指令完全相同但累加器状态不同的块不会被判为重复，而 2.6.1 变更日志中登记的哈希结构别名未定义行为修复也落在这一层。插入时先按 `h_val & _BPF_HASH_MASK` 定位桶，再逐个比较哈希值、指令字节长度、`memcmp` 结果与起止累加器状态，全部相等才判定为重复块；重复时释放新桶，把新块挂到既有块的 `hash_nxt` 链尾，并按 `found` 参数决定是否复用。

### 6. 动作指令块与动作块入表

原文件 `src/gen_bpf.c` L791-824：
```c
static struct bpf_blk *_gen_bpf_action(struct bpf_state *state,
				       struct bpf_blk *blk, uint32_t action)
{
	struct bpf_instr instr;

	_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_RET),
		   _BPF_JMP_NO, _BPF_JMP_NO, _BPF_K(state->arch, action));
	return _blk_append(state, blk, &instr);
}

/**
 * Generate a BPF action instruction and insert it into the hash table
 * @param state the BPF state
 * @param action the desired action
 *
 * Generate a BPF action instruction and insert it into the hash table.
 * Returns a pointer to the instruction block on success, NULL on failure.
 *
 */
static struct bpf_blk *_gen_bpf_action_hsh(struct bpf_state *state,
					   uint32_t action)
{
	struct bpf_blk *blk;

	blk = _gen_bpf_action(state, NULL, action);
	if (blk == NULL)
		return NULL;
	if (_hsh_add(state, &blk, 0) < 0) {
		_blk_free(state, blk);
		return NULL;
	}

	return blk;
}
```

`_gen_bpf_action` 生成单条 `BPF_RET` 指令，其 `k` 字段就是动作值本身，`jt` 与 `jf` 均为 `TGT_NONE`。`_gen_bpf_action_hsh` 在此基础上调用 `_hsh_add(state, &blk, 0)` 把动作块放进哈希表，失败则释放并返回 `NULL`。所有相同的动作值在整份程序中只保留一份指令块，后续通过 `TGT_PTR_HSH` 引用，这就是默认动作与坏架构动作在 `bpf_state` 中只记录哈希值的原因。

## 三、单节点指令生成与累加器状态

### 7. _gen_bpf_node 的累加器重载、掩码与比较指令

原文件 `src/gen_bpf.c` L836-951：
```c
static struct bpf_blk *_gen_bpf_node(struct bpf_state *state,
				     const struct db_arg_chain_tree *node,
				     struct acc_state *a_state)
{
	int32_t acc_offset;
	uint32_t acc_mask;
	uint64_t act_t_hash = 0, act_f_hash = 0;
	struct bpf_blk *blk, *b_act;
	struct bpf_instr instr;

	blk = _blk_alloc();
	if (blk == NULL)
		return NULL;
	blk->acc_start = *a_state;

	/* generate the action blocks */
	if (node->act_t_flg) {
		b_act = _gen_bpf_action_hsh(state, node->act_t);
		if (b_act == NULL)
			goto node_failure;
		act_t_hash = b_act->hash;
	}
	if (node->act_f_flg) {
		b_act = _gen_bpf_action_hsh(state, node->act_f);
		if (b_act == NULL)
			goto node_failure;
		act_f_hash = b_act->hash;
	}

	/* check the accumulator state */
	acc_offset = node->arg_offset;
	acc_mask = node->mask;
	if (acc_offset < 0)
		goto node_failure;
	if ((acc_offset != a_state->offset) ||
	    ((acc_mask & a_state->mask) != acc_mask)) {
		/* reload the accumulator */
		a_state->offset = acc_offset;
		a_state->mask = ARG_MASK_MAX;
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_LD + BPF_ABS),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_K(state->arch, acc_offset));
		blk = _blk_append(state, blk, &instr);
		if (blk == NULL)
			goto node_failure;
		/* we're not dependent on the accumulator anymore */
		blk->acc_start = _ACC_STATE_UNDEF;
	}
	if (acc_mask != a_state->mask) {
		/* apply the bitmask */
		a_state->mask = acc_mask;
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_ALU + BPF_AND),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_K(state->arch, acc_mask));
		blk = _blk_append(state, blk, &instr);
		if (blk == NULL)
			goto node_failure;
	}

	/* set the accumulator state at the end of the block */
	/* NOTE: the accumulator end state is very critical when we are
	 *       assembling the final state; we assume that however we leave
	 *       this instruction block the accumulator state is represented
	 *       by blk->acc_end, it must be kept correct */
	blk->acc_end = *a_state;

	/* check the accumulator against the datum */
	switch (node->op) {
	case SCMP_CMP_MASKED_EQ:
	case SCMP_CMP_EQ:
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_JMP + BPF_JEQ),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_K(state->arch, node->datum));
		break;
	case SCMP_CMP_GT:
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_JMP + BPF_JGT),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_K(state->arch, node->datum));
		break;
	case SCMP_CMP_GE:
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_JMP + BPF_JGE),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_K(state->arch, node->datum));
		break;
	case SCMP_CMP_NE:
	case SCMP_CMP_LT:
	case SCMP_CMP_LE:
	default:
		/* fatal error, we should never get here */
		goto node_failure;
	}

	/* fixup the jump targets */
	if (node->nxt_t != NULL)
		instr.jt = _BPF_JMP_DB(node->nxt_t);
	else if (node->act_t_flg)
		instr.jt = _BPF_JMP_HSH(act_t_hash);
	else
		instr.jt = _BPF_JMP_NXT(0);
	if (node->nxt_f != NULL)
		instr.jf = _BPF_JMP_DB(node->nxt_f);
	else if (node->act_f_flg)
		instr.jf = _BPF_JMP_HSH(act_f_hash);
	else
		instr.jf = _BPF_JMP_NXT(0);
	blk = _blk_append(state, blk, &instr);
	if (blk == NULL)
		goto node_failure;

	blk->node = node;
	return blk;

node_failure:
	_blk_free(state, blk);
	return NULL;
}
```

函数先为节点的真假动作各生成（或复用）一个动作块并记下哈希值。随后处理累加器：若 `arg_offset` 为负直接失败；若偏移与当前状态不同，或当前掩码不能覆盖节点掩码，就插入一条 `BPF_LD + BPF_ABS` 重新装载并把起始状态置为 `_ACC_STATE_UNDEF`；若掩码不同再插入一条 `BPF_ALU + BPF_AND`。块尾状态写入 `blk->acc_end`，注释强调这个结束状态在最终装配时至关重要，必须保持正确。比较指令只生成 `BPF_JEQ`、`BPF_JGT`、`BPF_JGE` 三种，`NE`、`LT`、`LE` 会直接走 `node_failure`，因为规则库阶段已经把它们归一化。最后按 `nxt_t`/`act_t_flg`/下一块的三级顺序决定跳转目标。

## 四、系统调用排序、伪系统调用跳过与二叉树

### 8. 三种排序与 optimize 分派

原文件 `src/gen_bpf.c` L1183-1284：
```c
static void _sys_num_sort(struct db_sys_list *syscalls,
			  struct db_sys_list **s_head,
			  struct db_sys_list **s_tail)
{
	struct db_sys_list *s_iter, *s_iter_b;

	db_list_foreach(s_iter, syscalls) {
		if (*s_head != NULL) {
			s_iter_b = *s_head;
			while ((s_iter_b->pri_nxt != NULL) &&
			       (s_iter->num <= s_iter_b->num))
				s_iter_b = s_iter_b->pri_nxt;

			if (s_iter->num > s_iter_b->num) {
				s_iter->pri_prv = s_iter_b->pri_prv;
				s_iter->pri_nxt = s_iter_b;
				if (s_iter_b == *s_head) {
					(*s_head)->pri_prv = s_iter;
					*s_head = s_iter;
				} else {
					s_iter->pri_prv->pri_nxt = s_iter;
					s_iter->pri_nxt->pri_prv = s_iter;
				}
			} else {
				s_iter->pri_prv = *s_tail;
				s_iter->pri_nxt = NULL;
				s_iter->pri_prv->pri_nxt = s_iter;
				*s_tail = s_iter;
			}
		} else {
			*s_head = s_iter;
			*s_tail = s_iter;
			(*s_head)->pri_prv = NULL;
			(*s_head)->pri_nxt = NULL;
		}
	}
}

/**
 * Sort the syscalls by priority
 * @param syscalls the linked list of syscalls to be sorted
 * @param s_head the head of the linked list to be returned to the caller
 * @param s_tail the tail of the linked list to be returned to the caller
 */
static void _sys_priority_sort(struct db_sys_list *syscalls,
			       struct db_sys_list **s_head,
			       struct db_sys_list **s_tail)
{
	struct db_sys_list *s_iter, *s_iter_b;

	db_list_foreach(s_iter, syscalls) {
		if (*s_head != NULL) {
			s_iter_b = *s_head;
			while ((s_iter_b->pri_nxt != NULL) &&
			       (s_iter->priority <= s_iter_b->priority))
				s_iter_b = s_iter_b->pri_nxt;

			if (s_iter->priority > s_iter_b->priority) {
				s_iter->pri_prv = s_iter_b->pri_prv;
				s_iter->pri_nxt = s_iter_b;
				if (s_iter_b == *s_head) {
					(*s_head)->pri_prv = s_iter;
					*s_head = s_iter;
				} else {
					s_iter->pri_prv->pri_nxt = s_iter;
					s_iter->pri_nxt->pri_prv = s_iter;
				}
			} else {
				s_iter->pri_prv = *s_tail;
				s_iter->pri_nxt = NULL;
				s_iter->pri_prv->pri_nxt = s_iter;
				*s_tail = s_iter;
			}
		} else {
			*s_head = s_iter;
			*s_tail = s_iter;
			(*s_head)->pri_prv = NULL;
			(*s_head)->pri_nxt = NULL;
		}
	}
}

/**
 * Sort the syscalls
 * @param syscalls the linked list of syscalls to be sorted
 * @param s_head the head of the linked list to be returned to the caller
 * @param s_tail the tail of the linked list to be returned to the caller
 *
 * Wrapper function for sorting syscalls
 *
 */
static void _sys_sort(struct db_sys_list *syscalls,
		      struct db_sys_list **s_head,
		      struct db_sys_list **s_tail,
		      uint32_t optimize)
{
	if (optimize != 2)
		_sys_priority_sort(syscalls, s_head, s_tail);
	else
		/* sort by number for the binary tree */
		_sys_num_sort(syscalls, s_head, s_tail);
}
```

`_sys_num_sort` 按系统调用号升序插入，`_sys_priority_sort` 按优先级升序插入，两者都用 `pri_prv`/`pri_nxt` 这组临时指针在原有链表之外另建一条排序链表，插入时从表头开始找第一个不小于当前值的位置，找不到就追加到表尾。`_sys_sort` 是分派函数：`optimize != 2` 时按优先级排序，否则按号排序供二叉树使用。这与手册页 `doc/man/man3/seccomp_attr_set.3` L113-115 所说二叉树模式下忽略 `seccomp_syscall_priority` 完全对应。

### 9. _skip_syscall 的伪系统调用过滤

原文件 `src/gen_bpf.c` L1322-1336：
```c
static inline bool _skip_syscall(struct bpf_state *state,
				 struct db_sys_list *syscall)
{
	if (!syscall->valid)
		return true;

	/* pseudo-syscalls should not be added to the filter unless explicitly
	 * requested via SCMP_FLTATR_API_TSKIP
	 */
	if (((int)syscall->num < 0) &&
	    (state->attr->api_tskip == 0 || syscall->num != -1))
		return true;

	return false;
}
```

只有两个条件会让系统调用被跳过：`valid` 为假（幻影条目），或系统调用号为负且不满足「`api_tskip` 非零且号恰为 -1」。注释明确伪系统调用不应进入过滤器，除非通过 `SCMP_FLTATR_API_TSKIP` 显式要求。这一逻辑与 PFC 生成器的行为不同：`src/gen_pfc.c` L419-422 只检查 `valid`，因此 PFC 导出可能包含伪系统调用条目，这是一个只登记不裁定的实现差异。

### 10. 二叉树层数计算与初始化

原文件 `src/gen_bpf.c` L1363-1417：
```c
static int _get_bintree_levels(unsigned int syscall_cnt)
{
	unsigned int i = 2, max_level = SYSCALLS_PER_NODE * 2;

	if (syscall_cnt == 0)
		return 0;

	while (max_level < syscall_cnt) {
		max_level <<= 1;
		i++;
	}

	return i;
}

/**
 * Initialize the binary tree
 * @param bintree_hashes Array of hashes that store binary tree jump dests
 * @param bintree_syscalls Array of syscalls for the binary tree "if > " logic
 * @param bintree_levels Number of levels in the binary tree
 * @param syscall_cnt Number of syscalls in this filter
 * @param empty_cnt Number of empty slots needed to balance the tree
 *
 */
static int _gen_bpf_init_bintree(uint64_t **bintree_hashes,
				 unsigned int **bintree_syscalls,
				 unsigned int *bintree_levels,
				 unsigned int syscall_cnt,
				 unsigned int *empty_cnt)
{
	int i;

	*bintree_levels = _get_bintree_levels(syscall_cnt);

	if (*bintree_levels > 0) {
		*empty_cnt = ((unsigned int)(SYSCALLS_PER_NODE * 2) <<
			      ((*bintree_levels) - 1)) - syscall_cnt;
		*bintree_hashes = zmalloc(sizeof(uint64_t) *
					  (*bintree_levels));
		if (*bintree_hashes == NULL)
			return -ENOMEM;

		*bintree_syscalls = zmalloc(sizeof(unsigned int) *
					    (*bintree_levels));
		if (*bintree_syscalls == NULL)
			return -ENOMEM;

		for (i = 0; i < *bintree_levels; i++) {
			(*bintree_syscalls)[i] = BTREE_SYSCALL_INVALID;
			(*bintree_hashes)[i] = BTREE_HSH_INVALID;
		}
	}

	return 0;
}
```

`_get_bintree_levels` 从 `i = 2`、`max_level = SYSCALLS_PER_NODE * 2` 起，不断左移直到不小于系统调用数；系统调用数为 0 时返回 0。`_gen_bpf_init_bintree` 用层数算出需要补齐的空槽数 `empty_cnt`，并分配两个长度为层数的数组，分别存放跳转目标哈希与「大于」判定用的系统调用号，初始化为 `BTREE_HSH_INVALID` 与 `BTREE_SYSCALL_INVALID`。两个 `zmalloc` 任一失败都返回 `-ENOMEM`，此时调用方需要释放已分配的部分。

### 11. _gen_bpf_bintree 的层内 if-else 生成

原文件 `src/gen_bpf.c` L1433-1490：
```c
static int _gen_bpf_bintree(struct bpf_state *state, uint64_t *bintree_hashes,
			    unsigned int *bintree_syscalls,
			    unsigned int bintree_levels,
			    unsigned int total_cnt, unsigned int cur_syscall,
			    unsigned int *blks_added)
{
	struct bpf_blk *b_bintree = NULL;
	struct bpf_instr instr;
	unsigned int level;
	int rc = 0, i, j;

	for (i = bintree_levels - 1; i >= 0; i--) {
		level = SYSCALLS_PER_NODE << i;

		if ((total_cnt % level) == 0) {
			/* save the "if greater than" syscall num */
			bintree_syscalls[i] = cur_syscall;
			/* save the hash for the jf case */
			bintree_hashes[i] = state->b_new->hash;

			for (j = 0; j < i; j++) {
				if (bintree_syscalls[j] == BTREE_SYSCALL_INVALID ||
				    bintree_hashes[j] == BTREE_HSH_INVALID)
					/* we are near the end of the binary
					 * tree and the jump-to location is
					 * not valid.  skip this if-else
					 */
					continue;

				_BPF_INSTR(instr,
					   _BPF_OP(state->arch, BPF_JMP + BPF_JGT),
					   _BPF_JMP_NO,
					   _BPF_JMP_NO,
					   _BPF_K(state->arch, bintree_syscalls[j]));
				instr.jt = _BPF_JMP_HSH(b_bintree == NULL ?
							state->b_new->hash : b_bintree->hash);
				instr.jf = _BPF_JMP_HSH(bintree_hashes[j]);
				(*blks_added)++;

				rc = _gen_bpf_insert(state, &instr,
						     &b_bintree, &state->b_head, NULL);
				if (rc < 0)
					goto out;
			}

			if (b_bintree != NULL)
				/* this is the last if in this "block".
				 * save it off so the next binary tree
				 * if can "else" to it.
				 */
				bintree_hashes[j] = b_bintree->hash;
			break;
		}
	}

out:
	return rc;
}
```

函数从最深层往最浅层遍历，每层的跨度是 `SYSCALLS_PER_NODE << i`。当累计系统调用数恰好是某层跨度的整数倍时，记录该层的「大于」系统调用号与假分支哈希，然后为更浅的每一层补一条 `BPF_JMP + BPF_JGT` 指令：真分支指向当前块或二叉树块，假分支指向该层保存的哈希。若某层的号或哈希仍是无效哨兵，说明已经接近树尾、跳转目标不存在，就跳过该层。内层循环结束后，若二叉树块非空，会把它的哈希回写到 `bintree_hashes[j]` 供后续层作为 else 目标。

## 五、单个与批量系统调用指令块

### 12. _gen_bpf_syscall 的累加器约定与 JEQ 分发

原文件 `src/gen_bpf.c` L1506-1568：
```c
static struct bpf_blk *_gen_bpf_syscall(struct bpf_state *state,
					const struct db_sys_list *sys,
					uint64_t nxt_hash,
					bool acc_reset)
{
	int rc;
	struct bpf_instr instr;
	struct bpf_blk *blk_c, *blk_s;
	struct bpf_jump def_jump;
	struct acc_state a_state;

	/* we do the memset before the assignment to keep valgrind happy */
	memset(&def_jump, 0, sizeof(def_jump));
	def_jump = _BPF_JMP_HSH(state->def_hsh);

	blk_s = _blk_alloc();
	if (blk_s == NULL)
		return NULL;

	/* setup the accumulator state */
	if (acc_reset) {
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_LD + BPF_ABS),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_SYSCALL(state->arch));
		blk_s = _blk_append(state, blk_s, &instr);
		if (blk_s == NULL)
			return NULL;
		/* we've loaded the syscall ourselves */
		a_state = _ACC_STATE_OFFSET(_BPF_OFFSET_SYSCALL);
		blk_s->acc_start = _ACC_STATE_UNDEF;
		blk_s->acc_end = _ACC_STATE_OFFSET(_BPF_OFFSET_SYSCALL);
	} else {
		/* we rely on someone else to load the syscall */
		a_state = _ACC_STATE_UNDEF;
		blk_s->acc_start = _ACC_STATE_OFFSET(_BPF_OFFSET_SYSCALL);
		blk_s->acc_end = _ACC_STATE_OFFSET(_BPF_OFFSET_SYSCALL);
	}

	/* generate the argument chains */
	blk_c = _gen_bpf_chain(state, sys, sys->chains, &def_jump, &a_state);
	if (blk_c == NULL) {
		_blk_free(state, blk_s);
		return NULL;
	}

	/* syscall check */
	_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_JMP + BPF_JEQ),
		   _BPF_JMP_HSH(blk_c->hash), _BPF_JMP_HSH(nxt_hash),
		   _BPF_K(state->arch, sys->num));
	blk_s = _blk_append(state, blk_s, &instr);
	if (blk_s == NULL)
		return NULL;
	blk_s->priority = sys->priority;

	/* add to the hash table */
	rc = _hsh_add(state, &blk_s, 1);
	if (rc < 0) {
		_blk_free(state, blk_s);
		return NULL;
	}

	return blk_s;
}
```

函数用 `acc_reset` 参数决定是否自己装载系统调用号：为真时插入 `BPF_LD + BPF_ABS` 装载 `_BPF_OFFSET_SYSCALL`，起始状态置 `_ACC_STATE_UNDEF`、结束状态置系统调用偏移；为假时假定别人已经装载，起始与结束状态都写成系统调用偏移。随后生成参数链块，再追加一条 `BPF_JMP + BPF_JEQ`：真分支指向参数链块的哈希，假分支指向 `nxt_hash`。块的 `priority` 取自 `sys->priority`，最后以 `found = 1` 入哈希表。2.6.2 的变更日志登记过生成 BPF 时未先加载系统调用号即比较的修复，与这里的累加器约定直接相关。

### 13. _gen_bpf_syscalls 的批量装配与 acc_reset 决策

原文件 `src/gen_bpf.c` L1577-1680：
```c
static int _gen_bpf_syscalls(struct bpf_state *state,
			     const struct db_filter *db,
			     const struct db_filter *db_secondary,
			     unsigned int *blks_added, uint32_t optimize,
			     unsigned int *bintree_levels)
{
	struct db_sys_list *s_head = NULL, *s_tail = NULL, *s_iter;
	unsigned int syscall_cnt, max_cnt, empty_cnt = 0;
	uint64_t *bintree_hashes = NULL, nxt_hsh;
	unsigned int *bintree_syscalls = NULL;
	bool acc_reset;
	int rc = 0;

	state->arch = db->arch;
	state->b_head = NULL;
	state->b_tail = NULL;
	state->b_new = NULL;

	*blks_added = 0;

	/* sort the syscall list */
	_sys_sort(db->syscalls, &s_head, &s_tail, optimize);
	if (db_secondary != NULL)
		_sys_sort(db_secondary->syscalls, &s_head, &s_tail, optimize);

	max_cnt = _get_syscall_cnt(state, s_tail);
	if (optimize == 2) {
		rc = _gen_bpf_init_bintree(&bintree_hashes, &bintree_syscalls,
					   bintree_levels, max_cnt, &empty_cnt);
		if (rc < 0)
			goto out;
	}

	if ((state->arch->token == SCMP_ARCH_X86_64 ||
	     state->arch->token == SCMP_ARCH_X32) && (db_secondary == NULL))
		acc_reset = false;
	else
		acc_reset = true;

	if (*bintree_levels > 0)
		/* The accumulator is reset when the first bintree "if" is
		 * generated.
		 */
		acc_reset = false;

	syscall_cnt = 0;

	/* create the syscall filters and add them to block list group */
	for (s_iter = s_tail; s_iter != NULL; s_iter = s_iter->pri_prv) {
		if (_skip_syscall(state, s_iter))
			continue;

		if (*bintree_levels > 0 &&
		    ((syscall_cnt + empty_cnt) % SYSCALLS_PER_NODE) == 0)
			/* This is the last syscall in the node.  go to the
			 * default hash */
			nxt_hsh = state->def_hsh;
		else
			nxt_hsh = state->b_head == NULL ?
				  state->def_hsh : state->b_head->hash;

		/* build the syscall filter */
		state->b_new = _gen_bpf_syscall(state, s_iter, nxt_hsh,
						(syscall_cnt == (max_cnt - 1) ?
						 acc_reset : false));
		if (state->b_new == NULL)
			goto out;

		/* add the filter to the list head */
		state->b_new->prev = NULL;
		state->b_new->next = state->b_head;
		if (state->b_tail != NULL) {
			state->b_head->prev = state->b_new;
			state->b_head = state->b_new;
		} else {
			state->b_head = state->b_new;
			state->b_tail = state->b_head;
		}

		if (state->b_tail->next != NULL)
			state->b_tail = state->b_tail->next;
		(*blks_added)++;
		syscall_cnt++;

		/* build the binary tree if and else logic */
		if (*bintree_levels > 0) {
			rc = _gen_bpf_bintree(state, bintree_hashes,
					      bintree_syscalls,
					      *bintree_levels,
					      syscall_cnt + empty_cnt,
					      s_iter->num, blks_added);
			if (rc < 0)
				goto out;
		}
	}

out:
	if (bintree_hashes != NULL)
		free(bintree_hashes);
	if (bintree_syscalls != NULL)
		free(bintree_syscalls);

	return rc;
}
```

函数先按 `optimize` 排序，若存在次级数据库也一并排序，再统计系统调用数；`optimize == 2` 时初始化二叉树。`acc_reset` 的决策有三层：架构是 x86_64 或 x32 且没有次级数据库时为 `false`；否则为 `true`；一旦二叉树层数大于 0 又强制为 `false`，注释说明累加器会在第一个二叉树 if 处被重置。循环从排序链表尾部向前遍历，跳过被 `_skip_syscall` 过滤的条目，只有当处理到最后一个系统调用时才可能传入 `acc_reset`。二叉树模式下每满 `SYSCALLS_PER_NODE` 个系统调用就把下一跳指向默认动作哈希。

## 六、架构过滤与 x32/x86_64 ABI 判定

### 14. _gen_bpf_arch 的二叉树前置装载与 ABI 过滤

原文件 `src/gen_bpf.c` L1694-1818：
```c
static struct bpf_blk *_gen_bpf_arch(struct bpf_state *state,
				     const struct db_filter *db,
				     const struct db_filter *db_secondary,
				     uint32_t optimize)
{
	int rc;
	unsigned int blk_cnt = 0, blks_added = 0, bintree_levels = 0;
	struct bpf_instr instr;
	struct bpf_blk *b_iter, *b_bintree;

	state->arch = db->arch;

	/* create the syscall filters and add them to block list group */
	rc = _gen_bpf_syscalls(state, db, db_secondary, &blks_added, optimize,
			       &bintree_levels);
	if (rc < 0)
		goto arch_failure;
	blk_cnt += blks_added;

	if (bintree_levels > 0) {
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_LD + BPF_ABS),
			   _BPF_JMP_NO, _BPF_JMP_NO,
			   _BPF_SYSCALL(state->arch));
		blk_cnt++;

		rc = _gen_bpf_insert(state, &instr, &b_bintree,
				     &state->b_head, NULL);
		if (rc < 0)
			goto arch_failure;
		b_bintree->acc_start = _ACC_STATE_UNDEF;
		b_bintree->acc_end = _ACC_STATE_OFFSET(_BPF_OFFSET_SYSCALL);
	}

	/* additional ABI filtering */
	if ((state->arch->token == SCMP_ARCH_X86_64 ||
	     state->arch->token == SCMP_ARCH_X32) && (db_secondary == NULL)) {
		_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_LD + BPF_ABS),
			   _BPF_JMP_NO, _BPF_JMP_NO, _BPF_SYSCALL(state->arch));
		state->b_new = _blk_append(state, NULL, &instr);
		if (state->b_new == NULL)
			goto arch_failure;
		state->b_new->acc_end = _ACC_STATE_OFFSET(_BPF_OFFSET_SYSCALL);
		if (state->arch->token == SCMP_ARCH_X86_64) {
			/* filter out x32 */
			_BPF_INSTR(instr,
				   _BPF_OP(state->arch, BPF_JMP + BPF_JGE),
				   _BPF_JMP_NO,
				   _BPF_JMP_NO,
				   _BPF_K(state->arch, X32_SYSCALL_BIT));
			if (state->b_head != NULL)
				instr.jf = _BPF_JMP_HSH(state->b_head->hash);
			else
				instr.jf = _BPF_JMP_HSH(state->def_hsh);
			state->b_new = _blk_append(state, state->b_new, &instr);
			if (state->b_new == NULL)
				goto arch_failure;
			/* NOTE: starting with Linux v4.8 the seccomp filters
			 *	 are processed both when the syscall is
			 *	 initially executed as well as after any
			 *	 tracing processes finish so we need to make
			 *	 sure we don't trap the -1 syscall which
			 *	 tracers can use to skip the syscall, see
			 *	 seccomp(2) for more information */
			_BPF_INSTR(instr,
				   _BPF_OP(state->arch, BPF_JMP + BPF_JEQ),
				   _BPF_JMP_NO,
				   _BPF_JMP_HSH(state->bad_arch_hsh),
				   _BPF_K(state->arch, -1));
			if (state->b_head != NULL)
				instr.jt = _BPF_JMP_HSH(state->b_head->hash);
			else
				instr.jt = _BPF_JMP_HSH(state->def_hsh);
			blk_cnt++;
		} else if (state->arch->token == SCMP_ARCH_X32) {
			/* filter out x86_64 */
			_BPF_INSTR(instr,
				   _BPF_OP(state->arch, BPF_JMP + BPF_JGE),
				   _BPF_JMP_NO,
				   _BPF_JMP_HSH(state->bad_arch_hsh),
				   _BPF_K(state->arch, X32_SYSCALL_BIT));
			if (state->b_head != NULL)
				instr.jt = _BPF_JMP_HSH(state->b_head->hash);
			else
				instr.jt = _BPF_JMP_HSH(state->def_hsh);
			blk_cnt++;
		} else
			/* we should never get here */
			goto arch_failure;

		rc = _gen_bpf_insert(state, &instr, &state->b_new,
				     &state->b_head, state->b_new);
		if (rc < 0)
			goto arch_failure;
	}

	/* do the ABI/architecture check */
	_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_JMP + BPF_JEQ),
		   _BPF_JMP_NO, _BPF_JMP_NXT(blk_cnt++),
		   _BPF_K(state->arch, state->arch->token_bpf));
	if (state->b_head != NULL)
		instr.jt = _BPF_JMP_HSH(state->b_head->hash);
	else
		instr.jt = _BPF_JMP_HSH(state->def_hsh);

	rc = _gen_bpf_insert(state, &instr, &state->b_new, &state->b_head,
			     NULL);
	if (rc < 0)
		goto arch_failure;

	state->arch = NULL;
	return state->b_head;

arch_failure:
	/* NOTE: we do the cleanup here and not just return an error as all of
	 * the instruction blocks may not be added to the hash table when we
	 * hit an error */
	state->arch = NULL;
	b_iter = state->b_head;
	while (b_iter != NULL) {
		state->b_new = b_iter->next;
		_blk_free(state, b_iter);
		b_iter = state->b_new;
	}
	return NULL;
}
```

函数先批量生成系统调用块。二叉树模式下会在最前面补一条装载系统调用号的指令，并把该块的起止累加器状态设为未定义与系统调用偏移。随后是 ABI 过滤：仅当架构是 x86_64 或 x32 且没有次级数据库时执行。x86_64 分支先插入 `BPF_JMP + BPF_JGE` 与 `X32_SYSCALL_BIT` 比较以过滤 x32 调用，再插入一条与 `-1` 比较的 `BPF_JMP + BPF_JEQ`，注释说明自 Linux v4.8 起过滤器会在系统调用初始执行时与跟踪进程结束后各跑一次，因此不能误捕跟踪程序用来跳过系统调用的 `-1`。x32 分支只做反向过滤。最后是架构 token 比较，用的是 `state->arch->token_bpf` 而非 `token`。

## 七、跳转距离、长跳与累加器重载

### 15. _gen_bpf_build_jmp_ret 的返回指令复用与插入

原文件 `src/gen_bpf.c` L1854-1906：
```c
static int _gen_bpf_build_jmp_ret(struct bpf_state *state,
				  struct bpf_blk *blk, unsigned int offset,
				  struct bpf_blk *blk_ret)
{
	unsigned int j_len;
	uint64_t tgt_hash = blk_ret->hash;
	struct bpf_blk *b_jmp, *b_new;

	/* calculate the jump distance */
	j_len = blk->blk_cnt - (offset + 1);
	b_jmp = blk->next;
	while (b_jmp != NULL && b_jmp != blk_ret && j_len < _BPF_JMP_MAX_RET) {
		j_len += b_jmp->blk_cnt;
		b_jmp = b_jmp->next;
	}
	if (b_jmp == NULL)
		return -EFAULT;
	if (j_len <= _BPF_JMP_MAX_RET && b_jmp == blk_ret)
		return 0;

	/* we need a closer return instruction, see if one already exists */
	j_len = blk->blk_cnt - (offset + 1);
	b_jmp = blk->next;
	while (b_jmp != NULL && b_jmp->hash != tgt_hash &&
	       j_len < _BPF_JMP_MAX_RET) {
		j_len += b_jmp->blk_cnt;
		b_jmp = b_jmp->next;
	}
	if (b_jmp == NULL)
		return -EFAULT;
	if (j_len <= _BPF_JMP_MAX_RET && b_jmp->hash == tgt_hash)
		return 0;

	/* we need to insert a new return instruction - create one */
	b_new = _gen_bpf_action(state, NULL, blk_ret->blks[0].k.tgt.imm_k);
	if (b_new == NULL)
		return -EFAULT;

	/* NOTE - we need to be careful here, we're giving the block a hash
	 *	  value (this is a sneaky way to ensure we leverage the
	 *	  inserted long jumps as much as possible) but we never add the
	 *	  block to the hash table so it won't get cleaned up
	 *	  automatically */
	b_new->hash = tgt_hash;

	/* insert the jump after the current jumping block */
	b_new->prev = blk;
	b_new->next = blk->next;
	blk->next->prev = b_new;
	blk->next = b_new;

	return 1;
}
```

函数先计算到目标返回块的距离：沿 `next` 累加各块指令数，直到累计距离达到 `_BPF_JMP_MAX_RET` 或到达目标。若在 255 条以内到达目标就直接返回 0。若超出，则再找一次哈希相同的中间返回块；找不到就新建一条返回指令，其 `k` 取自目标块的首条指令。注释特别说明这里给新块赋了目标哈希但不加入哈希表，是一种取巧做法，目的是让后续的长跳尽可能复用它，同时也意味着它不会被自动清理。

### 16. _gen_bpf_build_jmp 的长跳插入

原文件 `src/gen_bpf.c` L1923-1995：
```c
static int _gen_bpf_build_jmp(struct bpf_state *state,
			      struct bpf_blk *tail,
			      struct bpf_blk *blk, unsigned int offset,
			      uint64_t tgt_hash)
{
	int rc;
	unsigned int jmp_len;
	struct bpf_instr instr;
	struct bpf_blk *b_new, *b_jmp, *b_tgt;

	/* find the jump target */
	b_tgt = tail;
	while (b_tgt != blk && b_tgt->hash != tgt_hash)
		b_tgt = b_tgt->prev;
	if (b_tgt == blk)
		return -EFAULT;

	if (b_tgt->blk_cnt == 1 &&
	    b_tgt->blks[0].op == _BPF_OP(state->arch, BPF_RET)) {
		rc = _gen_bpf_build_jmp_ret(state, blk, offset, b_tgt);
		if (rc == 1)
			return 1;
		else if (rc < 0)
			return rc;
	}

	/* calculate the jump distance */
	jmp_len = blk->blk_cnt - (offset + 1);
	b_jmp = blk->next;
	while (b_jmp != NULL && b_jmp != b_tgt && jmp_len < _BPF_JMP_MAX) {
		jmp_len += b_jmp->blk_cnt;
		b_jmp = b_jmp->next;
	}
	if (b_jmp == NULL)
		return -EFAULT;
	if (jmp_len <= _BPF_JMP_MAX && b_jmp == b_tgt)
		return 0;

	/* we need a long jump, see if one already exists */
	jmp_len = blk->blk_cnt - (offset + 1);
	b_jmp = blk->next;
	while (b_jmp != NULL && b_jmp->hash != tgt_hash &&
	       jmp_len < _BPF_JMP_MAX) {
		jmp_len += b_jmp->blk_cnt;
		b_jmp = b_jmp->next;
	}
	if (b_jmp == NULL)
		return -EFAULT;
	if (jmp_len <= _BPF_JMP_MAX && b_jmp->hash == tgt_hash)
		return 0;

	/* we need to insert a long jump - create one */
	_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_JMP + BPF_JA),
		   _BPF_JMP_NO, _BPF_JMP_NO, _BPF_JMP_HSH(tgt_hash));
	b_new = _blk_append(state, NULL, &instr);
	if (b_new == NULL)
		return -EFAULT;

	/* NOTE - we need to be careful here, we're giving the block a hash
	 *	  value (this is a sneaky way to ensure we leverage the
	 *	  inserted long jumps as much as possible) but we never add the
	 *	  block to the hash table so it won't get cleaned up
	 *	  automatically */
	b_new->hash = tgt_hash;

	/* insert the jump after the current jumping block */
	b_new->prev = blk;
	b_new->next = blk->next;
	blk->next->prev = b_new;
	blk->next = b_new;

	return 1;
}
```

函数先从链表尾部向前找到哈希等于目标哈希的块，找不到或回到当前块就返回 `-EFAULT`。若目标块只有一条 `BPF_RET` 指令，先尝试 `_gen_bpf_build_jmp_ret`。随后计算跳转距离，超过 `_BPF_JMP_MAX` 时再找一次同哈希的中间块；仍然不行就新建一条 `BPF_JMP + BPF_JA` 指令，其 `k` 字段是 `TGT_PTR_HSH`，同样给新块赋目标哈希而不入哈希表，然后插到当前块之后。返回值 1 表示新增了一条指令，调用方据此累加解析计数。

### 17. _gen_bpf_acc_cond_reload 的跨跳转累加器重载

原文件 `src/gen_bpf.c` L2012-2099：
```c
static int _gen_bpf_acc_cond_reload(struct bpf_state *state,
				    struct bpf_blk *blk,
				    struct bpf_blk *blk_tgt,
				    struct bpf_blk **blk_reload)
{
	struct bpf_instr instr;
	struct bpf_blk *reload;
	struct bpf_hash_bkt *bkt;

	*blk_reload = NULL;

	/* do we need to reload the accumulator? */
	if ((blk_tgt->acc_start.offset != -1) &&
	    !_ACC_CMP_EQ(blk->acc_end, blk_tgt->acc_start)) {
		/* create a new instruction block for the acc reload */
		reload = _blk_alloc();
		if (!reload)
			return -ENOMEM;

		/* reload accumulator and apply a mask if needed */
		_BPF_INSTR(instr,
			   _BPF_OP(state->arch, BPF_LD + BPF_ABS),
			   _BPF_JMP_NO,
			   _BPF_JMP_NO,
			   _BPF_K(state->arch, blk_tgt->acc_start.offset));
		reload = _blk_append(state, reload, &instr);
		if (!reload)
			return -ENOMEM;
		if (blk_tgt->acc_start.mask != ARG_MASK_MAX) {
			_BPF_INSTR(instr,
				   _BPF_OP(state->arch, BPF_ALU + BPF_AND),
				   _BPF_JMP_NO,
				   _BPF_JMP_NO,
				   _BPF_K(state->arch, blk_tgt->acc_start.mask));
			reload = _blk_append(state, reload, &instr);
			if (reload == NULL)
				return -ENOMEM;
		}

		/* in some cases the jump below is unnecessary as we are simply
		 * jumping to next instruction block and can safely fall
		 * through, unfortunately we don't know that until the final
		 * stages of the bpf filter generation so go ahead and add the
		 * jump now and if we can, we'll drop it later during the
		 * final stages of filter generation */

		/* unconditionally jump to the target block */
		_BPF_INSTR(instr,
			   _BPF_OP(state->arch, BPF_JMP + BPF_JA),
			   _BPF_JMP_NO,
			   _BPF_JMP_NO,
			   _BPF_JMP_HSH(blk_tgt->hash));
		reload = _blk_append(state, reload, &instr);
		if (!reload)
			return -ENOMEM;

		/* set acc state */
		reload->acc_start = _ACC_STATE_UNDEF;
		reload->acc_end = _ACC_STATE(blk_tgt->acc_start.offset,
					     blk_tgt->acc_start.mask);

		/* check for existing hash/block, add if missing */
		if (_hsh_add_bkt(state, &reload, &bkt, 0) < 0) {
			_blk_free(state, reload);
			return -ENOMEM;
		}

		/* has the block been found yet? */
		if (!bkt->found) {
			/* add the reload block after blk */
			reload->next = blk->next;
			reload->prev = blk;
			blk->next = reload;
			if (reload->next)
				reload->next->prev = reload;

			/* reload is now "found" */
			bkt->found = 1;
		}

		/* return the new reload instruction block */
		*blk_reload = reload;

		return 0;
	}

	return -ENOENT;
}
```

当目标块的起始累加器偏移不是 -1 且与当前块的结束状态不相等时，需要插入重载块：先 `BPF_LD + BPF_ABS` 装载目标偏移，若目标掩码不是 `ARG_MASK_MAX` 再补一条 `BPF_ALU + BPF_AND`，最后无条件 `BPF_JMP + BPF_JA` 跳到目标块。注释说明这条跳转在某些情况下是多余的，但要到生成的最后阶段才能确定，因此先插入、后面能删再删。重载块通过 `_hsh_add_bkt` 去重，只有当桶的 `found` 为 0 时才真正插入链表并把它置 1，从而避免同一处重载被重复插入。不需要重载时返回 `-ENOENT`。

## 八、程序装配、TGT_NXT 解析与尾部跳转删除

### 18. _gen_bpf_build_bpf 的伪架构、默认动作与架构配对

原文件 `src/gen_bpf.c` L2110-2199：
```c
static int _gen_bpf_build_bpf(struct bpf_state *state,
			      const struct db_filter_col *col)
{
	int rc;
	int iter;
	uint64_t h_val;
	unsigned int res_cnt;
	unsigned int jmp_len;
	int arch_x86_64 = -1, arch_x32 = -1;
	struct bpf_instr instr;
	struct bpf_instr *i_iter;
	struct bpf_blk *b_badarch, *b_default;
	struct bpf_blk *b_head = NULL, *b_tail = NULL, *b_iter, *b_new, *b_jmp;
	struct db_filter *db_secondary = NULL;
	struct arch_def pseudo_arch;

	/* create a fake architecture definition for use in the early stages */
	memset(&pseudo_arch, 0, sizeof(pseudo_arch));
	pseudo_arch.endian = col->endian;
	state->arch = &pseudo_arch;

	/* generate the badarch action */
	b_badarch = _gen_bpf_action(state, NULL, state->attr->act_badarch);
	if (b_badarch == NULL)
		return -ENOMEM;
	rc = _hsh_add(state, &b_badarch, 1);
	if (rc < 0)
		return rc;
	state->bad_arch_hsh = b_badarch->hash;

	/* generate the default action */
	b_default = _gen_bpf_action(state, NULL, state->attr->act_default);
	if (b_default == NULL)
		return -ENOMEM;
	rc = _hsh_add(state, &b_default, 0);
	if (rc < 0)
		return rc;
	state->def_hsh = b_default->hash;

	/* load the architecture token/number */
	_BPF_INSTR(instr, _BPF_OP(state->arch, BPF_LD + BPF_ABS),
		   _BPF_JMP_NO, _BPF_JMP_NO, _BPF_ARCH(state->arch));
	b_head = _blk_append(state, NULL, &instr);
	if (b_head == NULL)
		return -ENOMEM;
	b_head->acc_end = _ACC_STATE_OFFSET(_BPF_OFFSET_ARCH);
	rc = _hsh_add(state, &b_head, 1);
	if (rc < 0)
		return rc;
	b_tail = b_head;

	/* generate the per-architecture filters */
	for (iter = 0; iter < col->filter_cnt; iter++) {
		if (col->filters[iter]->arch->token == SCMP_ARCH_X86_64)
			arch_x86_64 = iter;
		if (col->filters[iter]->arch->token == SCMP_ARCH_X32)
			arch_x32 = iter;
	}
	for (iter = 0; iter < col->filter_cnt; iter++) {
		/* figure out the secondary arch filter mess */
		if (iter == arch_x86_64) {
			if (arch_x32 > iter)
				db_secondary = col->filters[arch_x32];
			else if (arch_x32 >= 0)
				continue;
		} else if (iter == arch_x32) {
			if (arch_x86_64 > iter)
				db_secondary = col->filters[arch_x86_64];
			else if (arch_x86_64 >= 0)
				continue;
		} else
			db_secondary = NULL;

		/* create the filter for the architecture(s) */
		b_new = _gen_bpf_arch(state, col->filters[iter], db_secondary,
				      col->attr.optimize);
		if (b_new == NULL)
			return -ENOMEM;
		b_new->prev = b_tail;
		b_tail->next = b_new;
		b_tail = b_new;
		while (b_tail->next != NULL)
			b_tail = b_tail->next;
	}

	/* add a badarch action to the end */
	b_badarch->prev = b_tail;
	b_badarch->next = NULL;
	b_tail->next = b_badarch;
	b_tail = b_badarch;
```

函数开头用一个只填了 `endian` 的伪架构定义，让早期阶段就能生成指令而不依赖具体架构。随后生成坏架构动作块与默认动作块并入哈希表，把它们的哈希记进 `bpf_state`，再生成装载架构 token 的首块并把结束状态设为架构偏移。接下来扫描集合找出 x86_64 与 x32 的索引：处理到其中之一时，若另一个架构在后面则把它作为次级数据库，若在前面则跳过（已由前一个架构处理），从而保证这对 ABI 只生成一份指令。所有架构块串成链表后，把坏架构动作块接到尾部。

### 19. TGT_NXT 解析与逐层拉入哈希块

原文件 `src/gen_bpf.c` L2201-2266：
```c
	/* reset the state to the pseudo_arch for the final resolution */
	state->arch = &pseudo_arch;

	/* resolve any TGT_NXT jumps at the top level */
	b_iter = b_head;
	do {
		for (iter = 0; iter < b_iter->blk_cnt; iter++) {
			i_iter = &b_iter->blks[iter];
			if (i_iter->jt.type == TGT_NXT) {
				b_jmp = _gen_bpf_find_nxt(b_iter,
							  i_iter->jt.tgt.nxt);
				if (b_jmp == NULL) {
					rc = -EFAULT;
					goto state_reset;
				}
				i_iter->jt = _BPF_JMP_HSH(b_jmp->hash);
			}
			if (i_iter->jf.type == TGT_NXT) {
				b_jmp = _gen_bpf_find_nxt(b_iter,
							  i_iter->jf.tgt.nxt);
				if (b_jmp == NULL) {
					rc = -EFAULT;
					goto state_reset;
				}
				i_iter->jf = _BPF_JMP_HSH(b_jmp->hash);
			}
			/* we shouldn't need to worry about a TGT_NXT in k */
		}
		b_iter = b_iter->next;
	} while (b_iter != NULL && b_iter->next != NULL);

	/* pull in all of the TGT_PTR_HSH jumps, one layer at a time */
	b_iter = b_tail;
	do {
		b_jmp = NULL;
		/* look for jumps - backwards (shorter jumps) */
		for (iter = b_iter->blk_cnt - 1;
		     (iter >= 0) && (b_jmp == NULL);
		     iter--) {
			i_iter = &b_iter->blks[iter];
			if (i_iter->jt.type == TGT_PTR_HSH)
				b_jmp = _hsh_find_once(state,
						       i_iter->jt.tgt.hash);
			if (b_jmp == NULL && i_iter->jf.type == TGT_PTR_HSH)
				b_jmp = _hsh_find_once(state,
						       i_iter->jf.tgt.hash);
			if (b_jmp == NULL && i_iter->k.type == TGT_PTR_HSH)
				b_jmp = _hsh_find_once(state,
						       i_iter->k.tgt.hash);

			if (b_jmp != NULL) {
				/* insert the new block after this block */
				b_jmp->prev = b_iter;
				b_jmp->next = b_iter->next;
				b_iter->next = b_jmp;
				if (b_jmp->next)
					b_jmp->next->prev = b_jmp;
			}
		}
		if (b_jmp != NULL) {
			while (b_tail->next != NULL)
				b_tail = b_tail->next;
			b_iter = b_tail;
		} else
			b_iter = b_iter->prev;
	} while (b_iter != NULL);
```

函数先把状态切回伪架构，然后从表头遍历到倒数第二块，把所有 `TGT_NXT` 跳转用 `_gen_bpf_find_nxt` 换成具体的哈希目标，找不到就返回 `-EFAULT`。注释说明 `k` 字段不需要处理 `TGT_NXT`。随后从表尾向前逐层扫描 `jt`、`jf`、`k` 三个字段上的 `TGT_PTR_HSH`，用 `_hsh_find_once` 找到对应块后把它插到当前块之后；一旦插入成功就把迭代点重新拉回新的表尾，从而一层一层地把所有被引用的块拉进主链表。

### 20. 长跳校验与尾部跳转删除

原文件 `src/gen_bpf.c` L2325-2395：
```c
	/* check for long jumps and insert if necessary, we also verify that
	 * all our jump targets are valid at this point in the process */
	b_iter = b_tail;
	do {
		res_cnt = 0;
		for (iter = b_iter->blk_cnt - 1; iter >= 0; iter--) {
			i_iter = &b_iter->blks[iter];
			switch (i_iter->jt.type) {
			case TGT_NONE:
			case TGT_IMM:
				break;
			case TGT_PTR_HSH:
				h_val = i_iter->jt.tgt.hash;
				rc = _gen_bpf_build_jmp(state, b_tail,
							b_iter, iter,
							h_val);
				if (rc < 0)
					goto build_bpf_free_blks;
				res_cnt += rc;
				break;
			default:
				/* fatal error */
				rc = -EFAULT;
				goto build_bpf_free_blks;
			}
			switch (i_iter->jf.type) {
			case TGT_NONE:
			case TGT_IMM:
				break;
			case TGT_PTR_HSH:
				h_val = i_iter->jf.tgt.hash;
				rc = _gen_bpf_build_jmp(state, b_tail,
							b_iter, iter,
							h_val);
				if (rc < 0)
					goto build_bpf_free_blks;
				res_cnt += rc;
				break;
			default:
				/* fatal error */
				rc = -EFAULT;
				goto build_bpf_free_blks;
			}
		}
		if (res_cnt == 0) {
			/* if the last instruction in the block is jumping to
			 * the start of the next block, we can safely drop the
			 * jump and fall through at this point in the filter
			 * generation process
			 *
			 * additional notes:
			 * 1) see the note in _gen_bpf_acc_cond_reload() for
			 * more info on why this needs to be done here
			 * 2) we should never see a JMP+JA as the last
			 * instruction in a filter so we don't have to work
			 * about the ->next->hash deref below
			 * 3) there is a potential that removing this explicit
			 * jump might mean we no longer need a long jump that
			 * we just inserted, but the odds of that happening
			 * are extremely slim and even when it does occur we
			 * only add one additional, harmless bpf instruction
			 * to the filter */
			i_iter = &b_iter->blks[b_iter->blk_cnt - 1];
			if ((i_iter->op == _BPF_OP(state->arch,
						   BPF_JMP + BPF_JA)) &&
			    (i_iter->k.type == TGT_PTR_HSH) &&
			    (i_iter->k.tgt.hash == b_iter->next->hash))
				b_iter->blk_cnt--;
			b_iter = b_iter->prev;
		}
	} while (b_iter != NULL);
```

函数从表尾向前逐块逐指令检查 `jt` 与 `jf`：只有 `TGT_NONE`、`TGT_IMM` 与 `TGT_PTR_HSH` 三种类型合法，其余一律返回 `-EFAULT`。对 `TGT_PTR_HSH` 调用 `_gen_bpf_build_jmp` 并累加新增指令数。当某块没有新增任何指令时，检查其最后一条指令：若它是无条件 `BPF_JMP + BPF_JA` 且目标正是下一块，就把 `blk_cnt` 减一，让程序自然落入下一块。注释列了三点说明，包括过滤器末尾不应出现 `JMP+JA`、以及删除后可能留下一条多余但无害的指令。

## 九、生成入口与内核常量兜底

### 21. gen_bpf_generate 的空集合守卫

原文件 `src/gen_bpf.c` L2485-2510：
```c
int gen_bpf_generate(const struct db_filter_col *col,
		     struct bpf_program **prgm_ptr)
{
	int rc;
	struct bpf_state state;
	struct bpf_program *prgm;

	if (col->filter_cnt == 0)
		return -EINVAL;

	memset(&state, 0, sizeof(state));
	state.attr = &col->attr;

	state.bpf = zmalloc(sizeof(*(prgm)));
	if (state.bpf == NULL)
		return -ENOMEM;

	rc = _gen_bpf_build_bpf(&state, col);
	if (rc == 0) {
		*prgm_ptr = state.bpf;
		state.bpf = NULL;
	}
	_state_release(&state);

	return rc;
}
```

入口先检查 `col->filter_cnt == 0`，成立即返回 `-EINVAL`，说明没有任何架构过滤器的集合无法生成程序。随后清零 `bpf_state`、绑定属性指针、`zmalloc` 一个 `bpf_program`，再调用 `_gen_bpf_build_bpf`。成功时把程序指针交给调用方并把 `state.bpf` 置空，最后统一 `_state_release` 释放生成器状态。`seccomp_load`、`seccomp_export_bpf` 与 `seccomp_export_bpf_mem` 都通过 `db_col_precompute` 间接调用它。

### 22. 内核常量与 seccomp_data 的兜底定义

原文件 `src/system.h` L46-105：
```c
#ifdef HAVE_LINUX_SECCOMP_H

/* system header file */
#include <linux/seccomp.h>

#else

/* NOTE: the definitions below were taken from the Linux Kernel sources */

/* Valid values for seccomp.mode and prctl(PR_SET_SECCOMP, <mode>) */
#define SECCOMP_MODE_DISABLED	0 /* seccomp is not in use. */
#define SECCOMP_MODE_STRICT	1 /* uses hard-coded filter. */
#define SECCOMP_MODE_FILTER	2 /* uses user-supplied filter. */

/*
 * All BPF programs must return a 32-bit value.
 * The bottom 16-bits are for optional return data.
 * The upper 16-bits are ordered from least permissive values to most.
 *
 * The ordering ensures that a min_t() over composed return values always
 * selects the least permissive choice.
 */
#define SECCOMP_RET_KILL_PROCESS 0x80000000U /* kill the process immediately */
#define SECCOMP_RET_KILL_THREAD	0x00000000U /* kill the thread immediately */
#define SECCOMP_RET_KILL	SECCOMP_RET_KILL_THREAD /* default to killing the thread */
#define SECCOMP_RET_TRAP	0x00030000U /* disallow and force a SIGSYS */
#define SECCOMP_RET_ERRNO	0x00050000U /* returns an errno */
#define SECCOMP_RET_USER_NOTIF	0x7fc00000U /* notifies userspace */
#define SECCOMP_RET_TRACE	0x7ff00000U /* pass to a tracer or disallow */
#define SECCOMP_RET_ALLOW	0x7fff0000U /* allow */

/* Masks for the return value sections. */
#define SECCOMP_RET_ACTION	0x7fff0000U
#define SECCOMP_RET_DATA	0x0000ffffU

/**
 * struct seccomp_data - the format the BPF program executes over.
 * @nr: the system call number
 * @arch: indicates system call convention as an AUDIT_ARCH_* value
 *        as defined in <linux/audit.h>.
 * @instruction_pointer: at the time of the system call.
 * @args: up to 6 system call arguments always stored as 64-bit values
 *        regardless of the architecture.
 */
struct seccomp_data {
	int nr;
	__u32 arch;
	__u64 instruction_pointer;
	__u64 args[6];
};

#endif /* HAVE_LINUX_SECCOMP_H */

/* rename some of the socket filter types to make more sense */
typedef struct sock_filter bpf_instr_raw;

/* no new privs definitions */
#ifndef PR_SET_NO_NEW_PRIVS
#define PR_SET_NO_NEW_PRIVS		38
#endif
```

当构建环境没有 `linux/seccomp.h` 时，文件给出一整套取自内核源码的定义：`SECCOMP_MODE_DISABLED/STRICT/FILTER`、八个 `SECCOMP_RET_*` 动作值、`SECCOMP_RET_ACTION` 与 `SECCOMP_RET_DATA` 两个掩码，以及 `struct seccomp_data`（`nr`、`arch`、`instruction_pointer` 与 6 个 64 位 `args`）。注释说明返回值的低 16 位是可选数据、高 16 位按从最严格到最宽松排列，因此对组合返回值取最小值总是得到最严格的选择。随后把 `struct sock_filter` 重命名为 `bpf_instr_raw`，并在 `PR_SET_NO_NEW_PRIVS` 未定义时补上 38。

### 23. 六个过滤器标志位与 SECCOMP_RET_LOG 的重复定义

原文件 `src/system.h` L141-157：
```c
#ifndef SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV
#define SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV	(1UL << 5)
#endif

#ifndef SECCOMP_RET_LOG
#define SECCOMP_RET_LOG			0x7ffc0000U /* allow after logging */
#endif

/* SECCOMP_RET_ACTION_FULL was added in kernel v4.14. */
#ifndef SECCOMP_RET_ACTION_FULL
#define SECCOMP_RET_ACTION_FULL		0xffff0000U
#endif

/* SECCOMP_RET_LOG was added in kernel v4.14. */
#ifndef SECCOMP_RET_LOG
#define SECCOMP_RET_LOG			0x7fc00000U
#endif
```

这一段在 `#ifndef` 保护下补齐 `SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV`、`SECCOMP_RET_LOG`、`SECCOMP_RET_ACTION_FULL` 等常量。值得注意的是 `SECCOMP_RET_LOG` 出现了两次：第一次在 L145-147 定义为 `0x7ffc0000U`，第二次在 L154-157 又写了一次 `0x7fc00000U`，而后者与 `SECCOMP_RET_USER_NOTIF` 的值相同。由于第一次已经定义了同名宏，第二次的 `#ifndef` 永远不成立，因此它是死代码；这里的差异只作为静态观察登记，不影响 `include/seccomp.h.in` L385 中 `SCMP_ACT_LOG` 的取值。

## 十、x32 架构定义与 syscall 号改写

### 24. X32_SYSCALL_BIT 与架构声明宏

原文件 `src/arch-x32.h` L22-31：
```c
#ifndef _ARCH_X32_H
#define _ARCH_X32_H

#include "arch.h"

#define X32_SYSCALL_BIT                 0x40000000

ARCH_DECL(x32)

#endif
```

整个头文件只有 31 行：包含保护、`#include "arch.h"`、`#define X32_SYSCALL_BIT 0x40000000` 以及 `ARCH_DECL(x32)` 声明宏。`X32_SYSCALL_BIT` 是内核为 x32 ABI 系统调用号设置的高位标志，`src/gen_bpf.c` L1738-1742 与 L1769-1773 正是用它做 `BPF_JMP + BPF_JGE` 的 ABI 过滤，`src/arch-x32.c` 则用它做名称与号之间的双向改写。

### 25. x32 名称改写与 arch_def_x32 定义

原文件 `src/arch-x32.c` L40-88：
```c
int x32_syscall_resolve_name_munge(const struct arch_def *arch,
				   const char *name)
{
	int sys;

	/* NOTE: we don't want to modify the pseudo-syscall numbers */
	sys = arch->syscall_resolve_name_raw(name);
	if (sys == __NR_SCMP_ERROR || sys < 0)
		return sys;

	return (sys | X32_SYSCALL_BIT);
}

/**
 * Resolve a syscall number to a name
 * @param arch the architecture definition
 * @param num the syscall number
 *
 * Resolve the given syscall number to the syscall name using the syscall table.
 * Returns a pointer to the syscall name string on success, including pseudo
 * syscall names; returns NULL on failure.
 *
 */
const char *x32_syscall_resolve_num_munge(const struct arch_def *arch,
					  int num)
{
	/* NOTE: we don't want to modify the pseudo-syscall numbers */
	if (num >= 0)
		num &= ~X32_SYSCALL_BIT;
	return arch->syscall_resolve_num_raw(num);
}

ARCH_DEF(x32)

const struct arch_def arch_def_x32 = {
	.token = SCMP_ARCH_X32,
	/* NOTE: this seems odd but the kernel treats x32 like x86_64 here */
	.token_bpf = AUDIT_ARCH_X86_64,
	.size = ARCH_SIZE_32,
	.endian = ARCH_ENDIAN_LITTLE,
	.syscall_resolve_name = x32_syscall_resolve_name_munge,
	.syscall_resolve_name_raw = x32_syscall_resolve_name,
	.syscall_resolve_num = x32_syscall_resolve_num_munge,
	.syscall_resolve_num_raw = x32_syscall_resolve_num,
	.syscall_rewrite = NULL,
	.rule_add = NULL,
	.syscall_name_kver = x32_syscall_name_kver,
	.syscall_num_kver = x32_syscall_num_kver,
};
```

`x32_syscall_resolve_name_munge` 在解析出非负系统调用号后按位或上 `X32_SYSCALL_BIT`，但对 `__NR_SCMP_ERROR` 与负的伪系统调用号原样返回，注释明确不希望修改伪系统调用号。`x32_syscall_resolve_num_munge` 做反向处理：非负号先清掉 `X32_SYSCALL_BIT` 再查表。`arch_def_x32` 的 `token` 是 `SCMP_ARCH_X32`，而 `token_bpf` 是 `AUDIT_ARCH_X86_64`，注释说明内核在这里把 x32 当作 x86_64；`size` 为 `ARCH_SIZE_32`；`syscall_rewrite` 与 `rule_add` 都为 `NULL`，因此 x32 不参与多路复用改写。
