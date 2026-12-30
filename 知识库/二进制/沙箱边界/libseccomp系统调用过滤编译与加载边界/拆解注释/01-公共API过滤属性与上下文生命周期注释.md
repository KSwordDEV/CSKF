# 拆解注释 01：公共 API、过滤属性与上下文生命周期

本篇围绕 libseccomp 标签 `v2.6.2`（annotated tag 对象 `3a988efc60b8edf266c343e0ce1c487741430448`，解引用提交 `72d90906ebcc6a2706868d58404e10a3086ed142`，提交日期 2026-11-20）的公共头文件 `include/seccomp.h.in`、API 封装层 `src/api.c`、内部数据结构声明 `src/db.h` 以及 `doc/man/man3/` 下的属性、API 级别与上下文手册页，节选 26 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/libseccomp-v2.6.2/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 libseccomp、autotools、gperf、cython 或任何依赖，未运行任何过滤器加载、规则添加或测试，所有结论未执行、未实测。逐行核对可先读 [上游原文/README.md](../上游原文/README.md) 的分组与体量说明，再对照 [机制与源码拆解.md](../机制与源码拆解.md) 的对应章节。

## 一、版本宏、上下文类型与过滤属性枚举

### 1. 版本宏占位符与 scmp_version 结构

原文件 `include/seccomp.h.in` L38-51：
```c
/*
 * version information
 */

#define SCMP_VER_MAJOR		@VERSION_MAJOR@
#define SCMP_VER_MINOR		@VERSION_MINOR@
#define SCMP_VER_MICRO		@VERSION_MICRO@

struct scmp_version {
	unsigned int major;
	unsigned int minor;
	unsigned int micro;
};

```

头文件模板用 `@VERSION_MAJOR@`、`@VERSION_MINOR@`、`@VERSION_MICRO@` 三个 autoconf 占位符定义 `SCMP_VER_MAJOR`、`SCMP_VER_MINOR`、`SCMP_VER_MICRO`，由 `configure.ac` L86-91 拆分出的同名变量替换后生成 `include/seccomp.h`。`struct scmp_version` 是 `seccomp_version()` 返回的静态结构，只有 major、minor、micro 三个 `unsigned int` 字段，调用方不持有所有权也不得释放。归档的 `include/seccomp.h.in` 是模板本身，不含具体版本号，因此本专题的 2.6.2 版本声明只能从 `configure.ac` L22 的 `AC_INIT([libseccomp], [2.6.2])` 与 `CHANGELOG` L5 确认，这一点在 [上游原文/README.md](../上游原文/README.md) 的版本声明位置一节同样登记。

### 2. 上下文类型与十个过滤属性

原文件 `include/seccomp.h.in` L59-84：
```c
typedef void *scmp_filter_ctx;

/**
 * Filter attributes
 */
enum scmp_filter_attr {
	_SCMP_FLTATR_MIN = 0,
	SCMP_FLTATR_ACT_DEFAULT = 1,	/**< default filter action */
	SCMP_FLTATR_ACT_BADARCH = 2,	/**< bad architecture action */
	SCMP_FLTATR_CTL_NNP = 3,	/**< set NO_NEW_PRIVS on filter load */
	SCMP_FLTATR_CTL_TSYNC = 4,	/**< sync threads on filter load */
	SCMP_FLTATR_API_TSKIP = 5,	/**< allow rules with a -1 syscall */
	SCMP_FLTATR_CTL_LOG = 6,	/**< log not-allowed actions */
	SCMP_FLTATR_CTL_SSB = 7,	/**< disable SSB mitigation */
	SCMP_FLTATR_CTL_OPTIMIZE = 8,	/**< filter optimization level:
					 * 0 - currently unused
					 * 1 - rules weighted by priority and
					 *     complexity (DEFAULT)
					 * 2 - binary tree sorted by syscall
					 *     number
					 */
	SCMP_FLTATR_API_SYSRAWRC = 9,	/**< return the system return codes */
	SCMP_FLTATR_CTL_WAITKILL = 10,	/**< request wait killable semantics */
	_SCMP_FLTATR_MAX,
};

```

`scmp_filter_ctx` 是不透明指针，库外代码只能通过 API 函数操作它。`enum scmp_filter_attr` 从 `_SCMP_FLTATR_MIN = 0` 起给出十个属性：`SCMP_FLTATR_ACT_DEFAULT = 1`、`SCMP_FLTATR_ACT_BADARCH = 2`、`SCMP_FLTATR_CTL_NNP = 3`、`SCMP_FLTATR_CTL_TSYNC = 4`、`SCMP_FLTATR_API_TSKIP = 5`、`SCMP_FLTATR_CTL_LOG = 6`、`SCMP_FLTATR_CTL_SSB = 7`、`SCMP_FLTATR_CTL_OPTIMIZE = 8`、`SCMP_FLTATR_API_SYSRAWRC = 9`、`SCMP_FLTATR_CTL_WAITKILL = 10`，末尾 `_SCMP_FLTATR_MAX` 作为越界哨兵。`CTL_OPTIMIZE` 的注释写明 0 当前未用、1 按优先级与复杂度加权且为默认、2 按系统调用号生成二叉树；这三档与 `src/db.c` L1505-1516 只接受 1 和 2 的实现一致，0 属于保留值。

### 3. 比较算子、datum 宽度与 scmp_arg_cmp

原文件 `include/seccomp.h.in` L85-114：
```c
/**
 * Comparison operators
 */
enum scmp_compare {
	_SCMP_CMP_MIN = 0,
	SCMP_CMP_NE = 1,		/**< not equal */
	SCMP_CMP_LT = 2,		/**< less than */
	SCMP_CMP_LE = 3,		/**< less than or equal */
	SCMP_CMP_EQ = 4,		/**< equal */
	SCMP_CMP_GE = 5,		/**< greater than or equal */
	SCMP_CMP_GT = 6,		/**< greater than */
	SCMP_CMP_MASKED_EQ = 7,		/**< masked equality */
	_SCMP_CMP_MAX,
};

/**
 * Argument datum
 */
typedef uint64_t scmp_datum_t;

/**
 * Argument / Value comparison definition
 */
struct scmp_arg_cmp {
	unsigned int arg;	/**< argument number, starting at 0 */
	enum scmp_compare op;	/**< the comparison op, e.g. SCMP_CMP_* */
	scmp_datum_t datum_a;
	scmp_datum_t datum_b;
};

```

`enum scmp_compare` 给出 `SCMP_CMP_NE = 1`、`LT = 2`、`LE = 3`、`EQ = 4`、`GE = 5`、`GT = 6`、`MASKED_EQ = 7` 七个算子，这些数值本身被 `src/db.c` L92-111 的 `__db_chain_op_priority` 用作链树同层排序依据。`scmp_datum_t` 固定为 `uint64_t`，`struct scmp_arg_cmp` 只有 `arg`、`op`、`datum_a`、`datum_b` 四个字段，没有「同一参数多算子」的表达位，因此单条规则里每个参数只能出现一次比较，这与 `doc/man/man3/seccomp_rule_add.3` L138-141 的说明一致，也决定了链树中每个参数层只对应一个节点。

