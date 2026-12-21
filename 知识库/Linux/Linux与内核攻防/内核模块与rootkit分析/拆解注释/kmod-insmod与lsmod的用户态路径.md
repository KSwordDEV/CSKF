# kmod：`insmod` / `lsmod` 的用户态路径（`finit_module` 与 `/proc/modules`）

本文只做静态注释，绑定 `上游原文/kmod/` 下实际文件行号。代码块是上游原文的节选（标题标出源行范围），保留语句未改动，`// ...` 表示删去中间行；代码块外段落是补写说明。上游为 kmod 项目（LGPL-2.1，`COPYING`；`tools/*.c` 头部 `SPDX-License-Identifier: GPL-2.0-or-later`），提交 `dfdaf669bf2c432527911341db17dac68c9c2dca`。**未编译，未运行。**

这一篇说明两件事，都是 rootkit 检测的“地面事实”：**（一）`insmod` 最终走哪个系统调用**（决定审计/eBPF 挂钩点），**（二）`lsmod` 看到的清单来自哪里**（决定为什么摘链能隐藏模块，以及为什么 `/sys/module` 与 `/proc/modules` 会对不上）。

## 1. 入口与参数：`insmod` 的 `-f` 能做什么

原文摘录，`tools/insmod.c:19-29`：

```c
static const char cmdopts_s[] = "fsvVh";
static const struct option cmdopts[] = {
	{ "force", no_argument, NULL, 'f' },
	{ "force-modversion", no_argument, NULL, 2 },
	{ "force-vermagic", no_argument, NULL, 1 },
	{ "syslog", no_argument, NULL, 's' },
	{ "verbose", no_argument, NULL, 'v' },
	{ "version", no_argument, NULL, 'V' },
	{ "help", no_argument, NULL, 'h' },
	{},
};
```

原文摘录，`tools/insmod.c:78-89`：

```c
	while ((c = getopt_long(argc, argv, cmdopts_s, cmdopts, NULL)) != -1) {
		switch (c) {
		case 'f':
			flags |= KMOD_PROBE_FORCE_MODVERSION;
			flags |= KMOD_PROBE_FORCE_VERMAGIC;
			break;
		case 2:
			flags |= KMOD_PROBE_FORCE_MODVERSION;
			break;
		case 1:
			flags |= KMOD_PROBE_FORCE_VERMAGIC;
			break;
```

注释：

- `-f` 设两个 flag：`KMOD_PROBE_FORCE_MODVERSION` 与 `KMOD_PROBE_FORCE_VERMAGIC`（`80-83`），即同时忽略符号版本（`CONFIG_MODVERSIONS`）与 vermagic 字符串。帮助文本里明确写 `DANGEROUS`（`36-39`），`man insmod.8` 的 `-f` 段（`insmod.8.scd:23-28`）也说明可能造成内存损毁/崩溃。
- 这两个 flag 在 `libkmod-module.c` 里翻译成内核 `finit_module` 的 flags：`MODULE_INIT_IGNORE_VERMAGIC` / `MODULE_INIT_IGNORE_MODVERSIONS`（`653-656`），即 `include/uapi/linux/module.h:6-8` 的三个 `MODULE_INIT_*` 之一。
- **安全含义**：`insmod -f` 可以加载“版本不匹配”的模块；内核侧 `module_sig_check()` 对带这两个 flag 的模块直接拒绝签名验证路径（`kernel/module/signing.c:76-81` 的 `mangled_module` 分支，注释明确 “Do not allow mangled modules…”）——所以 `-f` 实际上会让模块无法通过签名检查、并在强制签名时被拒。`-f` 的审计痕迹就是模块加载系统调用参数里的那两个 flag 位。

## 2. `do_insmod`：从路径到 `kmod_module_insert_module`

原文摘录，`tools/insmod.c:120-150`（节选）：

