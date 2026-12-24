# 上游原文归档说明（内核模块与 LKM rootkit 分析）

本目录保存本专题静态拆解所依据的公开上游文件原件与随附许可，不含中文注释或改写。取得日期均为 **2026-12-20**。共 5 个仓库、57 个文件（不含本说明与 `SHA256SUMS.txt`），合计 1,067,701 字节。**这些文件只被静态阅读：没有编译任何代码，没有 `insmod`/`modprobe` 加载内核模块，没有修改系统调用表、kprobe、ftrace 注册或任何内核内存。**

## 1. 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可（依据） | 选取范围 |
| --- | --- | --- | --- | --- |
| `linux/` | Linux kernel / <https://github.com/torvalds/linux> | `adc218676eef25575469234709c2d87185ca223a`（标签 `v6.12`，提交信息 `Linux 6.12`，提交时间 2024-11-17 14:15:08 -08:00） | 仓库 COPYING 声明 GPL-2.0 WITH Linux-syscall-note；所存内核文件头标 GPL-2.0 或 GPL-2.0-only，UAPI 头为 GPL-2.0 WITH Linux-syscall-note；随附 `COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note` | 模块加载/卸载、签名、taint、procfs/sysfs、kallsyms、kprobe、ftrace、procfs 基座与 `list.h` 的选定源码与头文件（31 文件，见第 2 节） |
| `Diamorphine/` | m0nad / <https://github.com/m0nad/Diamorphine> | `7f0aaf1a60797558330b2a30f45017a255da38ef`（提交信息 `minor change on the makefile`，提交时间 2026-11-03 11:05:12 +01:00） | BSD-3-Clause，见 `LICENSE.txt`；源文件 709 行 `MODULE_LICENSE("Dual BSD/GPL")` | `diamorphine.c`（711 行）、`diamorphine.h`（66 行）、`Makefile`、`README.md`、`LICENSE.txt` |
| `LiME/` | 504ensicsLabs / <https://github.com/504ensicsLabs/LiME> | `7511bffe797df9d87ae4db853ef123745cc5bc2c`（提交信息 `Fix license so GitHub can detect it`，提交时间 2026-04-05 08:42:43 -05:00） | GPL-2.0（`LICENSE` 为 GPLv2 全文；源文件头 SPDX `GPL-2.0-only`） | `src/main.c`（452 行）、`src/lime.h`、`src/disk.c`、`src/tcp.c`、`README.md`、`LICENSE` |
| `ftrace-hook/` | ilammy / <https://github.com/ilammy/ftrace-hook> | `ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8`（提交信息 `Improved compatibility shims with kernel 5.11 (#10)`，提交时间 2021-03-21 16:41:06 +09:00） | GPL-2.0（`LICENSE` 为 GPLv2 全文；`ftrace_hook.c:21` `MODULE_LICENSE("GPL")`） | `ftrace_hook.c`（381 行）、`LICENSE`、`Makefile`、`README.rst` |
| `kmod/` | kmod-project / <https://github.com/kmod-project/kmod> | `dfdaf669bf2c432527911341db17dac68c9c2dca`（提交信息 `shared: drop alias_normalize() in favor of underscores()`，提交时间 2026-12-17 09:29:01 -06:00） | LGPL-2.1（`COPYING`）；`tools/*.c` 头 SPDX `GPL-2.0-or-later` | `man/` 下 7 份手册（`kmod.8`、`insmod.8`、`rmmod.8`、`lsmod.8`、`modinfo.8`、`modprobe.8`、`modprobe.d.5`）、`libkmod/libkmod-module.c`、`tools/insmod.c`、`tools/lsmod.c`、`COPYING` |

提交均为取得时的固定 `HEAD`（克隆后 `git rev-parse HEAD` 与上表一致）。上游 `HEAD` 之后可能前进，复现请按上表提交，不要按当前 `HEAD`。

### 仅登记、未复制