## 二、架构 token、SCMP_SYS 与参数比较宏

### 4. 架构 token 与 x32 的内核值差异

原文件 `include/seccomp.h.in` L119-146：
```c
/**
 * The native architecture token
 */
#define SCMP_ARCH_NATIVE	0

/**
 * The x86 (32-bit) architecture token
 */
#define SCMP_ARCH_X86		AUDIT_ARCH_I386

/**
 * The x86-64 (64-bit) architecture token
 */
#define SCMP_ARCH_X86_64	AUDIT_ARCH_X86_64

/**
 * The x32 (32-bit x86_64) architecture token
 *
 * NOTE: this is different from the value used by the kernel because we need to
 * be able to distinguish between x32 and x86_64
 */
#define SCMP_ARCH_X32		(EM_X86_64|__AUDIT_ARCH_LE)

/**
 * The ARM architecture tokens
 */
#define SCMP_ARCH_ARM		AUDIT_ARCH_ARM
/* AArch64 support for audit was merged in 3.17-rc1 */
```

`SCMP_ARCH_NATIVE` 为 0，表示由库在运行时选择本机架构；其余 token 直接取 `AUDIT_ARCH_*`。`SCMP_ARCH_X32` 特意写成 `(EM_X86_64|__AUDIT_ARCH_LE)`，注释说明它与内核使用的值不同，因为库需要区分 x32 与 x86_64 两种 ABI。这一点在 `src/arch-x32.c` L74-77 得到印证：`arch_def_x32` 的 `token` 是 `SCMP_ARCH_X32`，而 `token_bpf` 是 `AUDIT_ARCH_X86_64`，只有生成 BPF 与内核比较架构时才使用内核值。`src/gen_bpf.c` L1790-1792 的架构检查正是比较 `token_bpf`。

### 5. SCMP_SYS 与 32/64 位参数比较宏

原文件 `include/seccomp.h.in` L244-283：
```c
/**
 * Convert a syscall name into the associated syscall number
 * @param x the syscall name
 */
#define SCMP_SYS(x)		(__SNR_##x)

/* Helpers for the argument comparison macros, DO NOT USE directly */
#define _SCMP_VA_NUM_ARGS(...)	_SCMP_VA_NUM_ARGS_IMPL(__VA_ARGS__,2,1,0)
#define _SCMP_VA_NUM_ARGS_IMPL(_1,_2,N,...)	N
#define _SCMP_MACRO_DISPATCHER(func, ...) \
	_SCMP_MACRO_DISPATCHER_IMPL1(func, _SCMP_VA_NUM_ARGS(__VA_ARGS__))
#define _SCMP_MACRO_DISPATCHER_IMPL1(func, nargs) \
	_SCMP_MACRO_DISPATCHER_IMPL2(func, nargs)
#define _SCMP_MACRO_DISPATCHER_IMPL2(func, nargs) \
	func ## nargs
#define _SCMP_CMP32_1(x, y, z) \
	SCMP_CMP64(x, y, (uint32_t)(z))
#define _SCMP_CMP32_2(x, y, z, q) \
	SCMP_CMP64(x, y, (uint32_t)(z), (uint32_t)(q))

/**
 * Specify a 64-bit argument comparison struct for use in declaring rules
 * @param arg the argument number, starting at 0
 * @param op the comparison operator, e.g. SCMP_CMP_*
 * @param datum_a dependent on comparison
 * @param datum_b dependent on comparison, optional
 */
#define SCMP_CMP64(...)		((struct scmp_arg_cmp){__VA_ARGS__})
#define SCMP_CMP		SCMP_CMP64

/**
 * Specify a 32-bit argument comparison struct for use in declaring rules
 * @param arg the argument number, starting at 0
 * @param op the comparison operator, e.g. SCMP_CMP_*
 * @param datum_a dependent on comparison (32-bits)
 * @param datum_b dependent on comparison, optional (32-bits)
 */
#define SCMP_CMP32(x, y, ...) \
	_SCMP_MACRO_DISPATCHER(_SCMP_CMP32_, __VA_ARGS__)(x, y, __VA_ARGS__)

```

`SCMP_SYS(x)` 展开为 `__SNR_##x`，使规则里的系统调用号按本机架构解释；手册页 `doc/man/man3/seccomp_rule_add.3` L146-156 建议跨架构场景一律使用该宏而不是直接写 `__NR_syscall`。`SCMP_CMP64` 用复合字面量直接构造 `struct scmp_arg_cmp`；`SCMP_CMP32` 通过 `_SCMP_MACRO_DISPATCHER` 按实参个数分派到 `_SCMP_CMP32_1` 或 `_SCMP_CMP32_2`，并把 datum 显式截断为 `uint32_t`，因此 32 位比较在进入库内部之前就丢失了高 32 位，这与 `src/db.c` 的 64 位链拆分逻辑相互独立。

## 三、动作值与 API 级别声明

### 6. 动作常量与 NOTIFY 兜底定义

原文件 `include/seccomp.h.in` L350-394：
```c
/*
 * seccomp actions
 */

/**
 * Kill the process
 */
#define SCMP_ACT_KILL_PROCESS	0x80000000U
/**
 * Kill the thread
 */
#define SCMP_ACT_KILL_THREAD	0x00000000U
/**
 * Kill the thread, defined for backward compatibility
 */
#define SCMP_ACT_KILL		SCMP_ACT_KILL_THREAD
/**
 * Throw a SIGSYS signal
 */
#define SCMP_ACT_TRAP		0x00030000U
/**
 * Notifies userspace
 */
#define SCMP_ACT_NOTIFY	 	0x7fc00000U
/**
 * Return the specified error code
 */
#define SCMP_ACT_ERRNO(x)	(0x00050000U | ((x) & 0x0000ffffU))
/**
 * Notify a tracing process with the specified value
 */
#define SCMP_ACT_TRACE(x)	(0x7ff00000U | ((x) & 0x0000ffffU))
/**
 * Allow the syscall to be executed after the action has been logged
 */
#define SCMP_ACT_LOG		0x7ffc0000U
/**
 * Allow the syscall to be executed
 */
#define SCMP_ACT_ALLOW		0x7fff0000U

/* SECCOMP_RET_USER_NOTIF was added in kernel v5.0. */
#ifndef SECCOMP_RET_USER_NOTIF
#define SECCOMP_RET_USER_NOTIF	0x7fc00000U

```

