# 04：Tetragon 通用 kprobe / LSM / execve 观测程序的注释

本文只做静态注释，绑定 `上游原文/tetragon/bpf/process/` 下实际行号。代码块是上游原文节选（标题标出源行范围），`// ...` 表示删去的中间行；代码块外的段落是补写说明。完整原文见 [上游原文/tetragon/](../上游原文/README.md)。Tetragon 仓库为 Apache-2.0（`LICENSE`）；BPF 源文件头为 `// SPDX-License-Identifier: (GPL-2.0-only OR BSD-2-Clause)`（如 `bpf_execve_event.c:1-2`），内联 `char _license[] ... = "Dual BSD/GPL"`（`bpf_execve_event.c:19`）。未编译、未加载。

Tetragon 是防守侧的对照样本：它用与 rootkit 相同的机制（kprobe、tracepoint、LSM、tail call、ring buffer）做**观测**。读懂它的程序结构，就能知道合法 eBPF 监控程序的“形状”，从而在事件里辨认哪些挂载是这类“通用观测框架”，哪些是私装的小程序。

## 1. 通用 kprobe：一个程序对多函数，靠 tail call 分阶段

原文摘录，`bpf_generic_kprobe.c:30-52`：

```c
struct {
	__uint(type, BPF_MAP_TYPE_PROG_ARRAY);
	__uint(max_entries, 13);
	__type(key, __u32);
	__array(values, int(void *));
} kprobe_calls SEC(".maps") = {
	.values = {
		[TAIL_CALL_SETUP] = (void *)&generic_kprobe_setup_event,
		[TAIL_CALL_PROCESS] = (void *)&generic_kprobe_process_event,
		[TAIL_CALL_FILTER] = (void *)&generic_kprobe_process_filter,
		[TAIL_CALL_FILTER_2] = (void *)&generic_kprobe_process_filter_2,
		[TAIL_CALL_ARGS] = (void *)&generic_kprobe_filter_arg,
		[TAIL_CALL_ACTIONS] = (void *)&generic_kprobe_actions,
		[TAIL_CALL_SEND] = (void *)&generic_kprobe_output,
#ifndef __V61_BPF_PROG
		[TAIL_CALL_PATH] = (void *)&generic_kprobe_path,
#endif
#ifndef __LARGE_BPF_PROG
		[TAIL_CALL_PROCESS_2] = (void *)&generic_kprobe_process_event_2,
		[TAIL_CALL_ARGS_2] = (void *)&generic_kprobe_filter_arg_2,
#endif
	},
};
```

注释：

- `kprobe_calls` 是 `PROG_ARRAY`，最多 13 个槽；每个槽对应一个阶段函数。`#ifndef __V61_BPF_PROG`、`#ifndef __LARGE_BPF_PROG` 是编译期条件：对旧内核/小 BPF 程序（4K 指令上限）把程序拆成两份（`_2`），对支持 1M 指令的 5.x+ 内核算一份。
- tail call 的好处是**每段程序有各自的 1M 指令预算和独立的栈 512 字节**——一个大逻辑拆成多段后，验证器不会因“单程序太大/栈太深”拒绝它。这也是 `generic_kprobe` 能写成通用事件流水线的前提。
- 设置槽是 `SEC("kprobe/generic_kprobe")` 的入口（90-94），其余函数用 `__attribute__((section(COMMON)))`（96 行 `kprobe`）或 `section(MAIN)`——它们不是独立入口，只经 tail call 被调用（见下节的 `generic_maps.h` 用法）。

原文摘录，`bpf_generic_kprobe.c:57-65`：

```c
#ifdef __MULTI_KPROBE
#define MAIN	 "kprobe.multi/generic_kprobe"
#define OVERRIDE "kprobe.multi/generic_kprobe_override"
#define COMMON	 "kprobe.multi"
#else
#define MAIN	 "kprobe/generic_kprobe"
#define OVERRIDE "kprobe/generic_kprobe_override"
#define COMMON	 "kprobe"
#endif
```

注释：

- `__MULTI_KPROBE` 时用 `kprobe.multi`（同一程序挂到多个符号），否则普通 `kprobe`。`OVERRIDE` 段名只在会改写返回值的场景（`BPF_FUNC_override_return`）用；普通监控不启用 override，这点与恶意程序“用 override 隐藏”形成对照。
- 段名在 libbpf 的 attach 语义里就是“程序类型 + 目标符号/目标名”；段名写错或目标不存在，加载/附加就失败。检测时看 eBPF 事件里的程序名与 attach 目标也能窥见用途。

原文摘录，`bpf_generic_kprobe.c:67-94`：

