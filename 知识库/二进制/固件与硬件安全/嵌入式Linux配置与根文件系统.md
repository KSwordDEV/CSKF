# 嵌入式 Linux 配置与根文件系统：SquashFS/overlayfs、init/procd 与 UCI

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-003（补 R-HW-03/11，细化 B-HW-01），拆解 OpenWrt 24.10（`v24.10.0`）与 Buildroot 2025.02（`2025.02`）根文件系统与配置链路的四个层面：SquashFS 镜像构建与 overlayfs 可写层挂载、init/procd（及 Buildroot SysV `rcS`）启动过程、UCI 配置与增量提交语义、只读根上的包管理与默认配置落点。随后给出一张「只读挂载与包清单核对」Shell 代码卡和对应检测映射。

- 上游原件位置与许可：固定版本源码、脚本和许可文本已按原字节归档在 [上游原文/README.md](上游原文/README.md)（目录 `上游原文/<项目名>/`），SHA-256 清单见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文 `xxx:行号` 均指该归档目录内对应文件行号。
- 证据状态：**静态摘录**（机制与代码卡均依据固定版本源码核对；未编译 OpenWrt/Buildroot 固件，未烧录设备，未在 QEMU 或实体路由器上执行脚本或采集日志）。
- 与既有命令卡的互补边界：本文解释「固件启动后根文件系统与配置在设备上如何挂载、为什么 `/etc` 修改会持久或丢失、如何从包数据库核对篡改与异常持久化」，侧重运行时机制、源码核对和现场只读核查；静态固件解包、Flash 提取、binwalk、QEMU 仿真与固件签名检查分别见 [文件系统解包](命令卡/固件命令卡/文件系统解包.md)、[binwalk提取](命令卡/固件命令卡/binwalk提取.md)、[Flash提取](命令卡/固件命令卡/Flash提取.md)、[固件解析工具](命令卡/固件命令卡/固件解析工具.md)、[固件仿真](命令卡/固件命令卡/固件仿真.md)、[qemu-user](命令卡/固件命令卡/qemu-user.md) 与 [签名与更新](命令卡/固件命令卡/签名与更新.md)。启动链签名与 MCUboot 槽位回滚见 [设备启动链与信任根/README.md](设备启动链与信任根/README.md)。
- 安全边界：代码卡与核对命令仅用于自有设备、隔离靶场或经书面授权的路由器；默认全部只读，不执行 `mount -o remount`、不写 `/etc/config`、不运行包安装/卸载或 `/etc/uci-defaults/` 脚本。

## 2. 机制与源码拆解（静态摘录）

### 2.1 SquashFS、overlayfs 与 OpenWrt preinit 挂载链

**（1）Buildroot SquashFS 镜像构建参数**

[squashfs.mk](上游原文/Buildroot/fs/squashfs/squashfs.mk) `fs/squashfs/squashfs.mk:9-37` 定义了镜像生成参数：固定 `-noappend`（不追加到已有镜像），块大小 `-b` 取自 `BR2_TARGET_ROOTFS_SQUASHFS_BS`，未选 `PAD` 时追加 `-nopad`，压缩算法默认 `gzip`（L19–33 分支可选 `lz4`/`lzo`/`lzma`/`xz`/`zstd`/`-no-compression`），最终执行 `mksquashfs $(TARGET_DIR) $@ $(ROOTFS_SQUASHFS_ARGS)`（L35–37）。[Config.in](上游原文/Buildroot/fs/squashfs/Config.in) 中默认块大小为 `128K`（L8–15、L32–33）、`BR2_TARGET_ROOTFS_SQUASHFS_PAD` 默认 `y`（L58–63）、压缩默认 `BR2_TARGET_ROOTFS_SQUASHFS4_GZIP`（L65–75）。[common.mk](上游原文/Buildroot/fs/common.mk) L80–90、L164–195 说明设备节点与权限表经 `fakeroot` 脚本装配，因此解包 SquashFS 看到属主为 root 的设备文件，并不代表构建主机是非特权直接创建设备节点。

SquashFS 本身是只读文件系统，但「固件只读根」是否在运行时成立，还取决于块设备、挂载标志与 overlay 组合：

- [fstab](上游原文/Buildroot/package/skeleton-init-sysv/skeleton/etc/fstab) `package/skeleton-init-sysv/skeleton/etc/fstab:2` 的 SysV 骨架模板写的是 `/dev/root / ext2 rw,noauto 0 1`，`/tmp`、`/run` 为 `tmpfs`（L6–7）。选用 SquashFS 的配置若仍沿用通用 fstab 中的 `rw` 字样，需核对实际挂载表；`noauto` 表示不由常规 mount 流程自动挂载，最终根挂载由内核 initramfs/init 或 fstools 决定。
- 不要只看文件系统类型判断只读：`ext4`/`f2fs` 根在 overlay 缺失或挂载失败时可能被 `MS_REMOUNT` 重挂为可写；反之 `squashfs` 根下叠加 tmpfs overlay 后，上层 `/etc` 仍然可写。

**（2）preinit 入口与挂载参数注入面**

OpenWrt 的 preinit 脚本 [preinit](上游原文/OpenWrt/package/base-files/files/etc/preinit) 关键结构：

```sh
[ -z "$PREINIT" ] && exec /sbin/init
...
boot_hook_init preinit_essential
boot_hook_init preinit_main
boot_hook_init failsafe
boot_hook_init initramfs
boot_hook_init preinit_mount_root

for pi_source_file in /lib/preinit/*; do
	. $pi_source_file
done
...
boot_run_hook preinit_main
```

（`package/base-files/files/etc/preinit:5-29`）注意 L5 的语义：环境变量 `PREINIT` **为空**时 exec `/sbin/init`，由 `/sbin/init` 设置 `PREINIT=1` 后重新进入 preinit 阶段；非空才继续 source `/lib/preinit/*` 并跑钩子。因此 `/lib/preinit/` 目录下的脚本是 preinit 阶段的代码执行点——在带可写 overlay 的设备上，向 `/lib/preinit/` 写入脚本或在启动前篡改对应 upper 文件，都会在挂载根之后、正常 init 之前执行。

[80_mount_root](上游原文/OpenWrt/package/base-files/files/lib/preinit/80_mount_root) 的 `compose_rootfs_mount_options` 与 `do_mount_root`（`80_mount_root:23-54`）把内核命令行参数直接转成 `mount_root` 参数：

```sh
	for cmdlinevar in $(cat /proc/cmdline); do
		if [ "$cmdlinevar" != "${cmdlinevar#rootfs_mount_options\.}" ]; then
			append mount_options "${cmdlinevar#rootfs_mount_options\.}"
		fi
	done
...
do_mount_root() {
	mount_root start "$(compose_rootfs_mount_options)"
	boot_run_hook preinit_mount_root
	[ -f /sysupgrade.tgz -o -f /tmp/sysupgrade.tar ] && {
		echo "- config restore -"
		cp /etc/passwd /etc/group /etc/shadow /tmp
		cd /
		[ -f /sysupgrade.tgz ] && tar xzf /sysupgrade.tgz
		[ -f /tmp/sysupgrade.tar ] && tar xf /tmp/sysupgrade.tar
		missing_lines /tmp/passwd /etc/passwd >> /etc/passwd
		missing_lines /tmp/group /etc/group >> /etc/group
		missing_lines /tmp/shadow /etc/shadow >> /etc/shadow
```

