# 01：Linux 内核 `bpf()` 系统调用、ring buffer 与用户内存写入 helper 注释

本文只做静态注释，绑定 `上游原文/linux/` 下 Linux v6.12 源码的实际行号。代码块是上游原文的节选（标题标出源行范围），保留的语句和字段名未改动，`// ...` 表示删去的中间行；代码块外的段落是补写说明。完整原文见 [上游原文/linux/](../上游原文/README.md)。未编译、未加载任何 BPF 程序。

## 1. `bpf()` 的单一入口与命令分发

原文摘录，`linux/kernel/bpf/syscall.c:5758-5761`：

```c
SYSCALL_DEFINE3(bpf, int, cmd, union bpf_attr __user *, uattr, unsigned int, size)
{
	return __sys_bpf(cmd, USER_BPFPTR(uattr), size);
}
```

注释：

- `SYSCALL_DEFINE3(bpf, ...)` 展开为系统调用 `__x64_sys_bpf`（x86_64），`cmd` 是 `enum bpf_cmd` 的整数，`uattr` 指向用户态的 `union bpf_attr`，`size` 由调用者声明其大小。`USER_BPFPTR` 把它包成 `bpfptr_t`，以便与内核内部用 `KERNEL_BPFPTR` 走同一个 `__sys_bpf`（见 5775-5792 的 `bpf_sys_bpf` helper）。
- 所有对象操作（创建 map、加载程序、pin、创建 link、查询/枚举 ID）都集中在这一个入口，因此审计面与 rootkit 的篡改面都是同一处 `cmd` 与 `attr` 字段。

原文摘录，`linux/include/uapi/linux/bpf.h:922-940`（节选）：

```c
enum bpf_cmd {
	BPF_MAP_CREATE,
	BPF_MAP_LOOKUP_ELEM,
	BPF_MAP_UPDATE_ELEM,
	BPF_MAP_DELETE_ELEM,
	BPF_MAP_GET_NEXT_KEY,
	BPF_PROG_LOAD,
	BPF_OBJ_PIN,
	BPF_OBJ_GET,
	BPF_PROG_ATTACH,
	BPF_PROG_DETACH,
	BPF_PROG_TEST_RUN,
	BPF_PROG_RUN = BPF_PROG_TEST_RUN,
	BPF_PROG_GET_NEXT_ID,
	BPF_MAP_GET_NEXT_ID,
	BPF_PROG_GET_FD_BY_ID,
	BPF_MAP_GET_FD_BY_ID,
	BPF_OBJ_GET_INFO_BY_FD,
	BPF_PROG_QUERY,
	BPF_RAW_TRACEPOINT_OPEN,
	BPF_BTF_LOAD,
```

注释：

- 枚举值从 0 起顺序编号，`BPF_PROG_GET_NEXT_ID` = 11、`BPF_MAP_GET_NEXT_ID` = 12、`BPF_LINK_GET_NEXT_ID` = 31（nysm 源码 `nysm.bpf.c:6-8` 里就是硬编码这三个数）。
- `BPF_PROG_GET_NEXT_ID`/`BPF_MAP_GET_NEXT_ID`/`BPF_LINK_GET_NEXT_ID` 是枚举工具（`bpftool`、`bpflist-bpfcc`）的基础：调用者传入 `start_id`，内核返回下一个存在的对象 ID。`BPF_*_GET_FD_BY_ID` 再拿 ID 换 fd，`BPF_OBJ_GET_INFO_BY_FD`（`info.go:40` 的 `MapInfo` 来源）从 fd 读对象信息。这三步串起来就是 `bpftool prog show` 的工作流。

## 2. 枚举路径的权限与返回

原文摘录，`linux/kernel/bpf/syscall.c:4274-4298`：

```c
static int bpf_obj_get_next_id(const union bpf_attr *attr,
			       union bpf_attr __user *uattr,
			       struct idr *idr,
			       spinlock_t *lock)
{
	u32 next_id = attr->start_id;
	int err = 0;

	if (CHECK_ATTR(BPF_OBJ_GET_NEXT_ID) || next_id >= INT_MAX)
		return -EINVAL;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;

	next_id++;
	spin_lock_bh(lock);
	if (!idr_get_next(idr, &next_id))
		err = -ENOENT;
	spin_unlock_bh(lock);

	if (!err)
		err = put_user(next_id, &uattr->next_id);

	return err;
}
```

注释：