动作值与内核 `SECCOMP_RET_*` 一一对应：`SCMP_ACT_KILL_PROCESS` 为 `0x80000000U`、`SCMP_ACT_KILL_THREAD` 为 `0x00000000U`（`SCMP_ACT_KILL` 是其向后兼容别名）、`SCMP_ACT_TRAP` 为 `0x00030000U`、`SCMP_ACT_NOTIFY` 为 `0x7fc00000U`、`SCMP_ACT_ERRNO(x)` 为 `0x00050000U | (x & 0xffff)`、`SCMP_ACT_TRACE(x)` 为 `0x7ff00000U | (x & 0xffff)`、`SCMP_ACT_LOG` 为 `0x7ffc0000U`、`SCMP_ACT_ALLOW` 为 `0x7fff0000U`。数值越小越严格，`doc/man/man3/seccomp_load.3` L32-39 说明多过滤器叠加时取动作值最低者。文件在 `SECCOMP_RET_USER_NOTIF` 未定义时给出 `0x7fc00000U` 与 `struct seccomp_notif` 兜底定义，这使库可以在缺少新内核头文件的环境下编译。

### 7. seccomp_api_get 的缓存语义与 0～7 级定义

原文件 `include/seccomp.h.in` L425-448：
```c
 *
 * This function returns an API level value indicating the current supported
 * functionality.  It is important to note that this level of support is
 * determined at runtime and therefore can change based on the running kernel
 * and system configuration (e.g. any previously loaded seccomp filters).  This
 * function can be called multiple times, but it only queries the system the
 * first time it is called, the API level is cached and used in subsequent
 * calls.
 *
 * The current API levels are described below:
 *  0 : reserved
 *  1 : base level
 *  2 : support for the SCMP_FLTATR_CTL_TSYNC filter attribute
 *      uses the seccomp(2) syscall instead of the prctl(2) syscall
 *  3 : support for the SCMP_FLTATR_CTL_LOG filter attribute
 *      support for the SCMP_ACT_LOG action
 *      support for the SCMP_ACT_KILL_PROCESS action
 *  4 : support for the SCMP_FLTATR_CTL_SSB filter attribute
 *  5 : support for the SCMP_ACT_NOTIFY action and notify APIs
 *  6 : support the simultaneous use of SCMP_FLTATR_CTL_TSYNC and notify APIs
 *  7 : support for the SCMP_FLTATR_CTL_WAITKILL filter attribute
 *
 */
unsigned int seccomp_api_get(void);
```

注释明确 API 级别在运行时探测、首次调用后缓存，后续调用不再查询系统，因此同一进程内级别不会随内核状态变化。0 保留，1 为基础级，2 表示支持 `SCMP_FLTATR_CTL_TSYNC` 并改用 `seccomp(2)` 加载，3 增加 `CTL_LOG` 属性与 `SCMP_ACT_LOG`、`SCMP_ACT_KILL_PROCESS` 动作，4 增加 `CTL_SSB`，5 增加 `SCMP_ACT_NOTIFY` 与通知 API，6 表示 TSYNC 与通知 API 可同时使用，7 增加 `CTL_WAITKILL`。这七级与 `src/api.c` L161-201 的逐级探测顺序一一对应。

## 四、错误码过滤、上下文校验与 API 级别探测

### 8. 导出宏、版本结构、API 级别全局量与错误码白名单

原文件 `src/api.c` L42-97：
```c
#define API	__attribute__((visibility("default")))

const struct scmp_version library_version = {
	.major = SCMP_VER_MAJOR,
	.minor = SCMP_VER_MINOR,
	.micro = SCMP_VER_MICRO,
};

unsigned int seccomp_api_level = 0;

/**
 * Filter the error codes we send back to callers
 * @param err the error code
 *
 * We consider error codes part of our API so we want to make sure we don't
 * accidentally send an undocumented error code to our callers.  This function
 * helps with that.
 *
 */
static int _rc_filter(int err)
{
	/* pass through success values */
	if (err >= 0)
		return err;

	/* filter the error codes */
	switch (err) {
	case -EACCES:
	/* NOTE: operation is not permitted by libseccomp */
	case -ECANCELED:
	/* NOTE: kernel level error that is beyond the control of
	 *       libseccomp */
	case -EDOM:
	/* NOTE: failure due to arch/ABI */
	case -EEXIST:
	/* NOTE: operation failed due to existing rule or filter */
	case -EINVAL:
	/* NOTE: invalid input to the libseccomp API */
	case -ENOENT:
	/* NOTE: no matching entry found */
	case -ENOMEM:
	/* NOTE: unable to allocate enough memory to perform the
	 *       requested operation */
	case -EOPNOTSUPP:
	/* NOTE: operation is not supported */
	case -ERANGE:
	/* NOTE: provided buffer is too small */
	case -ESRCH:
		/* NOTE: operation failed due to multi-threading */
		return err;
	default:
		/* NOTE: this is the default "internal libseccomp error"
		 *       error code, it is our catch-all */
		return -EFAULT;
	}
}
```

`API` 宏展开为 `__attribute__((visibility("default")))`，配合 `src/Makefile.am` L64-65 的 `-fPIC -DPIC -fvisibility=hidden`，使库只导出公共符号。`library_version` 由 `SCMP_VER_*` 静态初始化，`seccomp_api_level` 初值为 0，表示尚未探测。`_rc_filter` 把负返回码限制在 `-EACCES`、`-ECANCELED`、`-EDOM`、`-EEXIST`、`-EINVAL`、`-ENOENT`、`-ENOMEM`、`-EOPNOTSUPP`、`-ERANGE`、`-ESRCH` 十个白名单内，其余一律折叠为 `-EFAULT`。这意味着调用方能观察到的错误集合是固定的，内部错误与未预期错误不可区分。

### 9. _rc_filter_sys 与 SYSRAWRC 的透传

原文件 `src/api.c` L99-125：
```c
/**
 * Filter the system error codes we send back to callers
 * @param col the filter collection
 * @param err the error code
 *
 * This is similar to _rc_filter(), but it first checks the filter attribute
 * to determine if we should be filtering the return codes.
 *
 */
static int _rc_filter_sys(struct db_filter_col *col, int err)
{
	/* pass through success values */
	if (err >= 0)
		return err;

	/* pass the return code if the SCMP_FLTATR_API_SYSRAWRC is true */
	if (db_col_attr_read(col, SCMP_FLTATR_API_SYSRAWRC))
		return err;
	return -ECANCELED;
}

/**
 * Validate a filter context
 * @param ctx the filter context
 *
 * Attempt to validate the provided filter context.  Returns zero if the
 * context is valid, negative values on failure.
```