（L27–47 摘录，`missing_lines` 后为清理临时文件与 `sync`）两个安全含义：

1. 凡是能在启动前改写 `/proc/cmdline`（bootloader 环境变量、UART bootloader 命令行、未锁定启动配置）的攻击者，可以通过 `rootfs_mount_options.<选项>` 注入挂载选项字符串（L21 注释示例为 `rootfs_mount_options.compress_algorithm=zstd rootfs_mount_options.noinline_data`）。
2. `/sysupgrade.tgz`（升级保留配置归档）与 `/tmp/sysupgrade.tar` 存在时会被解包覆盖到 `/`（L43–44），并用备份中的 `passwd`/`group`/`shadow` 补齐缺失行（L45–47）。若攻击者能把归档放进 overlay 的对应位置（或升级流程未校验来源），其中携带的 `/etc/passwd`、`/etc/shadow` 或 `/etc/rc.local` 会随升级/重启进入活动根。归档解包本身使用 `tar` 无额外路径过滤参数，归档内条目路径与链接目标需在固件侧核查。

**（3）fstools 的 rootfs_data、overlayfs 与 tmpfs 回退**

[mount_root.c](上游原文/fstools/mount_root.c) `start`（`mount_root.c:34-101`）决定根重挂与可写层策略：

```c
	char *dataname = "rootfs_data";
...
	if (get_var_from_file("/proc/cmdline", "fstools_overlay_name", dataparam, sizeof(dataparam)))
		dataname = dataparam;

	data = volume_find(dataname);
...
	if (!data) {
		root = volume_find("rootfs");
		volume_init(root);
...
		mount("/dev/root", "/", NULL, MS_NOATIME | MS_REMOUNT,
		      argc < 3 ? 0 : argv[2]);
	}

	/* Check for extroot config in rootfs before even trying rootfs_data */
	if (!mount_extroot("")) {
		ULOG_NOTE("switched to extroot\n");
		return 0;
	}
...
	switch (volume_identify(data)) {
	case FS_NONE:
		ULOG_WARN("no usable overlay filesystem found, using tmpfs overlay\n");
		return ramoverlay();
...
	case FS_EXT4:
	case FS_F2FS:
	case FS_JFFS2:
	case FS_UBIFS:
		mount_overlay(data);
		break;
```

- L42–43：`fstools_overlay_name` 来自 `/proc/cmdline`，可覆盖默认的 `rootfs_data` 卷名——命令行可控时，overlay 指向的 MTD/UBI 卷也可被改指。
- L62–63：找不到 overlay 卷时调用 `mount("/dev/root", "/", NULL, MS_NOATIME | MS_REMOUNT, ...)`。标志位里**没有显式 `MS_RDONLY`**，挂载结果是否只读取决于块设备/底层文件系统原有标志和传入 `argv[2]` 选项；不能仅凭调用者预期「只读根」认定这一步是只读重挂。
- L67–70 与 L75–86：优先 `mount_extroot("")`（外部根扩展）；没有可用 overlay 文件系统（`FS_NONE`）或 JFFS2 尚未就绪（`FS_DEADCODE`）时回退 `ramoverlay()`，并打印 `no usable overlay filesystem found, using tmpfs overlay` / `jffs2 not ready yet, using temporary tmpfs overlay`。

[overlay.c](上游原文/fstools/libfstools/overlay.c) `mount_overlay`（`libfstools/overlay.c:440-491`）先挂到 `/tmp/overlay`，检查 `fs_state_get`：状态为 `FS_STATE_UNKNOWN` 时设为 `FS_STATE_PENDING`（L468–474，注意 `case` 落入下一分支的贯穿写法），处于 `FS_STATE_PENDING` 时调用 `overlay_delete(overlay_mp, true)` 清空未初始化完成的上层内容（L475–478，日志 `overlay filesystem has not been fully initialized yet`）。随后执行关键切换与回退：

```c
	if (mount_move("/tmp", "", "/overlay") || fopivot("/overlay", "/rom")) {
		ULOG_ERR("switching to %s failed - fallback to ramoverlay\n", fs_name);
		return ramoverlay();
	}
```

（L485–488）持久 overlay 挂载/pivot 失败会**静默降级到 tmpfs 内存 overlay**（仅串口/ulog 报错）。这解释了两类常见误判：① 现场看到 `/` 是 `overlay` 类型且可写，不代表写入会跨重启保留（可能是 tmpfs overlay）；② 重启后配置「自动消失」可能是 `ramoverlay` 回退、上层处于 `PENDING` 被清空，而不一定是固件「自动恢复出厂」。

[mount.c](上游原文/fstools/libfstools/mount.c) `fopivot`（`libfstools/mount.c:114-161`）与 `ramoverlay`（L167–173）给出了 overlayfs 的具体参数和回退实现：

```c
	snprintf(mount_options, sizeof(mount_options), "lowerdir=/,upperdir=%s,workdir=%s",
		 upperdir, workdir);
...
	/*
	 * Overlay FS v23 and later requires both a upper and
	 * a work directory, both on the same filesystem, but
	 * not part of the same subtree.
	 * We can't really deal with these constraints without
	 * creating two new subdirectories in /overlay.
	 */
	if (mkdir(upperdir, 0755) == -1 && errno != EEXIST)
		return -1;

	if (mkdir(workdir, 0755) == -1 && errno != EEXIST)
		return -1;
...
	if (mount(overlay, "/mnt", "overlay", MS_NOATIME, mount_options)) {
		ULOG_ERR("mount failed: %m, options %s\n", mount_options);
		return -1;
	}

	return pivot("/mnt", ro_root);
```

（`mount.c:129-160`）`ramoverlay` 则执行 `mount("tmpfs", "/tmp/root", "tmpfs", MS_NOATIME, "mode=0755")` 后 `fopivot("/tmp/root", "/rom")`（L169–172），即下层层根变为 `/rom`、上层为内存 tmpfs。现场取证时可直接在挂载命名空间内读 `/rom`（只读下层层根的目录视图，若 `/rom` 已被后续 pivot/清理则以下方挂载表核对）区分「SquashFS 原始内容」与「overlay 上层修改」。持久 overlay 中修改下层层根文件时，内核 overlayfs 会把文件复制到 upperdir（copy-up），删除下层文件通过 whiteout 表示（具体形式取决于内核 overlayfs 实现）。

### 2.2 init/procd 与 Buildroot SysV 启动链

**（1）Buildroot SysV `rcS`**