- 第 4285 行 `!capable(CAP_SYS_ADMIN)` 返回 `-EPERM`：在 v6.12 中，枚举所有 BPF 对象 ID 仍要 `CAP_SYS_ADMIN`（区别于 `CAP_BPF` 分层）。容器里没有该能力的进程看不到宿主机的 BPF 对象。
- 第 4290 行 `idr_get_next` 在 IDR 中找大于 `start_id` 的第一个存在项；4291 行找不到就给 `-ENOENT`，这正是 `bpftool` 枚举循环的终止条件。
- 第 4295 行 `put_user(next_id, &uattr->next_id)` 把结果写回**用户态**的 `bpf_attr`。这一步是 rootkit 的切入点：`next_id` 最终落在用户内存里，`bpf_probe_write_user` 在 `sys_exit_bpf` 上把它改掉，就能让 `bpftool` 跳到另一个 ID（见 [nysm 注释](03-nysm-隐藏bpf对象-审计日志与pid.md)）。

## 3. 加载权限分层

原文摘录，`linux/kernel/bpf/syscall.c:2691-2707`：

```c
	if (sysctl_unprivileged_bpf_disabled && !bpf_cap)
		goto put_token;

	if (attr->insn_cnt == 0 ||
	    attr->insn_cnt > (bpf_cap ? BPF_COMPLEXITY_LIMIT_INSNS : BPF_MAXINSNS)) {
		err = -E2BIG;
		goto put_token;
	}
	if (type != BPF_PROG_TYPE_SOCKET_FILTER &&
	    type != BPF_PROG_TYPE_CGROUP_SKB &&
	    !bpf_cap)
		goto put_token;

	if (is_net_admin_prog_type(type) && !bpf_token_capable(token, CAP_NET_ADMIN))
		goto put_token;
	if (is_perfmon_prog_type(type) && !bpf_token_capable(token, CAP_PERFMON))
		goto put_token;
```

注释：

- 非特权（`!bpf_cap`）：受 `sysctl_unprivileged_bpf_disabled` 阻断（2691），指令数上限 `BPF_MAXINSNS`（4096，2695），且只能加载 `SOCKET_FILTER`/`CGROUP_SKB`（2699-2701）。
- 特权（`CAP_BPF` 或等效 token）：指令数上限 `BPF_COMPLEXITY_LIMIT_INSNS`；网络类还要 `CAP_NET_ADMIN`（2704），性能/追踪类（kprobe、tracepoint、tracing、perf_event）还要 `CAP_PERFMON`（2706）。这两条是 v5.8 后把 `CAP_SYS_ADMIN` 拆分的产物。
- `bpf_token_capable` 说明权限经 BPF token 传递：一个容器内进程可以拿着受限 token 加载部分程序。检测“谁在装 BPF 程序”时应按 token 与能力位判断，而不只是看 uid 是否为 0。

## 4. 验证器的权限分水岭

原文摘录，`linux/kernel/bpf/verifier.c:22330-22337`：

```c
	env->ops = bpf_verifier_ops[env->prog->type];
	env->fd_array = make_bpfptr(attr->fd_array, uattr.is_kernel);

	env->allow_ptr_leaks = bpf_allow_ptr_leaks(env->prog->aux->token);
	env->allow_uninit_stack = bpf_allow_uninit_stack(env->prog->aux->token);
	env->bypass_spec_v1 = bpf_bypass_spec_v1(env->prog->aux->token);
	env->bypass_spec_v4 = bpf_bypass_spec_v4(env->prog->aux->token);
	env->bpf_capable = is_priv = bpf_token_capable(env->prog->aux->token, CAP_BPF);
```

注释：

- `bpf_verifier_ops[env->prog->type]` 按程序类型选择校验规则（helper 集合、可访问的上下文类型、指针来源）。`bpf_probe_write_user` 能否被这个程序调用，取决于这里的 `ops` 是否把它的 proto 放进 `get_func_proto`。
- `allow_ptr_leaks` 等四个开关只在持有 `CAP_BPF` 的 token 时为真：特权程序允许把内核指针放进 map/ring buffer、允许读未初始化栈、绕过部分 Spectre 缓解；非特权程序全部收紧。
- 后面 `if (!is_priv) mutex_lock(&bpf_verifier_lock);`（22342-22343）让非特权加载全局串行，这是非特权 BPF 加载慢的一个原因。
- `bpf_get_btf_vmlinux()`（22339）加载内核 BTF；无 BTF 时 fentry/fexit/CO-RE/LSM 校验依赖的类型信息缺失，相关程序加载会失败。

## 5. `bpf_probe_write_user` 的实现与加载警告

原文摘录，`linux/kernel/trace/bpf_trace.c:326-349`（节选）：