`_rc_filter_sys` 与 `_rc_filter` 的差别在于先读 `SCMP_FLTATR_API_SYSRAWRC`：属性为真时原样返回系统错误码，否则把所有系统层失败折叠为 `-ECANCELED`。`seccomp_export_pfc` 与 `seccomp_export_bpf` 都走这条路径，`seccomp_load` 则通过 `sys_filter_load` 的 `rawrc` 参数实现同样语义。`doc/man/man3/seccomp_load.3` L60-63 也说明 SYSRAWRC 非零时可能返回额外的系统 errno，且库对此不作任何保证，因此检测侧不应把这类返回码当作稳定判据。

### 10. _syscall_valid 与 -1 系统调用

原文件 `src/api.c` L136-149：
```c
 *
 * Attempt to perform basic syscall number validation.  Returns zero of the
 * syscall appears valid, negative values on failure.
 *
 */
static int _syscall_valid(const struct db_filter_col *col, int syscall)
{
	/* syscall -1 is used by tracers to skip the syscall */
	if (col->attr.api_tskip && syscall == -1)
		return 0;
	if (syscall <= -1 && syscall >= -99)
		return -EINVAL;
	return 0;
}
```

只有在 `api_tskip` 属性为真时 `syscall == -1` 才被接受，否则 `-1` 到 `-99` 之间的负值一律返回 `-EINVAL`，这与 `include/seccomp.h.in` L896-898 把 `{-1..-99}` 标为保留伪系统调用一致。`src/arch.c` L404-424 的 `arch_syscall_rewrite` 进一步划分：`-2` 到 `-99` 判为 `-EINVAL`，`-100` 到 `-9999` 交给架构的 `syscall_rewrite` 处理，重写后仍为负则返回 `-EDOM`。两处共同构成伪系统调用号的边界，而 `-1` 的放行完全取决于 `SCMP_FLTATR_API_TSKIP`。

### 11. _seccomp_api_update 的逐级探测链

原文件 `src/api.c` L161-201：
```c
static unsigned int _seccomp_api_update(void)
{
	unsigned int level = 1;

	/* if seccomp_api_level > 0 then it's already been set, we're done */
	if (seccomp_api_level >= 1)
		return seccomp_api_level;

	/* NOTE: level 1 is the base level, start checking at 2 */

	if (sys_chk_seccomp_syscall() &&
	    sys_chk_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC) == 1)
		level = 2;

	if (level == 2 &&
	    sys_chk_seccomp_flag(SECCOMP_FILTER_FLAG_LOG) == 1 &&
	    sys_chk_seccomp_action(SCMP_ACT_LOG) == 1 &&
	    sys_chk_seccomp_action(SCMP_ACT_KILL_PROCESS) == 1)
		level = 3;

	if (level == 3 &&
	    sys_chk_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW) == 1)
		level = 4;

	if (level == 4 &&
	    sys_chk_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER) == 1 &&
	    sys_chk_seccomp_action(SCMP_ACT_NOTIFY) == 1)
		level = 5;

	if (level == 5 &&
	    sys_chk_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH) == 1)
		level = 6;

	if (level == 6 &&
	    sys_chk_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV) == 1)
		level = 7;

	/* update the stored api level and return */
	seccomp_api_level = level;
	return seccomp_api_level;
}
```

函数先在 `seccomp_api_level >= 1` 时直接返回缓存值，然后从 level 1 起逐级探测：`sys_chk_seccomp_syscall()` 加 `SECCOMP_FILTER_FLAG_TSYNC` 得 2；再加 `FLAG_LOG` 与 `SCMP_ACT_LOG`、`SCMP_ACT_KILL_PROCESS` 动作得 3；再加 `FLAG_SPEC_ALLOW` 得 4；再加 `FLAG_NEW_LISTENER` 与 `SCMP_ACT_NOTIFY` 得 5；再加 `FLAG_TSYNC_ESRCH` 得 6；再加 `FLAG_WAIT_KILLABLE_RECV` 得 7。每一级都要求前一级成立，因此级别是连续前缀语义，不会跳级，探测失败时能力位被固化在 `src/system.c` 的 `task_state` 中。

## 五、API 级别强制设置与上下文生命周期

### 12. seccomp_api_set 强制设置各级能力位

原文件 `src/api.c` L216-317：
```c
/* NOTE - function header comment in include/seccomp.h */
API int seccomp_api_set(unsigned int level)
{
	switch (level) {
	case 1:
		sys_set_seccomp_syscall(false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, false);
		sys_set_seccomp_action(SCMP_ACT_LOG, false);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, false);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     false);
		break;
	case 2:
		sys_set_seccomp_syscall(true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, false);
		sys_set_seccomp_action(SCMP_ACT_LOG, false);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, false);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     false);
		break;
	case 3:
		sys_set_seccomp_syscall(true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, false);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     false);
		break;
	case 4:
		sys_set_seccomp_syscall(true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, false);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     false);
		break;
	case 5:
		sys_set_seccomp_syscall(true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, true);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, false);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     false);
		break;
	case 6:
		sys_set_seccomp_syscall(true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, true);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     false);
		break;
	case 7:
		sys_set_seccomp_syscall(true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_LOG, true);
		sys_set_seccomp_action(SCMP_ACT_KILL_PROCESS, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_SPEC_ALLOW, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_NEW_LISTENER, true);
		sys_set_seccomp_action(SCMP_ACT_NOTIFY, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_TSYNC_ESRCH, true);
		sys_set_seccomp_flag(SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV,
				     true);
		break;
	default:
		return _rc_filter(-EINVAL);
	}

	seccomp_api_level = level;
	return _rc_filter(0);
}
```

`seccomp_api_set` 用一个大 `switch` 把 1～7 级映射为 `sys_set_seccomp_syscall`、六个 `sys_set_seccomp_flag` 与三个 `sys_set_seccomp_action` 的布尔组合，低级别会把高级别能力显式置 `false`；level 1 还额外关闭 seccomp 系统调用本身，使加载回退到 `prctl(PR_SET_SECCOMP)`。`default` 分支返回 `-EINVAL`，成功后把 `seccomp_api_level` 直接写成传入值。`include/seccomp.h.in` L450-455 明确强烈不建议使用该函数，因为它绕过运行时探测，可能让库在不支持某能力的内核上继续运行。

### 13. init、reset、release 与 merge 的上下文语义

