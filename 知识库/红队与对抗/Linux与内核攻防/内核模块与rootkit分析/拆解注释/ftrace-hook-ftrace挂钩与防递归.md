# ftrace-hook：用 ftrace 重定向 `%rip` 挂钩 `sys_clone`/`sys_execve`

本文只做静态注释，绑定 `上游原文/ftrace-hook/ftrace_hook.c` 的实际行号。代码块是上游原文的节选（标题标出源行范围），保留语句未改动，`// ...` 表示删去中间行；代码块外段落是补写说明。完整原文见 [ftrace_hook.c](../上游原文/ftrace-hook/ftrace_hook.c)。上游 GPL-2.0（`LICENSE`），`MODULE_LICENSE("GPL")`（`ftrace_hook.c:21`），提交 `ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8`。**未编译，未加载，未执行。**

## 1. 符号解析：kprobe 当符号表用（≥5.7）

原文摘录，`ftrace_hook.c:23-41`：

```c
#if LINUX_VERSION_CODE >= KERNEL_VERSION(5,7,0)
static unsigned long lookup_name(const char *name)
{
	struct kprobe kp = {
		.symbol_name = name
	};
	unsigned long retval;

	if (register_kprobe(&kp) < 0) return 0;
	retval = (unsigned long) kp.addr;
	unregister_kprobe(&kp);
	return retval;
}
#else
static unsigned long lookup_name(const char *name)
{
	return kallsyms_lookup_name(name);
}
#endif
```

注释：

- 5.7 起 `kallsyms_lookup_name()` 不再导出给模块，示例用 `register_kprobe()` 按 `symbol_name` 解析地址（内核侧 `kernel/kprobes.c:70-74` 的 `kprobe_lookup_name()` 最终调 `kallsyms_lookup_name()`，`register_kprobe()` 在 `kprobes.c:1625` 起，经 `_kprobe_addr()` 解析 `symbol_name`）。与 Diamorphine 的 `resolve_sym` 同一手法。
- 注册后立即 `unregister_kprobe()`，`/sys/kernel/debug/kprobes/list` 不留条目——kprobe 被当作符号表“借用”而不是探测点。
- 挂钩的目标不是符号名字符串本身，而是 `lookup_name(hook->name)` 返回的内核地址（见 `fh_resolve_hook_address`）。

## 2. 数据结构与地址解析

原文摘录，`ftrace_hook.c:80-105`：

```c
struct ftrace_hook {
	const char *name;
	void *function;
	void *original;

	unsigned long address;
	struct ftrace_ops ops;
};

static int fh_resolve_hook_address(struct ftrace_hook *hook)
{
	hook->address = lookup_name(hook->name);

	if (!hook->address) {
		pr_debug("unresolved symbol: %s\n", hook->name);
		return -ENOENT;
	}

#if USE_FENTRY_OFFSET
	*((unsigned long*) hook->original) = hook->address + MCOUNT_INSN_SIZE;
#else
	*((unsigned long*) hook->original) = hook->address;
#endif

	return 0;
}
```

注释：

- `struct ftrace_hook` 把“符号名 / 替换函数 / 保存原地址的位置 / 解析后的内核地址 / `ftrace_ops`”绑在一起（`ftrace_hook.c:80-87`）。使用方只填 `name`、`function`、`original` 三项（注释 `63-78`）。
- `USE_FENTRY_OFFSET` 为 `0`（`ftrace_hook.c:61`），选择“检测递归”路线而非“跳过 ftrace 调用”路线，因此 `*original = address`（`101`）：调用方直接跳回被挂钩函数的入口。

## 3. 防递归：用返回地址是否落在本模块判断

原文摘录，`ftrace_hook.c:107-119`：