```c
	filename = argv[optind];
	if (streq(filename, "-")) {
		ERR("this tool does not support loading from stdin!\n");
		r = EXIT_FAILURE;
		goto end;
	}

	r = options_from_array(argv + optind + 1, argc - optind - 1, &opts);
	if (r < 0)
		goto end;

	ctx = kmod_new(NULL, &null_config);
...
	r = kmod_module_new_from_path(ctx, filename, &mod);
	if (r < 0) {
		ERR("could not load module %s: %s\n", filename, strerror(-r));
		goto end;
	}

	r = kmod_module_insert_module(mod, flags, opts);
	if (r < 0)
		ERR("could not insert module %s: %s\n", filename, mod_strerror(-r));
```

注释：

- `insmod` 接受**路径**（`filename`）而不是模块名（模块名由 `modprobe` 按依赖解析），`kmod_module_new_from_path()`（`140`）构造 `kmod_module` 并带上模块文件句柄（`mod->file`）。
- `"-"` 被明确拒绝（`121-125`）：不能从 stdin 流式加载（`man insmod` 也只接受文件路径）。
- `options_from_array()`（`127`）把 `insmod foo.ko a=1 b=2` 里模块名之后的 `name=value` 拼成 `opts` 字符串，最终作为加载系统调用的 `args` 参数进内核，由 `parse_args()` 写成模块参数。
- `mod_strerror()`（`49-63`）把 `ENOEXEC/ENOENT/ESRCH/EINVAL` 翻成 “Invalid module format / Unknown symbol in module / Module has wrong symbol version / Invalid parameters”，对应 `kernel/module/main.c` 里 `early_mod_check`、`simplify_symbols`、`check_version` 等失败路径的返回码——排查“为什么加载失败”时应看 `dmesg`（`insmod.8.scd:17-19`：链接工作在内核里完成）。

## 3. 关键路径：`finit_module` 优先，失败回退 `init_module`

原文摘录，`libkmod/libkmod-module.c:632-663`（节选）：

```c
static int do_finit_module(struct kmod_module *mod, unsigned int flags, const char *args)
{
	enum kmod_file_compression_type compression, kernel_compression;
	unsigned int kernel_flags = 0;
	int err;

	/*
	 * When module is not compressed or its compression type matches the
	 * one in use by the kernel, there is no need to read the file
	 * in userspace. Otherwise, reuse ENOSYS to trigger the same fallback
	 * as when finit_module() is not supported.
	 */
	compression = kmod_file_get_compression(mod->file);
	kernel_compression = kmod_get_kernel_compression(mod->ctx);
	if (!(compression == KMOD_FILE_COMPRESSION_NONE ||
	      compression == kernel_compression))
		return -ENOSYS;

	if (compression != KMOD_FILE_COMPRESSION_NONE)
		kernel_flags |= MODULE_INIT_COMPRESSED_FILE;

	if (flags & KMOD_INSERT_FORCE_VERMAGIC)
		kernel_flags |= MODULE_INIT_IGNORE_VERMAGIC;
	if (flags & KMOD_INSERT_FORCE_MODVERSION)
		kernel_flags |= MODULE_INIT_IGNORE_MODVERSIONS;

	err = finit_module(kmod_file_get_fd(mod->file), args, kernel_flags);
	if (err < 0)
		err = -errno;

	return err;
}
```

原文摘录，`libkmod/libkmod-module.c:721-723`：

```c
	err = do_finit_module(mod, flags, args);
	if (err == -ENOSYS)
		err = do_init_module(mod, flags, args);
```

注释：

- `do_finit_module()` 调 `finit_module(fd, args, kernel_flags)`（`658`），把“打开的文件描述符”交给内核，**由内核从 fd 读 ELF 镜像**（对应 `kernel/module/main.c:3220-3240` 的 `SYSCALL_DEFINE3(finit_module)` → `idempotent_init_module` → `init_module_from_file`，`3173-3199` 里 `kernel_read_file(READING_MODULE)` 读入并做压缩处理）。
- 只有 `finit_module` 返回 `-ENOSYS`（内核不支持或压缩类型不在内核支持的组合内，`646-648`）时才回退 `do_init_module()`（`665-697`），后者读整个文件内容进用户态缓冲、调 `init_module(mem, size, args)`（`692`）——`kernel/module/main.c:3066-3087` 的 `SYSCALL_DEFINE3(init_module)` 再 `copy_module_from_user` 拷进内核。
- **检测含义**：一次 `insmod` 通常只产生一个系统调用——`finit_module`（现代内核，kmod 默认路径）；老内核/异常回退才是 `init_module`。只 audit `init_module` 会漏掉绝大多数模块加载；auditd 规则、eBPF 的 `sys_enter_finit_module` / `sys_enter_init_module` 抽查都要同时覆盖这两个，并且注意 `finit_module` 的参数是 fd（要看 `/proc/<pid>/fd/<n>` 指向的文件，或 `kprobe` 到 `kernel_read_file` 的 `READING_MODULE`）。
- `MODULE_INIT_COMPRESSED_FILE`（`651`）是压缩模块（如 `.ko.xz`）的加载路径；`kernel/module/main.c:3185-3192` 对压缩镜像解压。