原文件 `src/api.c` L319-373：
```c
/* NOTE - function header comment in include/seccomp.h */
API scmp_filter_ctx seccomp_init(uint32_t def_action)
{
	/* force a runtime api level detection */
	_seccomp_api_update();

	if (db_col_action_valid(NULL, def_action) < 0)
		return NULL;

	return db_col_init(def_action);
}

/* NOTE - function header comment in include/seccomp.h */
API int seccomp_reset(scmp_filter_ctx ctx, uint32_t def_action)
{
	struct db_filter_col *col = (struct db_filter_col *)ctx;

	/* a NULL filter context indicates we are resetting the global state */
	if (ctx == NULL) {
		/* reset the global state and redetermine the api level */
		sys_reset_state();
		_seccomp_api_update();
		return _rc_filter(0);
	}
	/* ensure the default action is valid */
	if (db_col_action_valid(NULL, def_action) < 0)
		return _rc_filter(-EINVAL);

	/* reset the filter */
	return _rc_filter(db_col_reset(col, def_action));
}

/* NOTE - function header comment in include/seccomp.h */
API void seccomp_release(scmp_filter_ctx ctx)
{
	db_col_release((struct db_filter_col *)ctx);
}

/* NOTE - function header comment in include/seccomp.h */
API int seccomp_merge(scmp_filter_ctx ctx_dst, scmp_filter_ctx ctx_src)
{
	struct db_filter_col *col_dst = (struct db_filter_col *)ctx_dst;
	struct db_filter_col *col_src = (struct db_filter_col *)ctx_src;

	if (db_col_valid(col_dst) || db_col_valid(col_src))
		return _rc_filter(-EINVAL);

	/* NOTE: only the default action, NNP, and TSYNC settings must match */
	if ((col_dst->attr.act_default != col_src->attr.act_default) ||
	    (col_dst->attr.nnp_enable != col_src->attr.nnp_enable) ||
	    (col_dst->attr.tsync_enable != col_src->attr.tsync_enable))
		return _rc_filter(-EINVAL);

	return _rc_filter(db_col_merge(col_dst, col_src));
}
```

`seccomp_init` 先强制调用 `_seccomp_api_update()` 再用 `db_col_action_valid(NULL, def_action)` 校验默认动作，失败返回 `NULL`；`seccomp_reset` 传入 `NULL` 时表示重置全局任务状态并重新探测 API 级别，非 `NULL` 时校验动作后重置过滤器；`seccomp_release` 直接释放上下文，不影响已经加载进内核的过滤器。`seccomp_merge` 只要求默认动作、NNP 与 TSYNC 三项一致，其余属性允许不同，合并细节在 `src/db.c` L1293-1338。

## 六、加载、规则添加与导出接口

### 14. seccomp_load 的三步路径

原文件 `src/api.c` L444-456：
```c
/* NOTE - function header comment in include/seccomp.h */
API int seccomp_load(const scmp_filter_ctx ctx)
{
	struct db_filter_col *col;
	bool rawrc;

	if (_ctx_valid(ctx))
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	rawrc = db_col_attr_read(col, SCMP_FLTATR_API_SYSRAWRC);
	return _rc_filter(sys_filter_load(col, rawrc));
}
```

`seccomp_load` 先用 `_ctx_valid` 校验上下文，再读出 `SCMP_FLTATR_API_SYSRAWRC` 作为 `rawrc`，最后把整个过滤器集合交给 `sys_filter_load`。真正的预计算、`NO_NEW_PRIVS` 设置、标志位拼装与 `seccomp(2)`/`prctl(2)` 选择都在 `src/system.c` L374-447 完成。API 层不直接接触内核调用，也不做错误码折叠以外的加工，因此 `seccomp_load` 的返回码语义完全由 `sys_filter_load` 与 `_rc_filter` 决定。

### 15. seccomp_rule_add_array 的前置校验顺序

原文件 `src/api.c` L570-595：
```c
/* NOTE - function header comment in include/seccomp.h */
API int seccomp_rule_add_array(scmp_filter_ctx ctx,
			       uint32_t action, int syscall,
			       unsigned int arg_cnt,
			       const struct scmp_arg_cmp *arg_array)
{
	int rc;
	struct db_filter_col *col = (struct db_filter_col *)ctx;

	if (arg_cnt > ARG_COUNT_MAX)
		return _rc_filter(-EINVAL);
	if (arg_cnt > 0 && arg_array == NULL)
		return _rc_filter(-EINVAL);

	if (db_col_valid(col) || _syscall_valid(col, syscall))
		return _rc_filter(-EINVAL);

	rc = db_col_action_valid(col, action);
	if (rc < 0)
		return _rc_filter(rc);
	if (action == col->attr.act_default)
		return _rc_filter(-EACCES);

	return _rc_filter(db_col_rule_add(col, 0, action,
					  syscall, arg_cnt, arg_array));
}
```

校验顺序固定：`arg_cnt` 超过 `ARG_COUNT_MAX` 返回 `-EINVAL`；`arg_cnt` 大于 0 但 `arg_array` 为 `NULL` 返回 `-EINVAL`；上下文无效或系统调用号非法返回 `-EINVAL`；动作非法时透传 `db_col_action_valid` 的错误码；动作等于过滤器默认动作返回 `-EACCES`；最后才进入 `db_col_rule_add(col, 0, ...)`，第二个参数 0 表示非严格模式。动作与默认动作相同时返回 `-EACCES` 而不是 `-EEXIST`，对应 `doc/man/man3/seccomp_rule_add.3` L334-337 描述的规则与过滤器冲突情形。

### 16. seccomp_rule_add_exact_array 的多架构限制

原文件 `src/api.c` L620-648：
```c
/* NOTE - function header comment in include/seccomp.h */
API int seccomp_rule_add_exact_array(scmp_filter_ctx ctx,
				     uint32_t action, int syscall,
				     unsigned int arg_cnt,
				     const struct scmp_arg_cmp *arg_array)
{
	int rc;
	struct db_filter_col *col = (struct db_filter_col *)ctx;

	if (arg_cnt > ARG_COUNT_MAX)
		return _rc_filter(-EINVAL);
	if (arg_cnt > 0 && arg_array == NULL)
		return _rc_filter(-EINVAL);

	if (db_col_valid(col) || _syscall_valid(col, syscall))
		return _rc_filter(-EINVAL);

	rc = db_col_action_valid(col, action);
	if (rc < 0)
		return _rc_filter(rc);
	if (action == col->attr.act_default)
		return _rc_filter(-EACCES);

	if (col->filter_cnt > 1)
		return _rc_filter(-EOPNOTSUPP);

	return _rc_filter(db_col_rule_add(col, 1, action,
					  syscall, arg_cnt, arg_array));
}
```

与非 exact 版本相比，exact 版本多做一次 `col->filter_cnt > 1` 的检查，命中即返回 `-EOPNOTSUPP`，因为严格模式要求规则原样落到每个架构过滤器上，而多架构集合中系统调用号可能需要按架构重写或拆分。`doc/man/man3/seccomp_rule_add.3` L143-144 也说明在多架构过滤器中为某个架构不存在的系统调用添加规则是错误。其余校验顺序与 `seccomp_rule_add_array` 完全一致，第二个参数 1 表示严格模式。

### 17. PFC/BPF 导出与内存缓冲导出