Buildroot 的 [rcS](上游原文/Buildroot/package/initscripts/init.d/rcS)（`package/initscripts/init.d/rcS:7-26`）是简单的 POSIX shell 循环：按字典序遍历 `/etc/init.d/S??*`，`[ ! -f "$i" ] && continue` 跳过悬空符号链接；`.sh` 后缀脚本在子 shell 中 `set start` 后 `. $i`（source 执行，L13–20），其余文件执行 `$i start`（fork 子进程，L21–24）。这意味着 `/etc/init.d/S*` 下新增一个指向可写分区（如 `/tmp`、`/overlay`）的非悬空符号链接，即使脚本本体在只读 SquashFS 之外，也会被 `rcS` 当启动项执行；同样地，`S??*` 按 shell glob 字典序而非严格的数字位宽排序（如 `S9` 与 `S10` 的字典序关系需按字符比较理解）。

**（2）procd 状态机与运行级脚本调度**

OpenWrt 的 PID 1 是 procd。[procd.c](上游原文/procd/procd.c) `main`（`procd.c:93-143`）解析 `-I`/`-R` 等参数后初始化 `ulog` 与 `uloop`；PID 1 身份进入 `procd_state_next()` 状态推进。核心状态迁移与日志标记在 [state.c](上游原文/procd/state.c) `state_enter`（`state.c:128-216`）：

| 状态 | 关键日志（`LOG(...)` 原文字符串） | 动作与安全含义 |
| --- | --- | --- |
| `STATE_EARLY` | `- early -`（L135） | `watchdog_init(0)`、`hotplug("/etc/hotplug.json")`、`procd_coldplug()`（L136–138）。hotplug 规则与 coldplug 触发的脚本在多数服务启动前运行。 |
| `STATE_UBUS` | `- ubus -` 或 `- ubus (running as root!) -`（L148、L154） | 查 `getpwnam("ubus")`；存在该用户则建家目录、`chown` 并以 `ubus` 身份 `service_start_early("ubus", "/sbin/ubusd", ...)`（L158），不存在则日志告警 `running as root!` 并以 root 运行。精简/裁剪固件缺 `ubus` 账号是明显的权限异常信号。 |
| `STATE_INIT` | `- init -`（L162） | `procd_inittab()` 后依次 `procd_inittab_run("respawn"/"askconsole"/"askfirst"/"sysinit")`（L164–167），完成切 syslog（L170）。`sysinit` 对应 `/etc/inittab` 中的运行级脚本调用。 |
| `STATE_RUNNING` | `- init complete -`（L174） | 运行 `respawnlate`、`askconsolelate`（L175–176）。从 `- early -` 到 `- init complete -` 是正常启动基线序列。 |
| `STATE_SHUTDOWN` / `STATE_HALT` | `- shutdown -`、`- SIGTERM processes -`、`- SIGKILL processes -`（L183、L190、L194） | 停机先停 inittab 动作；HALT 先 `kill(-1, SIGTERM)`（排除调用者自身进程组语义的 `kill(-1,...)` 向可发信号进程群发），`sync()`、等 1 秒，再 `kill(-1, SIGKILL)`（L191–197）。异常看门狗复位不会走完整优雅停机序列。 |

[inittab.c](上游原文/procd/inittab.c) `runrc`（`inittab.c:177-187`）处理 `/etc/inittab` 的 `rcS` 动作：参数不足 `argv[1]`/`argv[2]` 时打 `ERROR("valid format is rcS <S|K> <param>\n")` 并直接 return（注意这条错误分支**不调用 `rcdone`**，会卡住当前 `STATE_INIT` 状态推进）；正常路径调用 `rcS(a->argv[1], a->argv[2], rcdone)`，空队列或 `rcS` 立即返回非 0 时走 `rcdone` → `procd_state_next()`（L172–175、L184–186）。

[rcS.c](上游原文/procd/rcS.c) 执行 `/etc/rc.d/` 下的 K/S 链接：

- 路径宏：`init_d_path = "/etc/init.d"`、`rc_d_path = "/etc/rc.d"`（`rcS.c:36-37`）；`rcS(pattern, param, cb)` 遍历 `rc_d_path`（`/etc/rc.d`），`q.max_running_tasks = 1`（L200–206），所以开机/关机运行级脚本默认串行执行，一个阻塞脚本会拖慢整个启动队列；而 `rc_init` 构造函数给单服务队列 `r.max_running_tasks = 8`（L219–223），`ubus call service` 触发的单服务 start/stop 可并发到 8 个任务。
- 子进程上下文 `q_initd_run`（L72–110）：`fork` 后把 stdin 重定向到 `/dev/null`、stdout/stderr 合并进 pipe 交 `ustream` 读取（L100–103），`execlp(s->file, s->file, s->param, NULL)`，失败 `exit(1)`（L108–109）。脚本启动参数错误表现为退出码 1 加 stderr 管道输出。
- 超时与去重：`add_initd` 对 `stop`/`shutdown` 设置 `run_timeout = 15000`、`cancel_timeout = 10000`（毫秒，L163–166），其他动作未在此设超时；`param == "running"` 时若同名任务已在活动/非活动队列则去重跳过（L151–154）。

### 2.3 UCI 配置存储、delta 与默认配置生成

UCI（Unified Configuration Interface）把 `/etc/config/<package>` 的配置文件与内存/磁盘上的增量（delta）分开管理。核心常量在 [uci.h](上游原文/uci/uci.h) L39–43：

```c
#define UCI_CONFDIR "/etc/config"
#define UCI_SAVEDIR "/tmp/.uci"
#define UCI_CONF2DIR "/var/run/uci"
#define UCI_DIRMODE 0700
#define UCI_FILEMODE 0600
```

[libuci.c](上游原文/uci/libuci.c) `uci_alloc_context`（`libuci.c:48-70`）默认设置 `ctx->flags = UCI_FLAG_STRICT | UCI_FLAG_SAVED_DELTA`（L59），`savedir` 为 `/tmp/.uci` 并 `uci_add_delta_path(ctx, uci_savedir)`（L63–64）加入增量搜索路径。这造成一个只读根下极易误判的现象：

- `uci_save`（[delta.c](上游原文/uci/delta.c) `delta.c:464-497`）：`!p->has_delta` 时走 `uci_commit`；有 delta 时确保 `ctx->savedir` 存在（不存在则 `mkdir`，L486–491），把增量写入 `<savedir>/<package>`（L496 `asprintf` 路径）。由于 `/tmp` 通常是 tmpfs，**在只读 `/etc/config` 上，`uci_save` 仍可能成功并落盘到内存文件系统 `/tmp/.uci`**——写入者看到成功返回，重启后却丢失。
- `uci_delta_save`（`delta.c:69-97`）把单条变更写为 `命令字符<section>.<option>='value'` 形式（删除无值项只写 `命令字符<section>.<option>`，L82–83），单引号用 `'\''` 转义（L90–94）。因此直接审计 `/tmp/.uci/` 下的文件可看到「尚未提交到 `/etc/config` 的修改」，其属主/内容若包含异常网络或启动项配置是高价值信号（文件内容本身是文本增量，不是完整 UCI 配置文件）。
- `uci_file_commit`（[uci/file.c](上游原文/uci/file.c) `file.c:736-830`）才真正把配置写回 `/etc/config`：
  1. `uci_config_path`（L722–734）先 `UCI_ASSERT(ctx, uci_validate_package(name))` 校验包名（拒绝路径分隔等非法包名），再拼 `%s/%s`（L727–731）。
  2. 打开原文件加锁（L759）；`has_delta` 且非 `overwrite` 时先保存自己的 delta、释放并 `uci_import` 重读磁盘最新配置再 `uci_load_delta`（L763–789），用于合并其他进程的并发修改。
  3. 用 `mkstemp` 在配置同目录创建 `.名称.uci-XXXXXX` 临时文件（L754–756、L792），`flock(LOCK_EX)`（L796），`uci_export` 后 `fflush` + `fsync`（L806–809）。
  4. 最后 `realpath(p->path, NULL)` 解析真实路径，核对 `stat` 后 `chmod(filename, statbuf.st_mode)` 并 `rename(filename, path)` 原子替换（L821–825）。