## 4. `lsmod` 的数据源：`/proc/modules`

原文摘录，`libkmod/libkmod-module.c:1409-1455`（节选）：

```c
KMOD_EXPORT int kmod_module_new_from_loaded(struct kmod_ctx *ctx, struct kmod_list **list)
{
	struct kmod_list *l = NULL;
	FILE *fp;
	char line[4096];

	if (ctx == NULL || list == NULL)
		return -ENOENT;

	fp = fopen("/proc/modules", "re");
	if (fp == NULL) {
		int err = -errno;
		ERR(ctx, "could not open /proc/modules: %m\n");
		return err;
	}

	while (fgets(line, sizeof(line), fp)) {
		struct kmod_module *m;
		struct kmod_list *node;
		int err;
		size_t len = strlen(line);
		char *saveptr, *name = strtok_r(line, " \t", &saveptr);

		err = kmod_module_new_from_name(ctx, name, &m);
...
		node = kmod_list_append(l, m);
...
	}

	fclose(fp);
	*list = l;

	return 0;
}
```

原文摘录，`tools/lsmod.c:90-121`（节选）：

```c
	err = kmod_module_new_from_loaded(ctx, &list);
	if (err < 0) {
		ERR(ctx, "could not get list of modules: %s\n", strerror(-err));
		r = EXIT_FAILURE;
		goto done;
	}

	puts("Module                  Size  Used by");

	kmod_list_foreach(itr, list) {
		struct kmod_module *mod = kmod_module_get_module(itr);
		const char *name = kmod_module_get_name(mod);
		int use_count = kmod_module_get_refcnt(mod);
		long size = kmod_module_get_size(mod);
		struct kmod_list *holders, *hitr;
		int sep = ' ';

		printf("%-19s %8ld  %d", name, size, use_count);
		holders = kmod_module_get_holders(mod);
		kmod_list_foreach(hitr, holders) {
			struct kmod_module *hm = kmod_module_get_module(hitr);

			putchar(sep);
			sep = ',';

			fputs(kmod_module_get_name(hm), stdout);
			kmod_module_unref(hm);
		}
		putchar('\n');
		kmod_module_unref_list(holders);
		kmod_module_unref(mod);
	}
```

注释：

- `kmod_module_new_from_loaded()` 打开 `/proc/modules`、逐行 `fgets`、`strtok_r(line, " \t", ...)` 取第一列模块名（`1418-1430`）。`tools/lsmod.c:90` 调用它得到模块列表，`97` 打印表头 `Module                  Size  Used by`，`100-120` 逐模块取名字、`refcnt`、`size`、`holders`。
- **`lsmod` 的清单完全来自 `/proc/modules` 的文本行**（`kernel/module/procfs.c:49-63` 的 `m_start/m_next` 遍历内核 `modules` 链表生成）。这就是 Diamorphine 只 `list_del(&THIS_MODULE->list)`（`diamorphine.c:397`）就能从 `lsmod` 消失的机制原因：链接被摘后 seq_file 迭代不到这一项；模块代码、sysfs kobject、`/sys/module/<name>` 目录全部还在。
- `refcnt`、`holders` 读的是 `/sys/module/<name>/refcnt` 与 `/sys/module/<name>/holders`（`libkmod-module.c:1598-1636` 附近，`snprintf(path,"/sys/module/%s/refcnt")` `1607`、`"/sys/module/%s/holders"` `1636`）；**模块名来自 `/proc/modules`，但每个模块的附加信息来自 `/sys/module/<name>/`**——这给出一个天然对照：若某模块 `/proc/modules` 里没有，但 `/sys/module/<name>/` 目录存在，即为“清单不一致”信号（见 [检测映射.md](../检测映射.md)）。
- `kmod_module_initstate_str()`（`1457-1469`）把 `initstate` 翻译成 `builtin/live/coming/going`，源自 `/sys/module/<name>/initstate`（`1485`）；`kernel/module/main.c:888-907` 的 `show_initstate` 用 `MODULE_STATE_*` 输出 `live/coming/going`，`UNFORMED` 在 `/proc/modules` 的 `m_show` 里不显示（`procfs.c:81-83` 返回 0）。