```c
BPF_CALL_3(bpf_probe_write_user, void __user *, unsafe_ptr, const void *, src,
	   u32, size)
{
	/*
	 * Ensure we're in user context which is safe for the helper to
	 * run. This helper has no business in a kthread.
	 * ...
	 */
	if (unlikely(in_interrupt() ||
		     current->flags & (PF_KTHREAD | PF_EXITING)))
		return -EPERM;
	if (unlikely(!nmi_uaccess_okay()))
		return -EPERM;

	return copy_to_user_nofault(unsafe_ptr, src, size);
}
```

注释：

- 342-344 行拒绝中断上下文、内核线程与正在退出的任务：这些场景下当前 `mm` 不是要写的用户地址空间。345 行 `nmi_uaccess_okay()` 防止在任务/mm 切换的中间状态写（注释里说明是防临时 mm）。
- 348 行 `copy_to_user_nofault` 是“失败不触发缺页修复”的写入：地址无效就返回错误码，不会把内核拖进 oops。它写的是**当前进程**的用户内存，因此只能改调用它的那个进程（`getdents64`/`bpf()` 等系统调用的调用者）的缓冲区——rootkit 正是靠这一点在 syscall 返回点改结果。
- 同名原型（351-358）标 `gpl_only = true`、`arg2_type = ARG_PTR_TO_MEM | MEM_RDONLY`、`arg3_type = ARG_CONST_SIZE`：数据源必须是 BPF 程序侧的内存（栈或 map 值），长度必须编译期常量。写用户指针的内容要先用 `bpf_probe_read_user` 拷进栈上的局部变量。

原文摘录，`linux/kernel/trace/bpf_trace.c:360-369`：

```c
static const struct bpf_func_proto *bpf_get_probe_write_proto(void)
{
	if (!capable(CAP_SYS_ADMIN))
		return NULL;

	pr_warn_ratelimited("%s[%d] is installing a program with bpf_probe_write_user helper that may corrupt user memory!",
			    current->comm, task_pid_nr(current));

	return &bpf_probe_write_user_proto;
}
```

注释：

- 362 行：没有 `CAP_SYS_ADMIN` 就连 proto 都不返回，验证器会以“unknown func”拒绝。这是加载门槛。
- 365-366 行：每次加载使用该 helper 的程序，内核日志都会打印 `comm[pid] is installing a program with bpf_probe_write_user helper that may corrupt user memory!`，带进程名与 PID。这是防守侧最直接的一条线索：在 `dmesg`/`journalctl -k` 中按该字符串检索，可发现“某进程装了会改用户内存的 BPF 程序”。`pr_warn_ratelimited` 只做限速，不会把首次记录丢掉。
- uapi 文档 `linux/include/uapi/linux/bpf.h:2602-2619` 写明该 helper "should not be used to implement any kind of security mechanism because of TOC-TOU"——缓冲区在检查与使用之间可能被换掉，所以它不适合做安全机制的“写入端”，却是 rootkit 的理想工具。

## 6. `bpf_override_return`

原文摘录，`linux/kernel/trace/bpf_trace.c:156-170`：

```c
#ifdef CONFIG_BPF_KPROBE_OVERRIDE
BPF_CALL_2(bpf_override_return, struct pt_regs *, regs, unsigned long, rc)
{
	regs_set_return_value(regs, rc);
	override_function_with_return(regs);
	return 0;
}

static const struct bpf_func_proto bpf_override_return_proto = {
	.func		= bpf_override_return,
	.gpl_only	= true,
	.ret_type	= RET_INTEGER,
	.arg1_type	= ARG_PTR_TO_CTX,
	.arg2_type	= ARG_ANYTHING,
};
#endif
```

注释：

- 先 `regs_set_return_value(regs, rc)` 设返回值，再 `override_function_with_return(regs)` 把返回地址弹出到指令指针，跳过被探测函数余下部分。效果是内核函数对本次调用“直接返回 `rc`”。
- 需要 `CONFIG_BPF_KPROBE_OVERRIDE` 编译开关（156 行）且程序必须挂在允许 override 的 kprobe 上；验证器看到 `BPF_FUNC_override_return` 会把 `prog->kprobe_override = 1`（`verifier.c:20774-20775`），这就是 `bpftool prog show` 输出里的 `override` 标记。
- 它比 `bpf_probe_write_user` 更“内核侧”：改的是内核函数的返回值而不是用户缓冲区。公开资料所述“在 `bpf()` 返回路径上让调用者得到 `-ENOENT` 来隐藏程序”属于这一类思路；本专题的 nysm 则用用户态缓冲区改写达到同样目的，不依赖该内核配置。

## 7. ring buffer 的保留与提交

原文摘录，`linux/kernel/bpf/ringbuf.c:408-468`（节选）：