安全拆解结论：若 `/etc/config` 所在文件系统是真正只读且没有 overlay 上层（或上层已满只读挂载失败），`mkstemp` 或最终 `rename` 会因 `EROFS` 失败并抛 `UCI_ERR_IO`（L793–794、L822–824）。而在 SquashFS+持久 overlay 上，`rename` 会触发下层文件的 copy-up：原文件权限位被复制到临时文件，替换后 `/etc/config/<pkg>` 成为持久 overlay 的 upper 文件，之后每次启动都覆盖 SquashFS 中的出厂值。因此「出厂默认配置」与「当前生效配置」的差异定位在 overlay upper 层（`upperdir` 下的 `etc/config/` 与 delta 文件），不能只比对 SquashFS 镜像哈希。

OpenWrt 侧围绕 UCI 的三个首启/默认脚本要点：

1. [config_generate](上游原文/OpenWrt/package/base-files/files/bin/config_generate)（`bin/config_generate:3-8`）：`CFG=/etc/board.json`；若 `board.json` 非空不存在（`[ -s $CFG ]` 为假）则运行 `/bin/board_detect || exit 1`（L7）；当 `/etc/config/network` 与 `/etc/config/system` **同时非空**时直接 `exit 0`（L8）。随后用 `uci -q batch <<-EOF` 写入 bridge 等网络配置（L13–22）。攻击面与排障点：只读根+无持久 overlay 时，如果每次启动生成的配置没落盘或被擦除，`network`/`system` 每次重新生成；反过来，如果 upper 层残留了旧的非空 `network`/`system`，设备刷机后仍可能沿用旧网络参数（只保留配置升级或残留 upper 未清理时）。
2. [functions.sh](上游原文/OpenWrt/package/base-files/files/lib/functions.sh) 包安装后处理（`lib/functions.sh:350-388`）：先按 `${root}/usr/lib/opkg/info/${pkgname}.list`（L350–351）与 `${root}/lib/apk/packages/${pkgname}.list`（L355–356）两套路径识别包文件清单——**OpenWrt 24.10 同时存在 opkg 与 apk 两套清单/数据库路径引用**；有 `/etc/uci-defaults/` 条目时（L374–380），先 `mkdir -p /tmp/.uci`，逐行 source 存在的 `/etc/uci-defaults/` 脚本，成功（`&&`）后 `rm -f "$i"` 删除该脚本，最后 `uci commit`；另外还会 source `${root}/usr/lib/opkg/info/${pkgname}.postinst-pkg`（L385–387）。核对意义：`/etc/uci-defaults/` 下残留脚本通常意味着首启默认配置未执行或执行失败未删（下次启动会继续尝试执行）；已提交的持久修改在 `/etc/config` 与 overlay upper 中，而 `/etc/uci-defaults` 已删项不会再自动重放。
3. [50-root-passwd](上游原文/OpenWrt/package/base-files/files/etc/uci-defaults/50-root-passwd)（`etc/uci-defaults/50-root-passwd:3-16`）：读取 `/etc/board.json` 的 `credentials` 对象；若 `root_password_hash` 非空，用 `sed -i "s|^root:[^:]*|root:$root_password_hash|g" /etc/shadow` 替换 root 哈希字段；若 `root_password_plain` 非空，则通过两次 `echo` 管道喂给 `passwd root`（L13–15）。核对与防御含义：固件定制流程若把明文写入 `board.json` 的 `credentials.root_password_plain`，该字段会留在 SquashFS/upper 的 `board.json` 中（即便脚本执行后被 `rm -f` 删除的是 uci-defaults 脚本本身，而不是 `board.json`）；审计时只检查字段是否存在与文件权限，不把真实哈希/口令值打印进报告。

### 2.4 只读根、failsafe 模式与持久化面汇总

只读根不等于「不可持久化」。按本批源码与挂载链，写入口可分为五类，安全排查和检测映射都应逐类核对：

| 写入位置/机制 | 典型路径或来源 | 重启后是否保留 | 源码依据与误判点 |
| --- | --- | --- | --- |
| 持久 overlay 上层（`/overlay/upper/...`） | `/etc`、`/usr/bin`、`/etc/init.d`、`/lib/preinit` 的 upper 覆盖与新增文件；删除表现为 whiteout | 保留（除非 upper 损坏被 `overlay_delete`、恢复出厂或进入 `ramoverlay`） | `mount.c:129-160` `fopivot`；比对 `/rom`（或 SquashFS 原层）与合并视图差异最直接 |
| tmpfs/内存 overlay | `ramoverlay()` 的 `/tmp/root`（后 pivot 到 `/` 上层） | 不保留 | `overlay.c:485-488`、`mount.c:167-173`；可写但断电/重启即失，常发生在无 `rootfs_data` 或挂载失败时 |
| UCI delta 暂存目录 | `/tmp/.uci/<package>`（默认 `UCI_SAVEDIR`） | 不保留 | `uci.h:40`、`delta.c:486-497`；`/etc/config` 只读时 `uci_save` 仍可成功，造成「配置已改但不生效/重启丢」错觉 |
| failsafe 恢复配置归档 | `/sysupgrade.tgz`、`/tmp/sysupgrade.tar` | 解包后内容落入上层；归档本身是否留存取决于后续流程 | `80_mount_root:39-51`；开机解包覆盖配置与账号文件，是升级后异常账号/脚本出现的排查点 |
| 外部根扩展（extroot） | `mount_extroot("")` 或 `mount_extroot("/tmp/overlay")` 配置的外部块设备 | 保留在外部介质上 | `mount_root.c:67-70`、`overlay.c:463-466`：设备优先切到 extroot，仅检查内部 Flash 镜像会漏掉实际生效根 |

failsafe（故障安全）模式源码见 [40_run_failsafe_hook](上游原文/OpenWrt/package/base-files/files/lib/preinit/40_run_failsafe_hook)（`lib/preinit/40_run_failsafe_hook:4-14`）：