```c
static void notrace fh_ftrace_thunk(unsigned long ip, unsigned long parent_ip,
		struct ftrace_ops *ops, struct ftrace_regs *fregs)
{
	struct pt_regs *regs = ftrace_get_regs(fregs);
	struct ftrace_hook *hook = container_of(ops, struct ftrace_hook, ops);

#if USE_FENTRY_OFFSET
	regs->ip = (unsigned long)hook->function;
#else
	if (!within_module(parent_ip, THIS_MODULE))
		regs->ip = (unsigned long)hook->function;
#endif
}
```

注释：

- `notrace` 修饰回调自身，避免回调被 ftrace 再次插桩造成死循环。
- 用 `parent_ip`（调用被挂钩函数的返回地址）是否落在本模块的地址范围内（`within_module(parent_ip, THIS_MODULE)`）判断“是不是我们自己调的”：本模块内调用原函数时放行（不再重定向），外部调用才改 `regs->ip` 指向替换函数。这是“基于返回地址的递归检测”路线，`ftrace_hook.c:56-60` 的注释写明另一种是 `USE_FENTRY_OFFSET=1` 跳过 ftrace 调用。
- 头文件依赖 `#pragma GCC optimize("-fno-optimize-sibling-calls")`（`ftrace_hook.c:237`），禁用尾调用优化，否则返回地址被覆盖导致递归检测失效（注释 `232-235`）。
- 观测点：`regs->ip` 被改写属“修改指令指针”，内核 `ftrace.c` 只在特定 flag 下允许（见第 4 节 `IPMODIFY`）。

## 4. 安装钩子：`IPMODIFY` + 按 IP 过滤 + 注册

原文摘录，`ftrace_hook.c:127-160`：

```c
int fh_install_hook(struct ftrace_hook *hook)
{
	int err;

	err = fh_resolve_hook_address(hook);
	if (err)
		return err;

	/*
	 * We're going to modify %rip register so we'll need IPMODIFY flag
	 * and SAVE_REGS as its prerequisite. ftrace's anti-recursion guard
	 * is useless if we change %rip so disable it with RECURSION.
	 * We'll perform our own checks for trace function reentry.
	 */
	hook->ops.func = fh_ftrace_thunk;
	hook->ops.flags = FTRACE_OPS_FL_SAVE_REGS
	                | FTRACE_OPS_FL_RECURSION
	                | FTRACE_OPS_FL_IPMODIFY;

	err = ftrace_set_filter_ip(&hook->ops, hook->address, 0, 0);
	if (err) {
		pr_debug("ftrace_set_filter_ip() failed: %d\n", err);
		return err;
	}

	err = register_ftrace_function(&hook->ops);
	if (err) {
		pr_debug("register_ftrace_function() failed: %d\n", err);
		ftrace_set_filter_ip(&hook->ops, hook->address, 1, 0);
		return err;
	}

	return 0;
}
```

注释：

- 三个 flag 的因果在注释 `135-140` 写得很直白：改 `%rip` 需要 `FTRACE_OPS_FL_IPMODIFY`，它是“修改入口点”（IP modify，代替普通 trace 只记录）的能力位；`SAVE_REGS` 是其先决条件（需要拿到 `pt_regs` 改 `ip`）；`RECURSION` 关闭 ftrace 自带防递归保护，因为改 `%rip` 后自带保护不再匹配，改由第 3 节的 `within_module` 自己查。
- `ftrace_set_filter_ip(&hook->ops, hook->address, 0, 0)`（`146`，`remove=0`）：把跟踪范围收窄到单个内核地址，而不是全内核 trace。
- `register_ftrace_function(&hook->ops)`（`152`）注册；失败时回滚 `ftrace_set_filter_ip(..., 1, 0)`（`155`）。
- 内核侧依据：`kernel/trace/ftrace.c:6153` 的 `ftrace_set_filter_ip()`、`8574` 的 `register_ftrace_function()`；`FTRACE_OPS_FL_IPMODIFY` 在 `ftrace.c:1477`、`1986`、`7200` 等位置有校验（`7200` 处 `WARN_ON_ONCE(ops->flags & FTRACE_OPS_FL_IPMODIFY)` 针对不允许 IPMODIFY 的路径），`8448`/`8495` 是注册路径对 flag 的检查。也就是说**没有任何 ftrace 列表登记可隐藏**：钩子挂上后就是 ftrace 框架内的合法 `ftrace_ops`。
- 与 kprobe 的对照：`ftrace-hook` 不需要改 `sys_call_table`、不改 `.text` 立即数——`ftrace_set_filter_ip` + `register_ftrace_function` 让内核自己把目标函数入口 `patch` 成跳往 `ftrace_caller`，属于内核合法机制；因此“只读页完整性”“`sys_call_table` 对照”都看不出，只能看 ftrace 的注册状态或其副作用。