```c
/* Generic kprobe pseudocode is the following
 *
 *  filter_pids -> drop if no matches
 *  filter_namespaces -> drop if no matches
 *  filter_capabilities -> drop if no matches
 *  filter_namespace_changes -> drop if no matches
 *  filter_capability_changes -> drop if no matches
 *  copy arguments buffer
 *  filter selectors -> drop if no matches
 *  generate ring buffer event
 *
 * First we filter by pids this allows us to quickly drop events
 * ...
 * For 4.19 kernels we have to use the tail call infrastructure
 * to get below 4k insns. For 5.x+ kernels with 1m.insns its not
 * an issue.
 */
__attribute__((section((MAIN)), used)) int
generic_kprobe_event(struct pt_regs *ctx)
{
	return generic_start_process_filter(ctx, (struct bpf_map_def *)&kprobe_calls);
}
```

注释：

- 注释块就是处理顺序的权威说明：先按 PID、命名空间、能力、命名空间/能力变化做粗筛（只读少量上下文即可丢弃，避免无谓地拷贝大字符串），再拷贝参数，最后跑完整的选择器并输出 ring buffer 事件。
- “先筛后拷”是为性能和栈考虑：参数拷贝（`probe_read_str`）很贵，且受栈 512 字节限制，要先过滤再读。
- 对旧内核（4.19）必须拆分 tail call 才能低于 4K 指令，说明**同一个观测框架在不同内核上编出的程序数不同**——排查时不能拿“有 N 个程序”当固定指纹。

## 2. 通用 LSM 与 fentry 的平行结构

原文摘录，`bpf_generic_lsm_core.c:30-61`（节选）：

```c
struct {
	__uint(type, BPF_MAP_TYPE_PROG_ARRAY);
	__uint(max_entries, 13);
	__type(key, __u32);
	__array(values, int(void *));
} lsm_calls SEC(".maps") = {
	.values = {
		[TAIL_CALL_SETUP] = (void *)&generic_lsm_setup_event,
		[TAIL_CALL_PROCESS] = (void *)&generic_lsm_process_event,
		[TAIL_CALL_FILTER] = (void *)&generic_lsm_process_filter,
		...
	},
};
...
#define MAIN "lsm/generic_lsm_core"

__attribute__((section((MAIN)), used)) int
generic_lsm_event(struct pt_regs *ctx)
{
	return generic_start_process_filter(ctx, (struct bpf_map_def *)&lsm_calls);
}
```

注释：

- LSM 版本与 kprobe 版本同构：`lsm_calls` 是同一张 `PROG_ARRAY` 形状，入口段 `lsm/generic_lsm_core`；区别是内核按 `attach_btf_id` 把程序挂到某个 LSM hook 上（`bpf_lsm.c:114` 的校验见 [01 注释](01-linux-bpf系统调用-ringbuf与写用户内存helper.md) 第 8 节），所以 **LSM 程序必须带正确的 `attach_btf_id`，且必须 GPL 兼容许可**。这一点是 LSM 监控与 rootkit 的分界线：非 GPL 的 LSM 程序直接加载失败。
- fentry 版本（`bpf_generic_fentry.c:28-52`）同样有 `fentry_calls` 与 `SECTION_ENTRY "fentry/generic_fentry"`。fentry 与 kprobe 都挂在函数入口，但 fentry 用 BTF 类型校验参数（更强类型安全），且是 trampoline 机制、不需要 KPROBE 事件；`kprobe.multi` 与 fentry 都属“批量挂多函数”的现代挂载方式，内核 5.5+ 才有 fentry。

## 3. execve：raw tracepoint + 两级 tail call

原文摘录，`bpf_execve_event.c:25-52`：

```c
struct {
	__uint(type, BPF_MAP_TYPE_PROG_ARRAY);
	__uint(max_entries, 2);
	__type(key, __u32);
	__array(values, int(void *));
} execve_calls SEC(".maps") = {
	.values = {
		[0] = (void *)&execve_rate,
		[1] = (void *)&execve_send,
	},
};

__attribute__((section("raw_tracepoint/sys_execve"), used)) int
event_execve(struct bpf_raw_tracepoint_args *ctx)
{
	struct msg_execve_event *event;
	__u32 zero = 0;

	event = map_lookup_elem(&execve_msg_heap_map, &zero);
	if (!event)
		return 0;

	execve_event_init(ctx, event);

	tail_call(ctx, &execve_calls, 0);
	return 0;
}
```

注释：