原文件 `src/api.c` L731-794：
```c
/* NOTE - function header comment in include/seccomp.h */
API int seccomp_export_pfc(const scmp_filter_ctx ctx, int fd)
{
	int rc;
	struct db_filter_col *col;

	if (_ctx_valid(ctx))
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	rc = gen_pfc_generate(col, fd);
	return _rc_filter_sys(col, rc);
}

/* NOTE - function header comment in include/seccomp.h */
API int seccomp_export_bpf(const scmp_filter_ctx ctx, int fd)
{
	int rc;
	struct db_filter_col *col;
	struct bpf_program *program;

	if (_ctx_valid(ctx))
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	rc = db_col_precompute(col);
	if (rc < 0)
		return _rc_filter(rc);
	program = col->prgm_bpf;
	rc = write(fd, program->blks, BPF_PGM_SIZE(program));
	if (rc < 0)
		return _rc_filter_sys(col, -errno);

	return 0;
}

/* NOTE - function header comment in include/seccomp.h */
API int seccomp_export_bpf_mem(const scmp_filter_ctx ctx, void *buf,
			       size_t *len)
{
	int rc;
	struct db_filter_col *col;
	struct bpf_program *program;

	if (_ctx_valid(ctx) || !len)
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	rc = db_col_precompute(col);
	if (rc < 0)
		return _rc_filter(rc);
	program = col->prgm_bpf;

	if (buf) {
		/* If we have a big enough buffer, write the program. */
		if (BPF_PGM_SIZE(program) > *len)
			rc = _rc_filter(-ERANGE);
		else
			memcpy(buf, program->blks, BPF_PGM_SIZE(program));
	}
	*len = BPF_PGM_SIZE(program);

	return rc;
}
```

`seccomp_export_pfc` 直接调用 `gen_pfc_generate` 并用 `_rc_filter_sys` 折叠错误；`seccomp_export_bpf` 先 `db_col_precompute` 再用 `write()` 把 `program->blks` 写出 `BPF_PGM_SIZE(program)` 字节，失败走 `_rc_filter_sys`。`seccomp_export_bpf_mem` 允许 `buf` 为 `NULL`，此时只回写所需长度；缓冲不足返回 `-ERANGE` 并仍然回写 `*len`，调用方可以据此重新分配。这一「先问长度再拷贝」的约定与 2.6.1 变更日志中修复的多余字节拷贝问题相关。

## 七、事务与预计算接口

### 18. 事务三接口与 seccomp_precompute

原文件 `src/api.c` L796-845：
```c
/* NOTE - function header comment in include/seccomp.h */
API int seccomp_transaction_start(const scmp_filter_ctx ctx)
{
	int rc;
	struct db_filter_col *col;

	if (_ctx_valid(ctx))
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	rc = db_col_transaction_start(col, true);
	return _rc_filter(rc);
}

/* NOTE - function header comment in include/seccomp.h */
API void seccomp_transaction_reject(const scmp_filter_ctx ctx)
{
	struct db_filter_col *col;

	if (_ctx_valid(ctx))
		return;
	col = (struct db_filter_col *)ctx;

	db_col_transaction_abort(col, true);
}

/* NOTE - function header comment in include/seccomp.h */
API int seccomp_transaction_commit(const scmp_filter_ctx ctx)
{
	struct db_filter_col *col;

	if (_ctx_valid(ctx))
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	db_col_transaction_commit(col, true);
	return _rc_filter(0);
}

/* NOTE - function header comment in include/seccomp.h */
API int seccomp_precompute(const scmp_filter_ctx ctx)
{
	struct db_filter_col *col;

	if (_ctx_valid(ctx))
		return _rc_filter(-EINVAL);
	col = (struct db_filter_col *)ctx;

	return _rc_filter(db_col_precompute(col));
}
```

`seccomp_transaction_start` 与 `seccomp_transaction_commit` 都以 `user = true` 调用 `db_col_*` 版本并把结果过 `_rc_filter`；`seccomp_transaction_reject` 返回 `void`，上下文非法时直接返回。`seccomp_precompute` 只是 `db_col_precompute` 的薄封装。`src/db.c` 中 `user` 标志用于区分用户事务与 `db_col_rule_add` 内部的隐式事务，`db_col_transaction_abort` 与 `db_col_transaction_commit` 都会在 `snap->user != user` 时直接返回，因此两类快照不会互相中止或提交。

## 八、内部数据结构

### 19. db_api_arg、规则链表与参数链树节点

原文件 `src/db.h` L36-85：
```c
struct db_api_arg {
	unsigned int arg;
	enum scmp_compare op;
	scmp_datum_t mask;
	scmp_datum_t datum;

	bool valid;
};

struct db_api_rule_list {
	uint32_t action;
	int syscall;
	bool strict;
	struct db_api_arg args[ARG_COUNT_MAX];

	struct db_api_rule_list *prev, *next;
};

struct db_arg_chain_tree {
	/* argument number (a0 = 0, a1 = 1, etc.) */
	unsigned int arg;
	/* true to indicate this is the high 32-bit word of a 64-bit value */
	bool arg_h_flg;
	/* argument bpf offset */
	unsigned int arg_offset;

	/* comparison operator */
	enum scmp_compare op;
	enum scmp_compare op_orig;
	/* syscall argument value */
	uint32_t mask;
	uint32_t datum;
	scmp_datum_t datum_full;

	/* actions */
	bool act_t_flg;
	bool act_f_flg;
	uint32_t act_t;
	uint32_t act_f;

	/* list of nodes on this level */
	struct db_arg_chain_tree *lvl_prv, *lvl_nxt;

	/* next node in the chain */
	struct db_arg_chain_tree *nxt_t;
	struct db_arg_chain_tree *nxt_f;

	unsigned int refcnt;
};
#define ARG_MASK_MAX		((uint32_t)-1)
```

`db_api_arg` 把 API 层的比较拆成 `arg`、`op`、`mask`、`datum` 与 `valid` 五个字段，是规则重放的最小单元；`db_api_rule_list` 保存 `action`、`syscall`、`strict` 与最多 `ARG_COUNT_MAX` 个参数，事务快照正是重放这张链表来重建过滤器。`db_arg_chain_tree` 是生成后的链树节点，`arg_h_flg` 标记是否为 64 位值的高 32 位，`arg_offset` 是 BPF 偏移，`datum_full` 保留完整 64 位值用于 GT/GE 与 LT/LE 的动作修正，`refcnt` 支持同一节点被多条链共享。`ARG_MASK_MAX` 定义为 `((uint32_t)-1)`。

### 20. db_sys_list 优先级与过滤器属性结构