## 5. 卸载钩子

原文摘录，`ftrace_hook.c:166-179`：

```c
void fh_remove_hook(struct ftrace_hook *hook)
{
	int err;

	err = unregister_ftrace_function(&hook->ops);
	if (err) {
		pr_debug("unregister_ftrace_function() failed: %d\n", err);
	}

	err = ftrace_set_filter_ip(&hook->ops, hook->address, 1, 0);
	if (err) {
		pr_debug("ftrace_set_filter_ip() failed: %d\n", err);
	}
}
```

注释：

- 先 `unregister_ftrace_function()`（`170`），再 `ftrace_set_filter_ip(..., 1, 0)`（`175`，`remove=1`）把该 IP 从过滤器里摘掉；顺序与安装相反。返回错误只打 `pr_debug` 不报错——卸载时不阻塞。
- 批量安装/卸载在 `190-222`：中途失败会把已装的前 `i` 个依次 `fh_remove_hook`（`203-206`）。

## 6. 示例挂钩：`pt_regs` 版系统调用桩

原文摘录，`ftrace_hook.c:228-230`、`240-275`（节选）：

```c
#if defined(CONFIG_X86_64) && (LINUX_VERSION_CODE >= KERNEL_VERSION(4,17,0))
#define PTREGS_SYSCALL_STUBS 1
#endif
...
#ifdef PTREGS_SYSCALL_STUBS
static asmlinkage long (*real_sys_clone)(struct pt_regs *regs);

static asmlinkage long fh_sys_clone(struct pt_regs *regs)
{
	long ret;

	pr_info("clone() before\n");

	ret = real_sys_clone(regs);

	pr_info("clone() after: %ld\n", ret);

	return ret;
}
```

注释：

- 4.17 起 x86_64 的系统调用桩改成 `asmlinkage long __x64_sys_xxx(const struct pt_regs *)` 形式（`PTREGS_SYSCALL_STUBS`，`228-230`）；`SYSCALL_NAME(name)` 因而拼成 `"__x64_" name`（`ftrace_hook.c:343-347`）。这解释了为何 `demo_hooks` 里写 `"sys_clone"`、`"sys_execve"`（`356-359`），`HOOK` 宏展开后名字是 `__x64_sys_clone`、`__x64_sys_execve`——ftrace 的过滤器按这一新名字匹配。
- 替换函数签名必须与原函数一致；调用 `real_sys_clone(regs)` 即“放行到原函数”：`*original` 指向 `hook->address`（原入口），但此时入口已被 ftrace 修改，`USE_FENTRY_OFFSET=0` 的 `within_module` 判断在模块内调用时放行，才能绕开再次挂钩。

## 7. `execve` 挂钩与文件名复制

原文摘录，`ftrace_hook.c:277-291`、`296-312`（节选）：

```c
static char *duplicate_filename(const char __user *filename)
{
	char *kernel_filename;

	kernel_filename = kmalloc(4096, GFP_KERNEL);
	if (!kernel_filename)
		return NULL;

	if (strncpy_from_user(kernel_filename, filename, 4096) < 0) {
		kfree(kernel_filename);
		return NULL;
	}

	return kernel_filename;
}
...
static asmlinkage long fh_sys_execve(struct pt_regs *regs)
{
	long ret;
	char *kernel_filename;

	kernel_filename = duplicate_filename((void*) regs->di);

	pr_info("execve() before: %s\n", kernel_filename);

	kfree(kernel_filename);

	ret = real_sys_execve(regs);

	pr_info("execve() after: %ld\n", ret);

	return ret;
}
```