- `raw_tracepoint/sys_execve` 挂在 `sys_enter_execve` 的 raw tracepoint 上（`syscall_enter_from_user_mode` 的 tracepoint，`tracepoint:syscalls:sys_enter_execve` 是带格式化的普通 tracepoint；raw 版本避免了一次参数格式化，且可直接拿 `struct pt_regs`）。进程执行是防守侧最关心的动作之一。
- `execve_msg_heap_map` 是每 CPU 一个 `msg_execve_event` 缓冲区（`map_lookup_elem(&..., &zero)` 的 `zero` 是 per-CPU 键 0），`execve_event_init` 用 `ctx` 填进程字段（`bpf_process_event.h:22-62` 的 `read_task_args_source` 读 `mm->arg_start/arg_end`，`bpf_probe_read_str` 最多 4096 字节，跳过 argv[0]）。
- 然后 `tail_call(..., 0)` 进 `execve_rate`（54-67）做**按速率采样**：`execve_rate_check` 返回真才 `tail_call(..., 1)` 进 `execve_send`（69-80）。限速是防守侧面对 execve 风暴（如 `make`）时控制事件量的设计。
- 事件是在 `raw_tracepoint/sys_execve` 上产出，不是 `tracepoint/syscalls/sys_exit_execve`；失败的 exec 也会先到这里。真正成功与否要看后续的 exit 事件（如 `bpf_execve_event` 之外的 `exit` 程序；这里只覆盖进入）。

## 4. tracepoint 与进程事件通用结构

原文摘录，`bpf_generic_tracepoint.c:181-182`：

```c
__attribute__((section("tracepoint/generic_tracepoint"), used)) int
generic_tracepoint_event(void *ctx)
```

注释：

- 通用 tracepoint 程序以 `tracepoint/generic_tracepoint` 段名注册，挂到用户配置的某个 tracepoint 上（由用户态 `bpf_...` 配置的 `tracepoint` 决定）。与 kprobe 版相同，它共用 `generic_*` 流水线，没有自己的前置处理。
- 这类“通用”程序名（`generic_kprobe`、`generic_lsm_core`、`generic_tracepoint`、`generic_fentry`）在 `bpftool prog show` 中带 `--` 前缀的 section 名，且程序数组里总有一个 `max_entries=13` 的 `PROG_ARRAY`；这两点是 Tetragon 系程序的可见特征（但可被复制，所以不能当作可信指纹）。

原文摘录，`bpf_process_event.h:22-62`（节选）：

```c
static __always_inline unsigned long read_task_args_source(...)
{
	// ...
	mm = _READ(task, mm);
	if (!mm)
		return 0;

	args_start = _READ(mm, arg_start);
	args_end = _READ(mm, arg_end);
	// ...
	bpf_probe_read_str(buf, size, (void *)args_start);
	// ...
}
```

注释：

- `read_task_args_source` 直接读 `mm->arg_start..arg_end` 区间的用户态字符串（进程的整个 argv 区域），不依赖 `sys_enter_execve` 的指针参数。这是 CO-RE 方式读结构字段（`_READ` 宏来自 `bpf_core_read.h` 的 `BPF_CORE_READ`）。
- `bpf_probe_read_str` 最多 4096 字节，包含 NUL 终止；对超长 argv 会截断。检测“命令行”时应知道这个截断上限。
- 在 execve 的入口，`mm` 仍是旧进程的地址空间，参数是新的（还在用户栈上），因此 `arg_start`/`arg_end` 可能指向尚未完全建立或已被替换的区间——这就是为什么它读出的 argv 在极少数场景可能为空或不完整（这是静态阅读能指出的边界，不构成翻案）。

## 5. 与恶意用法的对照

- 相同机制：kprobe/kretprobe、tracepoint、LSM、fentry、tail call、PROG_ARRAY、raw tracepoint、`bpf_probe_read*`、ring buffer，恶意与 TETragon 用的是同一套。
- 不同之处（合法观测的特征）：程序段名带 `generic_*` 且有配置 map；不用 `bpf_probe_write_user`（Tetragon 写用户内存的路径在它自己的调用链里，但通用观测程序本身不写用户缓冲区）；不挂 `security_bpf_prog`/`bpf_link_prime` 这类“反自我枚举”钩子；不挂 `audit_log_end` 去清审计记录；不调用 `bpf_override_return`（`OVERRIDE` 段仅用于策略场景的明确分支）。
- 这些差异可以写进检测规则，但**规则只能是线索而非指纹**：rootkit 可以模仿 Tetragon 的程序名，Tetragon 也可以因自定义配置挂到危险函数上。

文末出处：Tetragon，提交 `844c66e5e097a2b1410d0a9cf0ff138e3deeb06f`，Apache-2.0（BPF 文件 `GPL-2.0-only OR BSD-2-Clause`）；文件路径与行号相对 [上游原文/tetragon/](../上游原文/README.md)；取得日期 2026-12-20。未编译、未加载。