```c
static void *__bpf_ringbuf_reserve(struct bpf_ringbuf *rb, u64 size)
{
	...
	if (unlikely(size > RINGBUF_MAX_RECORD_SZ))
		return NULL;

	len = round_up(size + BPF_RINGBUF_HDR_SZ, 8);
	if (len > ringbuf_total_data_sz(rb))
		return NULL;

	cons_pos = smp_load_acquire(&rb->consumer_pos);

	if (in_nmi()) {
		if (!raw_spin_trylock_irqsave(&rb->spinlock, flags))
			return NULL;
	} else {
		raw_spin_lock_irqsave(&rb->spinlock, flags);
	}
	...
	if (new_prod_pos - cons_pos > rb->mask ||
	    new_prod_pos - pend_pos > rb->mask) {
		raw_spin_unlock_irqrestore(&rb->spinlock, flags);
		return NULL;
	}

	hdr = (void *)rb->data + (prod_pos & rb->mask);
	pg_off = bpf_ringbuf_rec_pg_off(rb, hdr);
	hdr->len = size | BPF_RINGBUF_BUSY_BIT;
	hdr->pg_off = pg_off;

	/* pairs with consumer's smp_load_acquire() */
	smp_store_release(&rb->producer_pos, new_prod_pos);

	raw_spin_unlock_irqrestore(&rb->spinlock, flags);

	return (void *)hdr + BPF_RINGBUF_HDR_SZ;
}
```

注释：

- 414-419 行先限制单条记录大小与总大小；`round_up(size + BPF_RINGBUF_HDR_SZ, 8)` 让每条记录 8 字节对齐（`reader.go:60` 的 `Align(rh.dataLen(), 8)` 与此对应）。
- 421 行用 `smp_load_acquire` 读消费者位置，与消费者侧的 release 配对，保证看到的是已经消费完的位置。
- 423-428 行：NMI 上下文里不能睡眠，用 `raw_spin_trylock`，锁不到就放弃（返回 NULL → 丢事件）；普通上下文用 `raw_spin_lock_irqsave`。
- 451-455 行做空间检查：生产者不能领先消费者超过 `mask`（即环大小），也不能让最老的未提交记录到新记录跨越整环。空间不足返回 NULL，上层 `bpf_ringbuf_output` 转成 `-EAGAIN`（`ringbuf.c:553-555`）。
- 459 行 `BPF_RINGBUF_BUSY_BIT` 标记记录正在写；消费者读到带 BUSY 位的记录会跳过/重试。463 行 `smp_store_release(&rb->producer_pos, new_prod_pos)` 发布新位置——在此之前记录内容已写好，消费者才能看到。
- 结合 `ringbuf.c:543-559` 的 `bpf_ringbuf_output`（reserve → memcpy → commit）可知：**任何一次输出都可能因空间不足而失败**，ring buffer 不是可靠队列。安全代理按“无事件”下结论前，必须先确认采集端没有满/没有丢样本。

## 8. LSM hook 白名单与许可

原文摘录，`linux/kernel/bpf/bpf_lsm.c:120-135`（节选）：

```c
	if (!prog->gpl_compatible) {
		bpf_log(vlog,
			"LSM programs must have a GPL compatible license\n");
		return -EINVAL;
	}

	if (btf_id_set_contains(&bpf_lsm_disabled_hooks, btf_id)) {
		bpf_log(vlog, "attach_btf_id %u points to disabled hook %s\n",
			btf_id, func_name);
		return -EINVAL;
	}

	if (!btf_id_set_contains(&bpf_lsm_hooks, btf_id)) {
		bpf_log(vlog, "attach_btf_id %u points to wrong type name %s\n",
			btf_id, func_name);
		return -EINVAL;
```

注释：

- LSM 程序必须是 GPL 兼容许可（120-124），否则加载失败。这是许可层面的硬门槛，与 helper 的 `gpl_only` 是不同机制。
- `bpf_lsm_hooks`（同文件 23-36 由 `LSM_HOOK` 宏生成）是“允许 BPF 挂的 hook 白名单”；`bpf_lsm_disabled_hooks`（38-45）是明确禁用的 hook。`attach_btf_id` 必须落在白名单且不在禁用表里——LSM 挂点不能像 kprobe 那样选任意内核函数。
- `bpf_lsm_hooks` 的构建依赖 BTF 类型信息，无 BTF 的内核无法做这套校验，也就不能加载 LSM 程序。

文末出处：Linux v6.12，提交 `adc218676eef25575469234709c2d87185ca223a`；文件路径与行号相对 [上游原文/linux/](../上游原文/README.md)；取得日期 2026-12-20；许可 GPL-2.0-only / UAPI GPL-2.0 WITH Linux-syscall-note，见 `上游原文/linux/COPYING` 与 `LICENSES/`。未编译、未加载。