| 发布者 / 仓库 | 固定提交 | 许可 | 未复制原因 |
| --- | --- | --- | --- |
| sysprog21 / <https://github.com/sysprog21/lkmpg>（Linux Kernel Module Programming Guide） | `5854698bc4535357d9c40d4eefa5241ef3bd814e`（提交信息 `Merge pull request #381 ...`，提交时间 2026-09-08 02:04:18 +08:00） | `LICENSE` 为 Open Software License 3.0（OSL-3.0），非 GPL 兼容、也不属于本库常用的许可集合 | 许可证不明确适用边界，仅在 [来源说明](../../../../参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md) 登记来源、不作为归档原文。本专题对 `module_init`/`module_exit` 的说明直接取 Linux 内核头文件，不依赖 lkmpg。 |

另：`kmod` 的 `man/modprobe.d.5.scd` 与 `man/depmod.d.5.scd` 两个文件在父级专题 [Linux 持久化全景](../../../../检测响应/持久化与启动链/Linux持久化全景/上游原文/kmod/man/modprobe.d.5.scd) 已归档（同一提交 `dfdaf669...`）。本专题为保持 `kmod/` 目录自洽也保存了 `modprobe.d.5.scd`（与父级同一提交同一内容），`depmod.d.5.scd` 不重复复制，需要 `depmod.d` 的 `search`/`override`/`external`/`exclude` 语义时从上方链接进入父级归档。

## 2. 目录与选取说明

### 2.1 `linux/`（31 文件）

- **模块主链与 syscall**：`kernel/module/main.c`（`load_module` 2854-3064、`do_init_module` 2514-2642、`SYSCALL_DEFINE3(init_module)` 3066-3087、`SYSCALL_DEFINE3(finit_module)` 3220-3240、`SYSCALL_DEFINE2(delete_module)` 700-776、`module_augment_kernel_taints` 2028-2092、`resolve_symbol` 1111-1164、`try_to_force_load` 1002-1012）、`kernel/module/internal.h`、`include/linux/module.h`、`include/uapi/linux/module.h`。
- **模块对外可见面**：`kernel/module/procfs.c`（`/proc/modules` 的 seq_file 实现与 `modules_open` 的地址隐藏）、`kernel/module/sysfs.c`（`/sys/module/<name>/`、`sections/`、`notes/`、`holders/`、`taint`/`initstate` modinfo 属性）、`kernel/module/kallsyms.c`（模块符号表）、`kernel/module/tracking.c`（`module_patient_check_exists` 等加载去重）。
- **签名**：`kernel/module/signing.c`（`module_sig_check` 70-125、`mod_verify_sig` 43-68、`sig_enforce` 22-23）、`Documentation/admin-guide/module-signing.rst`。
- **taint**：`Documentation/admin-guide/tainted-kernels.rst`。
- **符号解析 / kprobe / ftrace**：`kernel/kallsyms.c`、`include/linux/kallsyms.h`、`kernel/kprobes.c`、`include/linux/kprobes.h`、`Documentation/trace/kprobes.rst`、`Documentation/trace/kprobetrace.rst`、`kernel/trace/ftrace.c`、`include/linux/ftrace.h`、`Documentation/trace/ftrace-uses.rst`。
- **procfs 与链表基座**：`fs/proc/base.c`（`proc_pid_readdir` 3570-3614 按 pid namespace 遍历，而不是全局 task 链表）、`fs/proc/generic.c`、`fs/proc/inode.c`、`fs/proc/root.c`、`include/linux/proc_fs.h`、`include/linux/seq_file.h`、`include/linux/list.h`（`list_del` 222-231、`__list_del_entry_valid` 106-134）、`kernel/params.c`（模块参数解析）。
- 未收录：`include/linux/poison.h`（`LIST_POISON1/2` 定义，文中按名称引用不按行号）、`arch/x86/kernel/syscall*.c`/`x64_sys_call` 生成代码、`scripts/sign-file`、`tools/debugging/kernel-chktaint`，以及内核树其余文件。这些未归档的文件在正文里只作文字描述，不给行号。

### 2.2 `Diamorphine/`（5 文件）

教学/攻防研究用途的 LKM rootkit，展示系统调用表替换（及 5.7+ x86 的 `x64_sys_call` 分发器改 `call rel32`）、`getdents64`/`getdents` 结果过滤（进程与文件隐藏）、`kill` 后门、`modules` 链表摘链隐藏自身、`sect_attrs` 释放。源文件按多内核版本写了大量 `#if`，归档的是 711 行全文。中文逐段注释见 [拆解注释](../拆解注释/diamorphine-系统调用表与隐藏机制.md)。