```sh
run_failsafe_hook() {
    [ "$pi_preinit_no_failsafe" = "y" ] && return
    if [ "$FAILSAFE" = "true" ]; then
	lock /tmp/.failsafe
	boot_run_hook failsafe
	while [ ! -e /tmp/sysupgrade ]; do
	    lock -w /tmp/.failsafe
	done
	exit
    fi
}
```

- `FAILSAFE` 变量为 `true` 时，拿锁 `/tmp/.failsafe`、运行 `failsafe` 钩子后，在 `while [ ! -e /tmp/sysupgrade ]` 循环中 `lock -w` 自旋等待——只要 `/tmp/sysupgrade` 文件被创建（常规流程由用户完成失败后确认刷写）就退出循环并 `exit` preinit 分支，不进入正常挂载与启动流程。
- 若 `/tmp` 是内存 tmpfs，`/tmp/sysupgrade` 在正常重启后消失；但如果攻击者在设备启动早期网络/串口可达且 failsafe 服务暴露时介入，failsafe 环境本身的配置与网络可达性需在靶场中单独核对（本批未展开 failsafe 网络脚本源码，检测项只写启动模式信号，不断言具体监听端口）。

## 3. 只读挂载与包清单核对代码卡与检测映射

### 3.1 代码卡：只读挂载与包清单核对

语言/运行时：POSIX Shell（`sh`，兼容 BusyBox `ash`） ｜ 平台与架构：OpenWrt 24.10 / Buildroot 2025.02 嵌入式 Linux（不限 CPU 架构） ｜ 依赖与版本：`awk`、`grep`、`tr`（OpenWrt BusyBox 或 coreutils 默认提供）；目标固件为 `v24.10.0` 或 `2025.02` 系发行 ｜ 前提与权限：仅在自有设备或书面授权隔离靶场运行；普通用户即可读取大部分挂载与清单项，读取 `/usr/lib/opkg` 权限受限文件、`/etc/shadow` 状态统计需 root（本脚本不读取口令哈希内容） ｜ 动作：只读采集 `/proc/mounts` 与 `/proc/cmdline`，核对 `/`、`/rom`、`/overlay` 只读/可写标志、overlay 类型与回退迹象、UCI 暂存目录、opkg/apk 包文件清单与磁盘缺失项、`/etc/uci-defaults/` 残留，输出结构化文本报告 ｜ 占位符：`<SCRIPT_FILE>`（仅用于校验行指代脚本保存路径；脚本体内无占位符） ｜ 证据状态：文档核对

脚本把「只读预期」分成两个独立判断：SquashFS 下层层根（`/rom` 或底层挂载项）是否只读，以及合并后的 `/` 是否允许写。默认策略是 SquashFS 镜像设备期待 `/` 只读或带持久 overlay 受控写，脚本不预设「必须 ro」而漏报 `ramoverlay`：它同时报告原始挂载选项中的 `ro`/`rw` 与 overlay 源设备类型，由报告审阅者按预期基线判定。判断 `ro` 采用逗号分隔的精确字段匹配（如 `,ro,`），避免把 `errors=remount-ro` 误判成只读挂载；也不用 `[ -w /etc/config ]` 判断文件系统是否只读，因为 `-w` 只测访问权限位，root 在只读挂载上同样会得到「可写」。

下面代码块保存为 `ro_manifest_check.sh` 后可在目标设备以 `sh ro_manifest_check.sh` 运行，全部操作只读，报告输出到标准输出。本卡为单段完整脚本（`ro_manifest_check.sh 第 1/1 段：只读挂载、UCI 暂存与包清单核对`），函数内按 2–4 条语句粒度给出注释。