原文件 `src/db.h` L87-129：
```c
struct db_sys_list {
	/* native syscall number */
	unsigned int num;

	/* priority - higher is better */
	unsigned int priority;

	/* the argument chain heads */
	struct db_arg_chain_tree *chains;
	unsigned int node_cnt;

	/* action in the case of no argument chains */
	uint32_t action;

	struct db_sys_list *next;
	/* temporary use only by the BPF generator */
	struct db_sys_list *pri_prv, *pri_nxt;

	bool valid;
};

struct db_filter_attr {
	/* action to take if we don't match an explicit allow/deny */
	uint32_t act_default;
	/* action to take if we don't match the architecture */
	uint32_t act_badarch;
	/* NO_NEW_PRIVS related attributes */
	uint32_t nnp_enable;
	/* SECCOMP_FILTER_FLAG_TSYNC related attributes */
	uint32_t tsync_enable;
	/* allow rules with a -1 syscall value */
	uint32_t api_tskip;
	/* SECCOMP_FILTER_FLAG_LOG related attributes */
	uint32_t log_enable;
	/* SPEC_ALLOW related attributes */
	uint32_t spec_allow;
	/* SCMP_FLTATR_CTL_OPTIMIZE related attributes */
	uint32_t optimize;
	/* return the raw system return codes */
	uint32_t api_sysrawrc;
	/* request SECCOMP_FILTER_FLAG_WAIT_KILLABLE_RECV */
	uint32_t wait_killable_recv;
};
```

`db_sys_list` 以 `num`、`priority`、`chains`、`node_cnt`、`action`、`valid` 组织单个系统调用的过滤条目，`pri_prv`/`pri_nxt` 仅供 BPF 生成阶段排序使用，不属于规则本身。`db_filter_attr` 与头文件的十个属性一一对应：`act_default`、`act_badarch`、`nnp_enable`、`tsync_enable`、`api_tskip`、`log_enable`、`spec_allow`、`optimize`、`api_sysrawrc`、`wait_killable_recv` 全部是 `uint32_t`，属性写入的具体校验在 `src/db.c` L1444-1529 的 `db_col_attr_set` 中完成。

### 21. db_filter、事务快照与过滤器集合

原文件 `src/db.h` L131-173：
```c
struct db_filter {
	/* target architecture */
	const struct arch_def *arch;

	/* syscall filters, kept as a sorted single-linked list */
	struct db_sys_list *syscalls;
	unsigned int syscall_cnt;

	/* list of rules used to build the filters, kept in order */
	struct db_api_rule_list *rules;
};

struct db_filter_snap {
	/* individual filters */
	struct db_filter **filters;
	unsigned int filter_cnt;
	bool shadow;
	bool user;

	struct db_filter_snap *next;
};

struct db_filter_col {
	/* verification / state */
	int state;

	/* attributes */
	struct db_filter_attr attr;

	/* individual filters */
	int endian;
	struct db_filter **filters;
	unsigned int filter_cnt;

	/* transaction snapshots */
	struct db_filter_snap *snapshots;

	/* userspace notification */
	bool notify_used;

	/* precomputed programs */
	struct bpf_program *prgm_bpf;
};
```

`db_filter` 是单架构的规则库，保存 `arch`、有序的 `syscalls` 链表、`syscall_cnt` 与可重放的 `rules` 链表；`db_filter_snap` 是事务快照，`shadow` 表示由上一次 commit 留下的影子副本，`user` 区分用户事务与内部事务；`db_filter_col` 是对外的集合对象，`state` 用于有效性魔数校验，`endian` 记录字节序，`notify_used` 记录是否用过 NOTIFY，`prgm_bpf` 缓存预计算的 BPF 程序。这三层结构决定了规则可以重放、事务可以回滚、预计算可以失效。

## 九、手册页声明与实现差异

### 22. 手册页的属性语义与默认值（上）

原文件 `doc/man/man3/seccomp_attr_set.3` L43-102：
```text
Valid
.I attr
values are as follows:
.TP
.B SCMP_FLTATR_ACT_DEFAULT
The default filter action as specified in the call to
.BR seccomp_init (3)
or
.BR seccomp_reset (3).
This attribute is read-only.
.TP
.B SCMP_FLTATR_ACT_BADARCH
The filter action taken when the loaded filter does not match the architecture
of the executing application.  Defaults to the
.B SCMP_ACT_KILL
action.
.TP
.B SCMP_FLTATR_CTL_NNP
A flag to specify if the NO_NEW_PRIVS functionality should be enabled before
loading the seccomp filter into the kernel.  Setting this to off
.RI ( value
== 0) results in no action, meaning that loading the seccomp filter into the
kernel will fail if CAP_SYS_ADMIN is missing and NO_NEW_PRIVS has not been
externally set.  Defaults to on
.RI ( value
== 1).
.TP
.B SCMP_FLTATR_CTL_TSYNC
A flag to specify if the kernel should attempt to synchronize the filters
across all threads on
.BR seccomp_load (3).
If the kernel is unable to synchronize all of the thread then the load
operation will fail.  This flag is only available on Linux Kernel 3.17 or
greater; attempting to enable this flag on earlier kernels will result in an
error being returned.  Defaults to off
.RI ( value
== 0).
.TP
.B SCMP_FLTATR_API_TSKIP
A flag to specify if libseccomp should allow filter rules to be created for
the -1 syscall.  The -1 syscall value can be used by tracer programs to skip
specific syscall invocations, see
.BR seccomp (2)
for more information.  Defaults to off
.RI ( value
== 0).
.TP
.B SCMP_FLTATR_CTL_LOG
A flag to specify if the kernel should log all filter actions taken except for
the
.BR SCMP_ACT_ALLOW
action. Defaults to off
.RI ( value
== 0).
.TP
.B SCMP_FLTATR_CTL_SSB
A flag to disable Speculative Store Bypass mitigations for this filter.
Defaults to off
.RI ( value
== 0).
```

手册页逐条给出默认值：`SCMP_FLTATR_ACT_DEFAULT` 只读、`ACT_BADARCH` 默认 `SCMP_ACT_KILL`、`CTL_NNP` 默认 1、`CTL_TSYNC` 默认 0 且需要 3.17 及以上内核、`API_TSKIP` 默认 0、`CTL_LOG` 默认 0、`CTL_SSB` 默认 0。NNP 关闭时若缺少 `CAP_SYS_ADMIN` 且未在外部设置 `NO_NEW_PRIVS`，加载会失败，这一约束来自 `src/system.c` L387-391 的 `prctl(PR_SET_NO_NEW_PRIVS, 1, ...)` 调用。手册页用 troff 宏排版，因此这里的「默认值」是文档声明，与代码中的实际赋值需分开核对。

### 23. 手册页的优化级别与 SYSRAWRC/WAITKILL（下）