注释：

- 4.17+ 系统调用参数从 `regs` 取：x86_64 上 `regs->di`（`regs` 的第 1 个参数寄存器 RDX->RDI 映射，第一个参数在 `di`）是 `filename` 用户指针（`ftrace_hook.c:301`）。
- 用户指针不能直接解引用，`duplicate_filename()` 用 `strncpy_from_user()` 拷进内核缓冲（`285`），页面上限 `kmalloc(4096)`（`281`）——**超长路径截断为 4095 字节**，且 `strncpy_from_user` 的返回值只判 `< 0` 不判截断。作为示例可接受，但不是可靠路径审计。
- 该例子只打印 `before/after` 到 `pr_info`（内核日志），是合法调试；同样结构把 `pr_info` 换成“按参数决定是否返回 `-EPERM`”、或把 `regs->di` 改指另一路径，就是“系统调用参数隐藏/伪造”的起点——属于 rootkit 化方向，仅作机理说明。

## 8. 模块入口

原文摘录，`ftrace_hook.c:356-381`：

```c
static struct ftrace_hook demo_hooks[] = {
	HOOK("sys_clone",  fh_sys_clone,  &real_sys_clone),
	HOOK("sys_execve", fh_sys_execve, &real_sys_execve),
};

static int fh_init(void)
{
	int err;

	err = fh_install_hooks(demo_hooks, ARRAY_SIZE(demo_hooks));
	if (err)
		return err;

	pr_info("module loaded\n");

	return 0;
}
module_init(fh_init);

static void fh_exit(void)
{
	fh_remove_hooks(demo_hooks, ARRAY_SIZE(demo_hooks));

	pr_info("module unloaded\n");
}
module_exit(fh_exit);
```

注释：

- `module_init`/`module_exit` 展开为 `init_module`/`cleanup_module` 入口（见 [机制与源码拆解.md](../机制与源码拆解.md) 关于 `do_init_module` 调用 `mod->init` 的链路）。`fh_init` 返回非 0 时内核走 `do_init_module` 的失败路径，模块不会进入 LIVE 状态，也不留在 `/proc/modules`。
- 该模块以 `MODULE_LICENSE("GPL")`（`21`）声明 GPL 兼容，故不置 `TAINT_PROPRIETARY_MODULE`；但它是 out-of-tree 模块，`module_augment_kernel_taints` 会置 `TAINT_OOT_MODULE`（`kernel/module/main.c:2032-2037`），未签名则再置 `TAINT_UNSIGNED_MODULE`（`main.c:2061-2069`）。

## 9. 机制点与可观测痕迹

| 机制点 | 源行（`ftrace_hook.c`） | 内核侧依据 | 用户态可见痕迹 |
| --- | --- | --- | --- |
| kprobe 取符号地址 | `23-35` | `kernel/kprobes.c:70-74`, `1625` | 注册后立刻注销，`/sys/kernel/debug/kprobes/list` 无残留 |
| 改 `%rip` 需要 IPMODIFY | `141-144` | `kernel/trace/ftrace.c:6153, 8574, 7200, 8448, 8495` | `/sys/kernel/debug/tracing` 的 `available_filter_functions`/`set_ftrace_filter` 无公开注册项；`ftrace_ops` 在模块内存中 |
| 单 IP 过滤 | `146` | `ftrace_set_filter_ip` | 目标函数入口被 patched 跳 `ftrace_caller`；`kallsyms` 仍可见原名 |
| 递归检测 | `107-119` | `within_module` | 无直接用户态痕迹 |
| 挂钩 `__x64_sys_execve` | `296-312`, `344` | `SYSCALL_NAME` | `execve` 前后内核日志出现 `execve() before/after`（若有 `pr_info`） |

未编译、未加载、未执行。