```sh
#!/bin/sh
# ro_manifest_check.sh 第 1/1 段：只读挂载、UCI 暂存与包清单核对（仅输出到 stdout，不写目标文件）
# 退出码：0 = 无 FAIL 项（WARN 不导致非零）；1 = 至少一项 FAIL（如清单文件缺失、清单含越界路径）
fail_count=0
warn_count=0
# report <级别> <主题> <详情>：统一打印并计数，便于日志平台按首个字段分流。
report() {
    level=$1; topic=$2; shift 2
    printf '%s %s %s\n' "$level" "$topic" "$*"
    case "$level" in
        FAIL) fail_count=$((fail_count + 1)) ;;
        WARN) warn_count=$((warn_count + 1)) ;;
    esac
}
# has_mount_flag <挂载选项串> <目标标志>：按逗号切分精确匹配 ro/rw，排除 remount-ro 子串干扰。
has_mount_flag() {
    case ",$1," in *",$2,"*) return 0 ;; *) return 1 ;; esac
}
# 1. 根挂载只读性：/proc/mounts 第 2 列为挂载点、第 3 列类型、第 4 列挂载标志。
root_line=$(awk '$2 == "/" {print $3 " " $4; exit}' /proc/mounts 2>/dev/null)
root_type=${root_line%% *}; root_opts=${root_line#* }
if [ -z "$root_line" ]; then
    report FAIL ROOT_STAT "/proc/mounts 中未找到 / 挂载项"
elif [ "$root_type" = "squashfs" ] && has_mount_flag "$root_opts" "ro"; then
    report OK ROOT_STAT "type=squashfs options=$root_opts"
else
    report WARN ROOT_STAT "非只读 squashfs 根，可能为 overlay/tmpfs/可写块根：type=$root_type options=$root_opts"
fi
# 2. 底层只读层 /rom 与可写上层 /overlay：检查上层文件系统类型与挂载标志，识别 tmpfs 回退。
rom_opts=$(awk '$2 == "/rom" {print $4; exit}' /proc/mounts 2>/dev/null)
ovl_line=$(awk '$2 == "/overlay" {print $3 " " $4; exit}' /proc/mounts 2>/dev/null)
if [ -n "$rom_opts" ]; then
    if has_mount_flag "$rom_opts" "ro"; then
        report OK ROM_STAT "options=$rom_opts"
    else
        report WARN ROM_STAT "底层 /rom 非只读标志：options=$rom_opts"
    fi
else
    report INFO ROM_STAT "无独立 /rom 挂载项（非 overlay 布局或已完成其他 pivot）"
fi
# /overlay 为 tmpfs 说明持久上层未生效（回退 ramoverlay 或挂载失败降级）。
if [ -z "$ovl_line" ]; then
    report INFO OVERLAY_STAT "未挂载 /overlay（可能无 rootfs_data、extroot 或纯只读运行）"
else
    ovl_type=${ovl_line%% *}; ovl_opts=${ovl_line#* }
    report INFO OVERLAY_STAT "type=$ovl_type options=$ovl_opts"
    if [ "$ovl_type" = "tmpfs" ]; then
        report WARN OVERLAY_RAM "overlay 上层为 tmpfs，写入重启后不保留（核对串口 ramoverlay 回退日志）"
    fi
fi
# 3. 内核命令行注入面：仅提取 fstools 相关参数键值，不输出其他 cmdline 全文。
cmdline_hits=$(tr ' ' '\n' < /proc/cmdline 2>/dev/null | awk '/^fstools_overlay_name=|^rootfs_mount_options\./ {print}' | tr '\n' ' ')
if [ -n "$cmdline_hits" ]; then
    report WARN CMDLINE_OPTS "存在 overlay 卷名或挂载选项注入参数：$cmdline_hits"
else
    report OK CMDLINE_OPTS "未发现 fstools_overlay_name / rootfs_mount_options.* 覆盖参数"
fi
# 4. UCI 暂存与只读配置面：/tmp 应为 tmpfs；统计 /tmp/.uci 增量文件数与 /etc/uci-defaults 残留数。
tmp_type=$(awk '$2 == "/tmp" {print $3; exit}' /proc/mounts 2>/dev/null)
if [ "$tmp_type" = "tmpfs" ]; then
    report OK TMPFS_STAT "/tmp 为 tmpfs（UCI 默认 savedir=/tmp/.uci 所在内存盘）"
else
    report WARN TMPFS_STAT "/tmp 类型异常：${tmp_type:-未挂载}（非 tmpfs 时临时文件可能持久化）"
fi
# 统计目录内普通文件数量；不使用 find 外部命令以保持 BusyBox 精简环境兼容。
count_regular_files() {
    dir=$1; total=0
    [ -d "$dir" ] || { printf '0'; return; }
    for item in "$dir"/*; do
        [ -f "$item" ] || continue  # 空目录时 glob 展开成字面量，-f 为假即跳过
        total=$((total + 1))
    done
    printf '%s' "$total"
}
delta_count=$(count_regular_files /tmp/.uci)
default_count=$(count_regular_files /etc/uci-defaults)
[ "$delta_count" -gt 0 ] && report WARN UCI_DELTA "存在 $delta_count 个未提交 UCI delta 文件（/tmp/.uci/）"
[ "$default_count" -gt 0 ] && report WARN UCI_DEFAULTS "/etc/uci-defaults 残留 $default_count 个脚本（首启未执行或失败未删）"
[ "$delta_count" -eq 0 ] && [ "$default_count" -eq 0 ] && report OK UCI_STATE "无暂存 delta 与 uci-defaults 残留"
# 5. 包文件清单核对：同时兼容 opkg 与 apk 目录；一个包清单缺文件累计缺失数，越界路径单列 FAIL。
missing_total=0; unsafe_total=0; list_count=0
check_list_dir() {
    dir=$1; db_label=$2
    for list in "$dir"/*.list; do
        [ -f "$list" ] || continue  # 跳过无匹配 glob 字面量与悬空链接
        list_count=$((list_count + 1))
        shown=0
        # 用输入重定向而非管道喂 while，避免子 shell 导致计数变量丢失。
        while IFS= read -r path; do
            [ -z "$path" ] && continue
            case "$path" in
                /*) ;;
                *) unsafe_total=$((unsafe_total + 1)); continue ;;
            esac
            case "$path" in */../*|*/..) unsafe_total=$((unsafe_total + 1)); continue ;; esac
            if [ ! -e "$path" ] && [ ! -L "$path" ]; then
                missing_total=$((missing_total + 1))
                # 每包最多打印 10 条缺失路径，防止异常固件输出撑爆串口/SSH 会话日志。
                if [ "$shown" -lt 10 ]; then
                    report WARN MANIFEST_MISSING "$db_label $(basename "$list" .list) 缺文件 $path"
                    shown=$((shown + 1))
                fi
            fi
        done < "$list"
    done
}
# 按数据库实际存在性检查；OpenWrt 24.10 源码同时引用两套路径（functions.sh L350-356）。
[ -d /usr/lib/opkg/info ] && check_list_dir /usr/lib/opkg/info opkg
[ -d /lib/apk/packages ] && check_list_dir /lib/apk/packages apk
if [ "$list_count" -eq 0 ]; then
    # 清单数为 0 不代表无包（精简 Buildroot 镜像可能不带 .list），标 WARN 而非 FAIL。
    report WARN MANIFEST_DB "未发现 .list 包文件清单（opkg/apk 目录缺失或固件未附带清单）"
else
    report INFO MANIFEST_DB "已核对 $list_count 份包文件清单"
fi
if [ "$missing_total" -gt 0 ]; then
    report FAIL MANIFEST_MISSING_SUM "包清单所列文件共缺失 $missing_total 个（疑似裁剪、手动删改或清单与根不同步）"
else
    report OK MANIFEST_MISSING_SUM "清单所列文件均存在"
fi
if [ "$unsafe_total" -gt 0 ]; then
    report FAIL MANIFEST_UNSAFE_PATH "包清单含 $unsafe_total 条非绝对路径或 .. 越界条目（正常包管理器不应生成）"
fi
# 6. 汇总：WARN 只提示复核，FAIL 才使脚本返回非零。
report INFO SUMMARY "fail=$fail_count warn=$warn_count"
if [ "$fail_count" -eq 0 ]; then exit 0; else exit 1; fi
```

条件：在已挂载根文件系统的目标设备 shell 上运行；脚本只读 `/proc/mounts`、`/proc/cmdline` 和包清单文件，不读取 `/etc/shadow`、不执行 `uci` 写命令、不改动挂载与包数据库；非 root 运行时如遇个别目录权限拒绝，`[ -f ]`/`while read` 会跳过不可读清单，此时 `list_count` 偏少，应结合输出中的 `MANIFEST_DB` 行判断。
检测/噪声：脚本自身只产生普通文件读取（`open`/`read`）和子进程 `fork` 开销，在主机侧通常无专门告警；噪声主要来自运维巡检脚本自身触发 EDR/Falco 的 shell 执行与子进程规则（ATT&CK T1059.004 命令与脚本解释：Unix Shell，写卡时核对）。脚本输出的 `WARN OVERLAY_RAM`、`WARN CMDLINE_OPTS`、`FAIL MANIFEST_*` 对应下方 3.2 节的真实攻击/异常观测面。
校验：`sh -n <SCRIPT_FILE>`（在保存脚本的 Linux 主机或目标 BusyBox `ash` 上执行；`sh -n` 只做语法解析不执行命令；也可加 `shellcheck -s sh <SCRIPT_FILE>` 做静态检查——本批未实际运行 shellcheck，写卡时核对）。

### 3.2 机制级检测观测与核对清单

下表把源码中的具体分支映射到可采集信号、字段与误报边界。ATT&CK 编号除有把握的项外标「写卡时核对」，避免凭记忆写错子技术编号。