原文件 `doc/man/man3/seccomp_attr_set.3` L103-141：
```text
.TP
.B SCMP_FLTATR_CTL_OPTIMIZE
A flag to specify the optimization level of the seccomp filter.  By default
libseccomp generates a set of sequential \'if\' statements for each rule in
the filter.
.BR seccomp_syscall_priority (3)
can be used to prioritize the order for the default cause.  The binary tree
optimization sorts by syscall numbers and generates consistent
.BR O(log\ n)
filter traversal for every rule in the filter.  The binary tree may be
advantageous for large filters.  Note that
.BR seccomp_syscall_priority (3)
is ignored when SCMP_FLTATR_CTL_OPTIMIZE == 2.
.RS
.P
The different optimization levels are described below:
.TP
.B 0
Reserved value, not currently used.
.TP
.B 1
Rules sorted by priority and complexity (DEFAULT).
.TP
.B 2
Binary tree sorted by syscall number.
.RE
.TP
.B SCMP_FLTATR_API_SYSRAWRC
A flag to specify if libseccomp should pass system error codes back to the
caller instead of the default -ECANCELED.  Defaults to off
.RI ( value
== 0).
.TP
.B SCMP_FLTATR_CTL_WAITKILL
A flag to specify if libseccomp should request wait killable semantics when
possible.  Defaults to off
.RI ( value
== 0).
.\" //////////////////////////////////////////////////////////////////////////
```

`CTL_OPTIMIZE` 的 0 为保留值、1 为默认（按优先级与复杂度排序）、2 为按系统调用号的二叉树并忽略 `seccomp_syscall_priority`；`API_SYSRAWRC` 默认 0，`CTL_WAITKILL` 默认 0。手册页写二叉树对大型过滤器更有利，并说明默认情况下库为每条规则生成顺序 if 语句。`src/db.c` L1505-1516 的实现只接受 1 和 2，传入 0 会返回 `-EOPNOTSUPP`，与手册页0 为保留值的表述一致。

### 24. 返回码列表与 -EEXIST 的表述差异

原文件 `doc/man/man3/seccomp_attr_set.3` L142-158：
```text
.SH RETURN VALUE
.\" //////////////////////////////////////////////////////////////////////////
Returns zero on success or one of the following error codes on
failure:
.TP
.B -EACCES
Setting the attribute with the given value is not allowed.
.TP
.B -EEXIST
The attribute does not exist.
.TP
.B -EINVAL
Invalid input, either the context or architecture token is invalid.
.TP
.B -EOPNOTSUPP
The library doesn't support the particular operation.
.\" //////////////////////////////////////////////////////////////////////////
```

手册页列出 `-EACCES`、`-EEXIST`、`-EINVAL`、`-EOPNOTSUPP` 四个返回码，并把 `-EEXIST` 描述为The attribute does not exist。而 `src/db.c` L1523-1525 的 `db_col_attr_set` 在未知属性时返回 `-EINVAL`，只有 `SCMP_FLTATR_ACT_DEFAULT` 只读返回 `-EACCES`、各能力位内核不支持返回 `-EOPNOTSUPP`。这里只登记文档与实现的表述差异，不作裁定；`seccomp_attr_get` 侧的 `db_col_attr_get` 同样对未知属性返回 `-EINVAL`。

### 25. API 级别手册页与缓存说明

原文件 `doc/man/man3/seccomp_api_get.3` L20-66：
```text
.P
The
.BR seccomp_api_get ()
function returns an integer representing the functionality ("API level")
provided by the current running kernel.  It is important to note that while
.BR seccomp_api_get ()
can be called multiple times, the kernel is only probed the first time to see
what functionality is supported, all following calls to
.BR seccomp_api_get ()
return a cached value.
.P
The
.BR seccomp_api_set ()
function allows callers to force the API level to the provided value; however,
this is almost always a bad idea and use of this function is strongly
discouraged.
.P
The different API level values are described below:
.TP
.B 0
Reserved value, not currently used.
.TP
.B 1
Base level support.
.TP
.B 2
The SCMP_FLTATR_CTL_TSYNC filter attribute is supported and libseccomp uses
the
.BR seccomp(2)
syscall to load the seccomp filter into the kernel.
.TP
.B 3
The SCMP_FLTATR_CTL_LOG filter attribute and the SCMP_ACT_LOG action are
supported.
.TP
.B 4
The SCMP_FLTATR_CTL_SSB filter attribute is supported.
.TP
.B 5
The SCMP_ACT_NOTIFY action and the notify APIs are supported.
.TP
.B 6
The simultaneous use of SCMP_FLTATR_CTL_TSYNC and the notify APIs are supported.
.TP
.B 7
The SCMP_FLTATR_CTL_WAITKILL filter attribute is supported.
.\" //////////////////////////////////////////////////////////////////////////
```

手册页复述了只在第一次调用时探测内核、之后返回缓存值，并给出 0～7 的含义，与 `include/seccomp.h.in` L425-448 的注释和 `src/api.c` L161-201 的探测链一致。第 2 级特别说明 libseccomp 会改用 `seccomp(2)` 而不是 `prctl(2)` 加载过滤器，对应 `src/system.c` L398 与 L437-438 的两条分支；第 6 级说明 TSYNC 与通知 API 可同时使用，对应 `src/db.c` L1265-1281 中对 `SECCOMP_FILTER_FLAG_TSYNC_ESRCH` 的检查。

### 26. init/reset 语义与 fork 后的全局状态

原文件 `doc/man/man3/seccomp_init.3` L22-55：
```text
.P
The
.BR seccomp_init ()
and
.BR seccomp_reset ()
functions (re)initialize the internal seccomp filter state, prepares it for
use, and sets the default action based on the
.I def_action
parameter.  The
.BR seccomp_init ()
function must be called before any other libseccomp functions as the rest
of the library API will fail if the filter context is not initialized properly.
The
.BR seccomp_reset ()
function releases the existing filter context state before reinitializing it
and can only be called after a call to
.BR seccomp_init ()
has succeeded.  If
.BR seccomp_reset ()
is called with a NULL filter, it resets the library's global task state,
including any notification file descriptors retrieved by
.BR seccomp_notify_fd (3).
Normally this is not needed, but it may be required to continue using the
library after a
.BR fork ()
or
.BR clone ()
call to ensure the API level and user notification state is properly reset.
.P
When the caller is finished configuring the seccomp filter and has loaded it
into the kernel, the caller should call
.BR seccomp_release (3)
to release all of the filter context state.
.P
```

手册页说明 `seccomp_init` 必须先于其它 API 调用，`seccomp_reset` 会先释放再重建上下文；传入 `NULL` 时重置库的全局任务状态，包括 `seccomp_notify_fd` 取得的通知文件描述符，`fork()` 或 `clone()` 之后可能需要这样做以确保 API 级别与通知状态正确。`src/system.c` L86-103 的 `sys_reset_state` 会关闭 `notify_fd` 并把各能力位重置为 -1，但没有重置 `sup_flag_wait_kill` 字段，这一静态观察登记在 [机制与源码拆解.md](../机制与源码拆解.md) 的相关章节。