## 5. 卸载路径（对照）

原文摘录，`libkmod/libkmod-module.c:605-627`：

```c
extern long delete_module(const char *name, unsigned int flags);

KMOD_EXPORT int kmod_module_remove_module(struct kmod_module *mod, unsigned int flags)
{
	unsigned int libkmod_flags = flags & 0xff;

	int err;

	if (mod == NULL)
		return -ENOENT;

	/* Filter out other flags and force ONONBLOCK */
	flags &= KMOD_REMOVE_FORCE;
	flags |= KMOD_REMOVE_NOWAIT;

	err = delete_module(mod->name, flags);
	if (err != 0) {
		err = -errno;
		if (!(libkmod_flags & KMOD_REMOVE_NOLOG))
			ERR(mod->ctx, "could not remove '%s': %m\n", mod->name);
	}

	return err;
}
```

注释：

- `delete_module(mod->name, flags)`（`620`）对应 `kernel/module/main.c:700-776` 的 `SYSCALL_DEFINE2(delete_module)`；强制卸载（`KMOD_REMOVE_FORCE`）会走 `add_taint(TAINT_FORCED_RMMOD)`（`main.c:643`）。`rmmod` 按**模块名**删（不是文件路径），所以模块名是 `diamorphine`/`lime` 时，即使 `/proc/modules` 看不到，知道名字仍能 `rmmod diamorphine`（若 `delete_module` 按名查找走 `find_module`/模块 kset 而不只是 `modules` 链表——卸载查找路径与 `/proc/modules` 遍历路径不同，这里只指出两者入口不同，不声称一定成功）。
- 三个加载/卸载系统调用（`init_module`、`finit_module`、`delete_module`）的权限只由 `may_init_module()`（`main.c:2644-2650`：`capable(CAP_SYS_MODULE) && !modules_disabled`）判定。`kernel.modules_disabled=1` 之后所有加载和卸载都 `-EPERM`，这是事后封堵的开关。

## 6. 机制点与可观测痕迹

| 机制点 | 源行 | 内核侧依据 | 用户态/审计可见痕迹 |
| --- | --- | --- | --- |
| `insmod` 走 `finit_module` | `libkmod-module.c:658`, `721` | `kernel/module/main.c:3220-3240` | auditd/eBPF 的 `finit_module` 事件，fd 指向 `.ko` 路径；`dmesg` 加载日志 |
| `-f` 强制 | `tools/insmod.c:80-83`, `libkmod-module.c:653-656` | `signing.c:76-81` 拒绝 mangled；`main.c:1002-1012` `TAINT_FORCED_MODULE` | `finit_module` flags 含 `MODULE_INIT_IGNORE_*`；`taint` 位 `F` |
| 模块参数 | `tools/insmod.c:127` | `main.c:2979` `parse_args`；`sysfs.c:388` | `/sys/module/<mod>/parameters/` |
| `lsmod` 读 `/proc/modules` | `libkmod-module.c:1418-1430`, `tools/lsmod.c:90` | `procfs.c:49-63` 遍历 `modules` 链表 | 摘链（`list_del`）后 `lsmod` 无该项，但 `/sys/module/<name>/` 仍在 |
| 卸载按名 | `libkmod-module.c:620` | `main.c:700-776` `delete_module` | audit `delete_module`；`taint` 位 `R`（强制卸载） |
| `modules_disabled` | — | `main.c:2644-2650` | `cat /proc/sys/kernel/modules_disabled` |

未编译、未运行。