| 观测面 | 信号与日志/事件字段 | 对应源码分支与异常含义 | 误报边界与 ATT&CK 映射 |
| --- | --- | --- | --- |
| overlay 回退 tmpfs | 串口/kmsg/`dmesg`/`logread` 中 `no usable overlay filesystem found, using tmpfs overlay`、`jffs2 not ready yet, using temporary tmpfs overlay`、`switching to %s failed - fallback to ramoverlay`；挂载表中 `/overlay` 类型为 `tmpfs` 或 `/rom` 存在但上层非预期块设备 | `mount_root.c:75-86`、`overlay.c:485-488`：持久层不可用、未格式化完成或挂载失败；此时 root 写入的配置与后门重启即失 | 新机首次启动未格式化 JFFS2 出现 `jffs2 not ready yet` 属正常一次性过程；格式化后重启仍反复出现才是异常。ATT&CK：写卡时核对（可关联启动/持久化相关类别，具体子技术核库） |
| upper 层文件系统状态重置 | `overlay filesystem has not been fully initialized yet`、`unable to set filesystem state`、`rootfs_data:... is already mounted as %s`（`overlay.c:451,472,476`） | `FS_STATE_PENDING` 触发 `overlay_delete` 清空上层：异常断电发生在首次写 overlay 初始化阶段会清掉部分修改 | 首次出厂上电或正常恢复出厂（`firstboot`/擦除 overlay）同样触发清空，需结合变更工单时间线区分 |
| 启动命令行覆盖参数 | `/proc/cmdline` 中出现 `fstools_overlay_name=`、`rootfs_mount_options.`；bootloader 环境审计中对应参数被改写 | `80_mount_root:27-31`、`mount_root.c:42-43`：重定向 overlay 卷或注入挂载选项 | 厂商特定压缩挂载优化会合法使用 `rootfs_mount_options.compress_algorithm=`，需对照该型号固件默认 bootargs 白名单。ATT&CK：写卡时核对（Boot or Logon Initialization Scripts / Pre-OS 相关候选） |
| 启动链阶段停滞或缺失 | 串口/syslog 中 `- early -` → `- ubus -` → `- init -` → `- init complete -` 顺序；`- ubus (running as root!) -`；`valid format is rcS <S\|K> <param>`；脚本 `exit(1)` 伴随 stderr 输出 | `state.c:135-174`、`inittab.c:179-186`、`rcS.c:100-109`：`ubus` 以 root 运行说明 `/etc/passwd` 缺 `ubus` 用户；`rcS` 格式错误导致 `runrc` 不回调 `rcdone`，系统停在 `- init -` | 定制裁剪固件若有意去掉 `ubus` 账号需核对固件构建配置；长期停在 `- init -` 也可能是网络存储挂载阻塞而非攻击 |
| 配置提交失败与 tmpfs delta 残留 | 进程 stderr 中 UCI `UCI_ERR_IO` 对应错误文本 `"I/O error"`（`libuci.c:34` `uci_errstr` 表原文）；`/tmp/.uci/*` 文件创建事件与内容 | `file.c:792-825` 在只读层 `mkstemp`/`rename` 失败；`delta.c:486-497` 在 tmpfs 写 delta 成功 | 正常运维在 `uci commit` 前已有 `/tmp/.uci` delta；跨多个重启周期观察同一 delta 长期未 commit 或包含陌生 `network`/`firewall`/`system` 段才有指向性 |
| 首启默认脚本与升级归档滥用 | `/etc/uci-defaults/` 非空且跨重启不减少；文件事件监控 `/sysupgrade.tgz`、`/tmp/sysupgrade.tar` 创建与 `tar` 解包、`cp /etc/passwd /etc/group /etc/shadow /tmp`；`/etc/passwd`、`/etc/shadow` 非授权变化 | `functions.sh:374-380`（成功 source 后 `rm -f`）、`80_mount_root:39-51`（开机解包恢复并补账号行）、`50-root-passwd:6-16`（改 `/etc/shadow`） | 官方 sysupgrade 保留配置升级、出厂首启都会命中；只有非升级窗口出现 `/sysupgrade.tgz` 或解包后账号列表新增陌生条目才是强异常。ATT&CK：T1059.004（Unix Shell，有把握）、T1136（Create Account 候选，写卡时核对） |
| overlay upper 直接落地后门与启动项 | 文件完整性监控对比 `/rom/etc/...`（下层）与合并视图 `/etc/...`、`/usr/bin/...`；监控 upperdir 中新增 `/etc/init.d/S*` 链接、`/etc/rc.d/S*` 链接、`/lib/preinit/*` 文件 | `rcS.c:36-37,200-206`、`inittab.c:177-186`、`preinit:19-21`：`/etc/init.d` 新增脚本或改 `/lib/preinit` 脚本均获开机执行；仅改 SquashFS 原镜像哈希发现不了 overlay upper 新增文件 | 运维安装软件包（`opkg`/`apk add`）天然在 upper 写大量文件；需把包管理器写入窗口与包清单外写入区分。ATT&CK：T1546（Event Triggered Execution）/T1037（Boot or Logon Initialization Scripts）候选，写卡时核对具体子技术 |
| 包清单篡改掩盖文件替换 | 清单文件（`/usr/lib/opkg/info/*.list`、`/lib/apk/packages/*.list`）自身的 mtime/ctime 与 upper 存在性；对比清单路径集合与 SquashFS `/rom` 原层路径集合 | `functions.sh:350-356` 只按清单触发模块加载与默认脚本执行；若攻击者替换二进制后同步修改 `.list`（`.list` 本身不含哈希，只有路径列表），「存在性核对」不会报缺失 | **关键限制**：OpenWrt `.list` 文件只列路径不含文件哈希；完整性比对不能只看「文件是否存在」，必须结合固件原始镜像 SquashFS 哈希或固件签名校验。ATT&CK：写卡时核对（可核对 T1554 Compromise Client Executable 或 T1565 数据篡改相关项，勿直接照搬） |

**核对清单（人工/脚本现场复核顺序）**：

1. 先取 `/proc/mounts`、`/proc/self/mountinfo`、`/proc/cmdline` 三份只读快照，确认根类型（`squashfs`/`ubifs`/`ext4`/`overlay`）、`ro`/`rw` 精确标志、`/overlay` 底层块设备还是 `tmpfs`。
2. 有持久 overlay 时，枚举 `upperdir`（常见为 `/overlay/upper`，具体以 `fopivot` 挂载参数 `upperdir=` 为准）中的文件与字符设备白化标记，和只读 SquashFS 原层路径比对；优先关注 `/etc/init.d/`、`/etc/rc.d/`、`/etc/config/`、`/etc/preinit` 与 `/lib/preinit/`、`/etc/profile.d/`、`/etc/hotplug.d/`。
3. 用 opkg/apk 包清单核对「清单内文件是否缺失」与「关键目录内是否存在不属于任何清单且非配置目录的文件」，并明确 `.list` 不含哈希的局限。
4. 查 `/tmp/.uci/` 增量文件（未提交修改）、`/etc/uci-defaults/` 残留脚本、`/etc/board.json` 是否含 `credentials` 字段（只看键名不看值）、`/sysupgrade.tgz` 是否存在。

## 预期输出与失败分支

代码卡脚本在终端按行输出 `<级别> <主题> <详情>`，最后输出 `INFO SUMMARY fail=<N> warn=<M>`：