### 2.3 `LiME/`（6 文件）

**合法用途**的内存取证模块（非 rootkit）：通过 `insmod`/`modprobe` 参数 `path`/`format` 把整机物理内存导出到磁盘文件或 TCP 端口。归档它是因为它同时是「任意 LKM 可以读全内存」的合法样例，也是 `module_param`、`iomem_resource` 遍历、`pfn_to_page` 映射的对照材料。中文注释见 [拆解注释](../拆解注释/lime-内存取证模块与内存导出.md)。

### 2.4 `ftrace-hook/`（4 文件）

以 `FTRACE_OPS_FL_IPMODIFY` + `ftrace_set_filter_ip` 做函数挂钩的最小示例；关键价值在于展示 `register_kprobe` 取 `kallsyms_lookup_name` 地址（5.7+ 不再导出后）与防递归的 `within_module(parent_ip, THIS_MODULE)` 判断。中文注释见 [拆解注释](../拆解注释/ftrace-hook-ftrace挂钩与防递归.md)。

### 2.5 `kmod/`（11 文件）

用户态模块工具：`insmod.c` → `kmod_module_insert_module()` → 优先 `finit_module(fd, args, flags)`、回退 `init_module(mem, size, args)`；`lsmod.c` → `kmod_module_new_from_loaded()`，其实现读 `/proc/modules`；`modprobe.8` 与 `modprobe.d.5` 的配置语义；`libkmod-module.c` 的 `delete_module`/`finit_module`/`init_module` 直接调用点。中文注释见 [拆解注释](../拆解注释/kmod-insmod与lsmod的用户态路径.md)。

## 3. 文件清单（行数、字节）

| 文件 | 行数 | 字节 |
| --- | ---: | ---: |
| Diamorphine/LICENSE.txt | 23 | 1,456 |
| Diamorphine/Makefile | 9 | 174 |
| Diamorphine/README.md | 92 | 1,772 |
| Diamorphine/diamorphine.c | 711 | 18,505 |
| Diamorphine/diamorphine.h | 66 | 1,345 |
| ftrace-hook/LICENSE | 339 | 18,092 |
| ftrace-hook/Makefile | 9 | 170 |
| ftrace-hook/README.rst | 74 | 2,929 |
| ftrace-hook/ftrace_hook.c | 381 | 8,707 |
| kmod/COPYING | 504 | 26,431 |
| kmod/libkmod/libkmod-module.c | 2,387 | 53,363 |
| kmod/man/insmod.8.scd | 60 | 2,068 |
| kmod/man/kmod.8.scd | 38 | 717 |
| kmod/man/lsmod.8.scd | 33 | 655 |
| kmod/man/modinfo.8.scd | 67 | 2,185 |
| kmod/man/modprobe.8.scd | 228 | 9,742 |
| kmod/man/modprobe.d.5.scd | 182 | 8,306 |
| kmod/man/rmmod.8.scd | 46 | 1,420 |
| kmod/tools/insmod.c | 164 | 3,815 |
| kmod/tools/lsmod.c | 141 | 3,086 |
| LiME/LICENSE | 89 | 14,850 |
| LiME/README.md | 210 | 5,408 |
| LiME/src/disk.c | 120 | 2,759 |
| LiME/src/lime.h | 140 | 3,744 |
| LiME/src/main.c | 452 | 12,067 |
| LiME/src/tcp.c | 128 | 3,385 |
| linux/COPYING | 20 | 496 |
| linux/Documentation/admin-guide/module-signing.rst | 290 | 11,580 |
| linux/Documentation/admin-guide/tainted-kernels.rst | 186 | 9,056 |
| linux/Documentation/trace/ftrace-uses.rst | 348 | 12,150 |
| linux/Documentation/trace/kprobes.rst | 789 | 30,221 |
| linux/Documentation/trace/kprobetrace.rst | 285 | 12,517 |
| linux/fs/proc/base.c | 4,011 | 98,525 |
| linux/fs/proc/generic.c | 818 | 19,386 |
| linux/fs/proc/inode.c | 681 | 17,075 |
| linux/fs/proc/root.c | 376 | 9,089 |
| linux/include/linux/ftrace.h | 1,191 | 40,274 |
| linux/include/linux/kallsyms.h | 175 | 4,366 |
| linux/include/linux/kprobes.h | 594 | 16,642 |
| linux/include/linux/list.h | 1,213 | 36,218 |
| linux/include/linux/module.h | 1,010 | 27,907 |
| linux/include/linux/proc_fs.h | 247 | 9,236 |
| linux/include/linux/seq_file.h | 335 | 10,427 |
| linux/include/uapi/linux/module.h | 10 | 308 |
| linux/kernel/kallsyms.c | 906 | 22,750 |
| linux/kernel/kprobes.c | 3,052 | 76,148 |
| linux/kernel/module/internal.h | 406 | 12,163 |
| linux/kernel/module/kallsyms.c | 520 | 14,105 |
| linux/kernel/module/main.c | 3,417 | 88,676 |
| linux/kernel/module/procfs.c | 152 | 3,573 |
| linux/kernel/module/signing.c | 125 | 3,125 |
| linux/kernel/module/sysfs.c | 446 | 10,334 |
| linux/kernel/module/tracking.c | 129 | 3,266 |
| linux/kernel/params.c | 996 | 24,024 |
| linux/kernel/trace/ftrace.c | 8,797 | 216,926 |
| linux/LICENSES/exceptions/Linux-syscall-note | 25 | 1,258 |
| linux/LICENSES/preferred/GPL-2.0 | 359 | 18,729 |

按目录汇总：`linux/` 31 文件 860,550 字节；`Diamorphine/` 5 文件 23,252 字节；`LiME/` 6 文件 42,213 字节；`ftrace-hook/` 4 文件 29,898 字节；`kmod/` 11 文件 111,788 字节。最大文件为 `linux/kernel/trace/ftrace.c`（216,926 字节）。

## 4. 许可原文与使用边界

- `linux/COPYING`、`linux/LICENSES/preferred/GPL-2.0`、`linux/LICENSES/exceptions/Linux-syscall-note`：内核总体 GPL-2.0 WITH Linux-syscall-note；使用时逐文件保留 SPDX 与版权头。
- `Diamorphine/LICENSE.txt`：BSD-3-Clause；源文件自带版权头与 `MODULE_LICENSE("Dual BSD/GPL")`（`diamorphine.c:709`）。
- `LiME/LICENSE`：GPLv2 全文；源文件头 SPDX `GPL-2.0-only`（`LiME/src/main.c:9`）。
- `ftrace-hook/LICENSE`：GPLv2 全文；`ftrace_hook.c:21` `MODULE_LICENSE("GPL")`。
- `kmod/COPYING`：LGPL-2.1；`tools/*.c` 头 SPDX `GPL-2.0-or-later`。
- 原文只作静态阅读与拆解依据；本库新增中文说明按项目自有文字管理（MIT）。所有归档文件均为文本，无真实凭据、个人数据或运行载荷；原文中的示例命令与代码未在本机执行。

## 5. 校验

文件摘要清单为 `SHA256SUMS.txt`，条目路径相对本目录，共 57 条（不含本说明与 `SHA256SUMS.txt` 自身）。生成后在 `上游原文/` 目录执行：

```text
sha256sum -c SHA256SUMS.txt
```

或在 Windows 下用 Python `hashlib` 对照 `SHA256SUMS.txt` 逐行核对。本专题归档时用 PowerShell `Get-FileHash` 生成并逐条复验，57 条全部一致、0 条不一致（生成日期 2026-12-20）。

## 6. 引用方式

正文行号对应固定提交下的归档文件，例如 `kernel/module/main.c:3066-3087` 指本目录 `linux/kernel/module/main.c` 的第 3066 至 3087 行，而不是上游当前 `HEAD` 的行号；`Diamorphine/diamorphine.c:193-266`、`ftrace-hook/ftrace_hook.c:127-160`、`LiME/src/main.c:162-275`、`kmod/libkmod/libkmod-module.c:632-658` 同理。原文与中文补写分文件保存；结论、验证设计与版本差异说明写在专题文档中。

<!-- kb-navigation:start -->

- [Diamorphine/](Diamorphine/README.md)
- [LiME/](LiME/README.md)
- [ftrace-hook/](ftrace-hook/)
- [kmod/](kmod/)
- [linux/](linux/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