- 典型正常 SquashFS + 持久 overlay 基线（示例为预期形态说明，非实测输出）：`WARN ROOT_STAT ... type=overlay options=rw,...`（根是 overlay 时 `rw` 为正常设计，不算入侵证据）、`INFO OVERLAY_STAT type=jffs2/ubifs/ext4 ...`、`OK CMDLINE_OPTS`、`OK UCI_STATE`、`OK MANIFEST_MISSING_SUM`、`INFO SUMMARY fail=0 warn=1`，退出码 `0`。
- `rc=0`：所有检查无 `FAIL`；可能仍有 `WARN`（例如 tmpfs overlay、命令行挂载覆盖参数、`/etc/uci-defaults` 残留、未提交 delta），需要逐条按 3.2 节误报边界研判。
- `rc=1`：存在 `FAIL`——根挂载项读取失败、包清单内文件缺失数大于 0，或包清单含非绝对路径/`..` 越界条目。注意脚本对每条清单最多打印 10 条 `MANIFEST_MISSING` 明细，完整总数看 `FAIL MANIFEST_MISSING_SUM`。
- 非 root 权限或精简 Buildroot 固件：无 `.list` 文件时输出 `WARN MANIFEST_DB` 并以 `rc=0` 结束（只要无其他 `FAIL`），不能据此判定「包完好」；改用 SquashFS 原镜像离线比对（见下方命令卡链接）。
- 脚本自身语法错误：`sh -n` 在报错行号处返回非 0 并打印语法错误文本；此时不要执行脚本。

## 对应检测观测

代码卡对应的机制级检测观测已集中在 3.2 节表格：重点是把「现场挂载表/upper 层差异」与「启动期 kmsg/procd 日志」双源交叉——单看 `/` 显示 `overlay` 无法区分持久 `/overlay` 与 tmpfs `ramoverlay`；单看包清单存在性无法发现已同步篡改清单或同名替换的文件；单看 `/etc/config` 修改时间无法覆盖 `/tmp/.uci` 中未提交的 delta。防御侧若部署只读完整性监控，应把 `/overlay/upper` 下的非包管理器写入与 `/etc/config` 原子 `rename`（临时文件 `.<name>.uci-XXXXXX` → 目标名）作为重点事件（对应 inotify/fanotify 或 auditd 路径监控，具体规则语法写卡时核对；ATT&CK T1059.004 已在 3.1 与 3.2 标注，其余 ID 均要求写卡时核对）。

## 清理与回滚

本代码卡及 3.2 节列出的核对动作全部为只读操作（`awk`/`grep`/`tr`/`printf` 读取 `/proc` 和现有清单文件，不写临时文件、不改挂载、不重启服务），执行后无需清理文件或回滚配置；退出 shell 即结束。若审阅者基于核对结果决定进一步处置（如恢复出厂清除 overlay、手动删除 upper 中的可疑启动项、删除 `/tmp/.uci/*` 或 `/etc/uci-defaults/*`、重新刷写固件），那属于会改变设备状态的写操作，必须先导出 upper 差异与日志证据，在授权工单中按设备厂商恢复流程执行；清除 overlay 或恢复出厂会丢失全部运行配置，不应作为本代码卡的自动步骤。

## 来源与许可

- 自写补写部分：本文机制拆解注释、风险对照、核对清单与「只读挂载与包清单核对」Shell 脚本为本库原创补写，采用 **MIT** 许可；脚本未在实体路由器或 QEMU OpenWrt 镜像上运行，代码卡整体证据状态为 `文档核对`，机制源码摘录证据状态为 `静态摘录`（汇总取 `静态摘录`）。
- 取得时间：全部为 **2026-12-24**；归档完整性以 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 为准（相对 `上游原文/` 计算 SHA-256）。所有上游原件**独立归档，不并入自写 MIT 内容**。
- 适用条件：结论对应下表固定 commit/tag；`fstools`、`procd`、`uci` 三个组件取的是浅克隆时 `master` 固定 commit（非 OpenWrt 24.10.0 release 构建清单逐版本锁死的 feeds/packages 精确修订号），若需复现某台具体厂商固件，应以该固件构建用的 OpenWrt feed 锁定修订重核。Buildroot 与 OpenWrt 的预编译固件可能因厂商补丁修改默认 `/etc/fstab`、preinit 或包管理器（opkg/apk）配置。

| 项目 | 来源 URL | 固定版本与 commit | 许可与许可文件 | 适用说明 |
| --- | --- | --- | --- | --- |
| OpenWrt | <https://github.com/openwrt/openwrt> | tag `v24.10.0`，commit `1fad1b4965dc6f4e5f4ba7b9605987f443a4c276` | GPL-2.0-only，见归档 [COPYING](上游原文/OpenWrt/COPYING) 与 [LICENSES/GPL-2.0](上游原文/OpenWrt/LICENSES/GPL-2.0)；独立归档，不并入自写 MIT 内容 | preinit、挂载钩子、`functions.sh` 包后处理、`config_generate`、`50-root-passwd` |
| fstools | <https://github.com/openwrt/fstools> | `master` commit `b5f65a44b78bb0e7af8819d0f1ebacb2137fce3c` | 源文件头首段 LGPL-2.1（个别保修段写 GPL 字样），仓库根无独立 LICENSE；`LICENSE-LGPL-2.1` 来源说明见 [上游原文/README.md](上游原文/README.md)；独立归档，不并入自写 MIT 内容 | `mount_root.c`、`overlay.c`、`mount.c`；非 24.10 专属锁定修订 |
| procd | <https://github.com/openwrt/procd> | `master` commit `e9c33ebee813ec41021537ec912969db541d8665` | `COPYING`：主体 LGPL-2.1，`rcS.c` ISC，发行整体按 GPL-2.0-only 说明；独立归档，不并入自写 MIT 内容 | `procd.c`、`state.c`、`inittab.c`、`rcS.c` |
| uci | <https://github.com/openwrt/uci> | `master` commit `74f6277aabffc943d026f406df57c22595134c42` | 所存 4 个文件文件头声明 LGPL-2.1（仓库根无独立 LICENSE，LGPL 文本来源见归档 README）；独立归档，不并入自写 MIT 内容 | `libuci.c`、`delta.c`、`file.c`、`uci.h`；未归档 `cli.c`，故不引用 CLI 参数级分支 |
| Buildroot | <https://github.com/buildroot/buildroot> | tag `2025.02`，commit `aa2d7ca53f704af901f6c33c13e4bb1591886700` | `COPYING`：默认 GPL-2.0-or-later（各文件自有声明从其声明）；独立归档，不并入自写 MIT 内容 | SquashFS 构建参数、SysV `rcS`、骨架 `fstab` 与 `fakeroot` 装配 |

离线检索与复现命令示例（在仓库根目录执行）：校验归档哈希可用 PowerShell 读取 `上游原文/SHA256SUMS.txt` 后逐项 `Get-FileHash -Algorithm SHA256` 比对；提取 SquashFS 原层与解包固件文件系统请用 [文件系统解包](命令卡/固件命令卡/文件系统解包.md) 与 [binwalk提取](命令卡/固件命令卡/binwalk提取.md) 中的离线流程，不在生产设备上直接试验解包工具参数。
