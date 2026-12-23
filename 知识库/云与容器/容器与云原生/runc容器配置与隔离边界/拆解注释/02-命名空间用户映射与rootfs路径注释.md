# 拆解注释 02：命名空间、用户映射与 rootfs 路径安全

本篇围绕 runc 标签 `v1.6.1`（annotated tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交日期 2026-12-18）的命名空间模型、nsexec 三阶段、用户映射读取、capabilities 设置、rootfs 隔离与 pathrs 辅助，节选 26 处上游原文并逐段说明。全部路径相对归档目录 `上游原文/runc-v1.6.1/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行、无 CR。全部内容为静态阅读，未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs 或任何依赖，未运行任何容器、钩子、检查点恢复或测试；本专题结论未执行、未实测。

相关页面：[拆解注释索引](README.md)、[专题主文](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)。

## 一、命名空间模型

### 1. 命名空间常量与 `NsName` 到 proc 文件名的映射

原文件 `libcontainer/configs/namespaces_linux.go` L10-47：
```go
const (
	NEWNET    NamespaceType = "NEWNET"
	NEWPID    NamespaceType = "NEWPID"
	NEWNS     NamespaceType = "NEWNS"
	NEWUTS    NamespaceType = "NEWUTS"
	NEWIPC    NamespaceType = "NEWIPC"
	NEWUSER   NamespaceType = "NEWUSER"
	NEWCGROUP NamespaceType = "NEWCGROUP"
	NEWTIME   NamespaceType = "NEWTIME"
)

var (
	nsLock              sync.Mutex
	supportedNamespaces = make(map[NamespaceType]bool)
)

// NsName converts the namespace type to its filename
func NsName(ns NamespaceType) string {
	switch ns {
	case NEWNET:
		return "net"
	case NEWNS:
		return "mnt"
	case NEWPID:
		return "pid"
	case NEWIPC:
		return "ipc"
	case NEWUSER:
		return "user"
	case NEWUTS:
		return "uts"
	case NEWCGROUP:
		return "cgroup"
	case NEWTIME:
		return "time"
	}
	return ""
}
```

代码定义八种命名空间类型：`NEWNET`、`NEWPID`、`NEWNS`、`NEWUTS`、`NEWIPC`、`NEWUSER`、`NEWCGROUP`、`NEWTIME`。`NsName` 把内部类型转换为 `/proc/<pid>/ns/` 下的文件名，其中挂载命名空间由 `NEWNS` 映射为 `mnt`，其余与 OCI 名称一致。未知类型返回空字符串，调用方需依赖校验器提前拦截无效枚举。

### 2. 命名空间集合的顺序约定与增删查方法

原文件 `libcontainer/configs/namespaces_linux.go` L73-134：
```go
func NamespaceTypes() []NamespaceType {
	return []NamespaceType{
		NEWUSER, // Keep user NS always first, don't move it.
		NEWIPC,
		NEWUTS,
		NEWNET,
		NEWPID,
		NEWNS,
		NEWCGROUP,
		NEWTIME,
	}
}

// Namespace defines configuration for each namespace.  It specifies an
// alternate path that is able to be joined via setns.
type Namespace struct {
	Type NamespaceType `json:"type"`
	Path string        `json:"path,omitempty"`
}

func (n *Namespace) GetPath(pid int) string {
	return fmt.Sprintf("/proc/%d/ns/%s", pid, NsName(n.Type))
}

func (n *Namespaces) Remove(t NamespaceType) bool {
	i := n.index(t)
	if i == -1 {
		return false
	}
	*n = slices.Delete((*n), i, i+1)
	return true
}

func (n *Namespaces) Add(t NamespaceType, path string) {
	i := n.index(t)
	if i == -1 {
		*n = append(*n, Namespace{Type: t, Path: path})
		return
	}
	(*n)[i].Path = path
}

func (n *Namespaces) index(t NamespaceType) int {
	for i, ns := range *n {
		if ns.Type == t {
			return i
		}
	}
	return -1
}

func (n *Namespaces) Contains(t NamespaceType) bool {
	return n.index(t) != -1
}

func (n *Namespaces) PathOf(t NamespaceType) string {
	i := n.index(t)
	if i == -1 {
		return ""
	}
	return (*n)[i].Path
}
```

`NamespaceTypes()` 返回固定顺序并把 `NEWUSER` 放在首位，注释特别提醒不要移动，因为后续创建与映射逻辑依赖这一顺序。`Namespace` 只含类型与可选路径；`GetPath` 拼接 `/proc/<pid>/ns/<name>`，`Add`/`Remove`/`Contains`/`PathOf` 对切片按类型查找与更新，同类型重复添加会覆盖路径而非追加。

### 3. nsexec 同步枚举与三个执行阶段

原文件 `libcontainer/nsenter/nsexec.c` L35-53：
```c
enum sync_t {
	SYNC_USERMAP_PLS = 0x40,	/* Request parent to map our users. */
	SYNC_USERMAP_ACK = 0x41,	/* Mapping finished by the parent. */
	SYNC_RECVPID_PLS = 0x42,	/* Tell parent we're sending the PID. */
	SYNC_RECVPID_ACK = 0x43,	/* PID was correctly received by parent. */
	SYNC_GRANDCHILD = 0x44,	/* The grandchild is ready to run. */
	SYNC_CHILD_FINISH = 0x45,	/* The child or grandchild has finished. */
	SYNC_TIMEOFFSETS_PLS = 0x46,	/* Request parent to write timens offsets. */
	SYNC_TIMEOFFSETS_ACK = 0x47,	/* Timens offsets were written. */
};

#define STAGE_SETUP  -1
/* longjmp() arguments. */
#define STAGE_PARENT  0
#define STAGE_CHILD   1
#define STAGE_INIT    2

/* Stores the current stage of nsexec. */
int current_stage = STAGE_SETUP;
```

同步枚举定义父进程与子进程之间的消息类型：请求/确认用户映射、转发 PID、就绪孙进程、子进程完成、请求/确认时间命名空间偏移。阶段常量 `STAGE_SETUP`、`STAGE_PARENT`、`STAGE_CHILD`、`STAGE_INIT` 与 `clone_t` 中保存的 `jmp_buf` 配合，让同一个 C 函数以类似协程的方式在父子进程间跳转。

### 4. nsexec 入口：读取 init 管道、解析 netlink 与设置 non-dumpable

原文件 `libcontainer/nsenter/nsexec.c` L729-800：
```c
void nsexec(void)
{
	int pipenum;
	jmp_buf env;
	int sync_child_pipe[2], sync_grandchild_pipe[2];
	struct nlconfig_t config = { 0 };

	/*
	 * Setup a pipe to send logs to the parent. This should happen
	 * first, because bail will use that pipe.
	 */
	setup_logpipe();

	/*
	 * Get the init pipe fd from the environment. The init pipe is used to
	 * read the bootstrap data and tell the parent what the new pids are
	 * after the setup is done.
	 */
	pipenum = getenv_int("_LIBCONTAINER_INITPIPE");
	if (pipenum < 0) {
		/* We are not a runc init. Just return to go runtime. */
		return;
	}

	write_log(DEBUG, "=> nsexec container setup");

	/* Log initial CPU affinity, this is solely for the tests in
	 * ../../tests/integration/cpu_affinity.bats.
	 *
	 * Logging this from Go code might be too late as some kernels
	 * change the process' CPU affinity to that of container's cpuset
	 * as soon as the process is moved into container's cgroup.
	 */
	log_cpu_affinity();

	/* Parse all of the netlink configuration. */
	nl_parse(pipenum, &config);

	/* Set oom_score_adj. This has to be done before !dumpable because
	 * /proc/self/oom_score_adj is not writeable unless you're an privileged
	 * user (if !dumpable is set). All children inherit their parent's
	 * oom_score_adj value on fork(2) so this will always be propagated
	 * properly.
	 */
	update_oom_score_adj(config.oom_score_adj, config.oom_score_adj_len);

	/*
	 * Make the process non-dumpable, to avoid various race conditions that
	 * could cause processes in namespaces we're joining to access host
	 * resources (or potentially execute code).
	 *
	 * However, if the number of namespaces we are joining is 0, we are not
	 * going to be switching to a different security context. Thus setting
	 * ourselves to be non-dumpable only breaks things (like rootless
	 * containers), which is the recommendation from the kernel folks.
	 */
	if (config.namespaces) {
		write_log(DEBUG, "set process as non-dumpable");
		if (prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) < 0)
			bail("failed to set process as non-dumpable");
	}

	/* Pipe so we can tell the child when we've finished setting up. */
	if (socketpair(AF_LOCAL, SOCK_STREAM, 0, sync_child_pipe) < 0)
		bail("failed to setup sync pipe between parent and child");

	/*
	 * We need a new socketpair to sync with grandchild so we don't have
	 * race condition with child.
	 */
	if (socketpair(AF_LOCAL, SOCK_STREAM, 0, sync_grandchild_pipe) < 0)
		bail("failed to setup sync pipe between parent and grandchild");
```

`nsexec` 在 Go 运行时启动前由 cgo 构造函数调用。它先建立日志管道并从 `_LIBCONTAINER_INITPIPE` 取出描述符；没有该变量说明不是 runc init，直接返回。随后解析父进程经 netlink 发来的 bootstrap 配置，在变为 non-dumpable 前写 `oom_score_adj`；若需要加入命名空间，则设置 `PR_SET_DUMPABLE=0` 以防 `/proc` 竞态，并建立父子与孙进程两条同步 socketpair。

### 5. stage-0 同步循环：代写映射、转发 PID 与 JSON 回传

原文件 `libcontainer/nsenter/nsexec.c` L859-947：
```c
	case STAGE_PARENT:{
			int len;
			pid_t stage1_pid = -1, stage2_pid = -1;
			bool stage1_complete, stage2_complete;

			/* For debugging. */
			current_stage = STAGE_PARENT;
			prctl(PR_SET_NAME, (unsigned long)"runc:[0:PARENT]", 0, 0, 0);
			write_log(DEBUG, "~> nsexec stage-0");

			/* Start the process of getting a container. */
			write_log(DEBUG, "spawn stage-1");
			stage1_pid = clone_parent(&env, STAGE_CHILD);
			if (stage1_pid < 0)
				bail("unable to spawn stage-1");

			syncfd = sync_child_pipe[1];
			if (close(sync_child_pipe[0]) < 0) {
				sane_kill(stage1_pid, SIGKILL);
				bail("failed to close sync_child_pipe[0] fd");
			}

			/*
			 * State machine for synchronisation with the children. We only
			 * return once both the child and grandchild are ready.
			 */
			write_log(DEBUG, "-> stage-1 synchronisation loop");
			stage1_complete = false;
			while (!stage1_complete) {
				enum sync_t s;

				xread(syncfd, &s, sizeof(s),
				      "failed to sync with stage-1: next state", stage1_pid, stage2_pid);

				switch (s) {
				case SYNC_USERMAP_PLS:
					write_log(DEBUG, "stage-1 requested userns mappings");

					/*
					 * Enable setgroups(2) if we've been asked to. But we also
					 * have to explicitly disable setgroups(2) if we're
					 * creating a rootless container for single-entry mapping.
					 * i.e. config.is_setgroup == false.
					 * (this is required since Linux 3.19).
					 *
					 * For rootless multi-entry mapping, config.is_setgroup shall be true and
					 * newuidmap/newgidmap shall be used.
					 */
					if (config.is_rootless_euid && !config.is_setgroup)
						update_setgroups(stage1_pid, SETGROUPS_DENY);

					/* Set up mappings. */
					update_uidmap(config.uidmappath, stage1_pid, config.uidmap, config.uidmap_len);
					update_gidmap(config.gidmappath, stage1_pid, config.gidmap, config.gidmap_len);

					s = SYNC_USERMAP_ACK;
					xwrite(syncfd, &s, sizeof(s),
					       "failed to sync with stage-1: write(SYNC_USERMAP_ACK)", stage1_pid, -1);
					break;
				case SYNC_RECVPID_PLS:
					write_log(DEBUG, "stage-1 requested pid to be forwarded");

					/* Get the stage-2 pid. */
					xread(syncfd, &stage2_pid, sizeof(stage2_pid),
					      "failed to sync with stage-1: read(stage2_pid)", stage1_pid, -1);

					/* Send ACK. */
					s = SYNC_RECVPID_ACK;
					xwrite(syncfd, &s, sizeof(s),
					       "failed to sync with stage-1: write(SYNC_RECVPID_ACK)",
					       stage1_pid, stage2_pid);

					/*
					 * Send both the stage-1 and stage-2 pids back to runc.
					 * runc needs the stage-2 to continue process management,
					 * but because stage-1 was spawned with CLONE_PARENT we
					 * cannot reap it within stage-0 and thus we need to ask
					 * runc to reap the zombie for us.
					 */
					write_log(DEBUG, "forward stage-1 (%d) and stage-2 (%d) pids to runc",
						  stage1_pid, stage2_pid);
					len =
					    dprintf(pipenum, "{\"stage1_pid\":%d,\"stage2_pid\":%d}\n", stage1_pid,
						    stage2_pid);
					if (len < 0)
						iobail(len, len,
						       "failed to sync with runc: write(pid-JSON)",
						       stage1_pid, stage2_pid);
					break;
```

父进程阶段先克隆 stage-1。收到 `SYNC_USERMAP_PLS` 时，对 rootless 单条映射场景先写 `deny` 到 setgroups，再写 uid_map 与 gid_map；收到 `SYNC_RECVPID_PLS` 时读取 stage-2 PID，回 ACK，并把 `{"stage1_pid":...,"stage2_pid":...}` 通过 init 管道以 JSON 行发给 Go 侧。注释说明 stage-1 以 `CLONE_PARENT` 创建，因此其僵尸仍由 runc 负责回收。

### 6. stage-1：先 join 命名空间，单独 unshare 用户命名空间

原文件 `libcontainer/nsenter/nsexec.c` L1014-1088：
```c
	case STAGE_CHILD:{
			pid_t stage2_pid = -1;
			enum sync_t s;

			/* For debugging. */
			current_stage = STAGE_CHILD;

			/* We're in a child and thus need to tell the parent if we die. */
			syncfd = sync_child_pipe[0];
			if (close(sync_child_pipe[1]) < 0)
				bail("failed to close sync_child_pipe[1] fd");

			/* For debugging. */
			prctl(PR_SET_NAME, (unsigned long)"runc:[1:CHILD]", 0, 0, 0);
			write_log(DEBUG, "~> nsexec stage-1");

			/*
			 * We need to setns first. We cannot do this earlier (in stage 0)
			 * because of the fact that we forked to get here (the PID of
			 * [stage 2: STAGE_INIT]) would be meaningless). We could send it
			 * using cmsg(3) but that's just annoying.
			 */
			if (config.namespaces)
				join_namespaces(config.namespaces);

			/*
			 * Deal with user namespaces first. They are quite special, as they
			 * affect our ability to unshare other namespaces and are used as
			 * context for privilege checks.
			 *
			 * We don't unshare all namespaces in one go. The reason for this
			 * is that, while the kernel documentation may claim otherwise,
			 * there are certain cases where unsharing all namespaces at once
			 * will result in namespace objects being owned incorrectly.
			 * Ideally we should just fix these kernel bugs, but it's better to
			 * be safe than sorry, and fix them separately.
			 *
			 * A specific case of this is that the SELinux label of the
			 * internal kern-mount that mqueue uses will be incorrect if the
			 * UTS namespace is cloned before the USER namespace is mapped.
			 * I've also heard of similar problems with the network namespace
			 * in some scenarios. This also mirrors how LXC deals with this
			 * problem.
			 */
			if (config.cloneflags & CLONE_NEWUSER) {
				try_unshare(CLONE_NEWUSER, "user namespace");
				config.cloneflags &= ~CLONE_NEWUSER;

				/*
				 * We need to set ourselves as dumpable temporarily so that the
				 * parent process can write to our procfs files.
				 */
				if (config.namespaces) {
					write_log(DEBUG, "temporarily set process as dumpable");
					if (prctl(PR_SET_DUMPABLE, 1, 0, 0, 0) < 0)
						bail("failed to temporarily set process as dumpable");
				}

				/*
				 * We don't have the privileges to do any mapping here (see the
				 * clone_parent rant). So signal stage-0 to do the mapping for
				 * us.
				 */
				write_log(DEBUG, "request stage-0 to map user namespace");
				s = SYNC_USERMAP_PLS;
				xwrite(syncfd, &s, sizeof(s),
				       "failed to sync with parent: write(SYNC_USERMAP_PLS)", -1, -1);

				/* ... wait for mapping ... */
				write_log(DEBUG, "waiting stage-0 to complete the mapping of user namespace");
				xread(syncfd, &s, sizeof(s),
				      "failed to sync with parent: read(SYNC_USERMAP_ACK)", -1, -1);
				if (s != SYNC_USERMAP_ACK)
					bailx("failed to sync with parent: SYNC_USERMAP_ACK: got %u", s);

```

子进程阶段先 `join_namespaces` 加入配置路径指定的已有命名空间；若需新建用户命名空间，则先单独 `unshare(CLONE_NEWUSER)` 并清除该标志，再临时设为 dumpable 让父进程能写 `/proc/<pid>/uid_map` 与 `gid_map`，发送请求并等待确认。注释解释不一次性 unshare 全部命名空间是规避旧内核上命名空间归属和 SELinux 标签错误。

### 7. stage-1：恢复 non-dumpable、切为命名空间 root 并 unshare 其余命名空间

原文件 `libcontainer/nsenter/nsexec.c` L1089-1124：
```c
				/* Revert temporary re-dumpable setting. */
				if (config.namespaces) {
					write_log(DEBUG, "re-set process as non-dumpable");
					if (prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) < 0)
						bail("failed to re-set process as non-dumpable");
				}

				/* Become root in the namespace proper. */
				if (setresuid(0, 0, 0) < 0)
					bail("failed to become root in user namespace");
			}

			/*
			 * Unshare all of the namespaces. Now, it should be noted that this
			 * ordering might break in the future (especially with rootless
			 * containers). But for now, it's not possible to split this into
			 * CLONE_NEWUSER + [the rest] because of some RHEL SELinux issues.
			 *
			 * Note that we don't merge this with clone() because there were
			 * some old kernel versions where clone(CLONE_PARENT | CLONE_NEWPID)
			 * was broken, so we'll just do it the long way anyway.
			 */
			try_unshare(config.cloneflags, "remaining namespaces");

			if (config.timensoffset) {
				write_log(DEBUG, "request stage-0 to write timens offsets");

				s = SYNC_TIMEOFFSETS_PLS;
				xwrite(syncfd, &s, sizeof(s),
				       "failed to sync with parent: write(SYNC_TIMEOFFSETS_PLS)", -1, -1);

				xread(syncfd, &s, sizeof(s),
				      "failed to sync with parent: read(SYNC_TIMEOFFSETS_ACK)", -1, -1);
				if (s != SYNC_TIMEOFFSETS_ACK)
					bailx("failed to sync with parent: SYNC_TIMEOFFSETS_ACK: got %u", s);
			}
```

映射完成后恢复 `PR_SET_DUMPABLE=0`，并执行 `setresuid(0,0,0)` 成为新用户命名空间内的 root。随后一次性 `try_unshare` 其余克隆标志；若配置了时间命名空间偏移，则通过同步协议请求 stage-0 写入 `timens_offsets` 并等待确认。这些步骤决定后续挂载与进程身份检查在哪个命名空间视图下执行。

### 8. stage-1：克隆 stage-2 并回传 PID

原文件 `libcontainer/nsenter/nsexec.c` L1130-1164：
```c
			 * change the PID namespace of the calling process, because doing so
			 * would change the caller's idea of its own PID (as reported by getpid()),
			 * which would break many applications and libraries, so we must fork
			 * to actually enter the new PID namespace.
			 */
			write_log(DEBUG, "spawn stage-2");
			stage2_pid = clone_parent(&env, STAGE_INIT);
			if (stage2_pid < 0)
				bail("unable to spawn stage-2");

			/* Send the child to our parent, which knows what it's doing. */
			write_log(DEBUG, "request stage-0 to forward stage-2 pid (%d)", stage2_pid);
			s = SYNC_RECVPID_PLS;
			xwrite(syncfd, &s, sizeof(s),
			       "failed to sync with parent: write(SYNC_RECVPID_PLS)", -1, stage2_pid);
			xwrite(syncfd, &stage2_pid, sizeof(stage2_pid),
			       "failed to sync with parent: write(stage2_pid)", -1, stage2_pid);

			/* ... wait for parent to get the pid ... */
			xread(syncfd, &s, sizeof(s),
			      "failed to sync with parent: read(SYNC_RECVPID_ACK)", -1, stage2_pid);
			if (s != SYNC_RECVPID_ACK) {
				sane_kill(stage2_pid, SIGKILL);
				bailx("failed to sync with parent: SYNC_RECVPID_ACK: got %u", s);
			}

			write_log(DEBUG, "signal completion to stage-0");
			s = SYNC_CHILD_FINISH;
			xwrite(syncfd, &s, sizeof(s),
			       "failed to sync with parent: write(SYNC_CHILD_FINISH)", -1, stage2_pid);

			/* Our work is done. [Stage 2: STAGE_INIT] is doing the rest of the work. */
			write_log(DEBUG, "<~ nsexec stage-1");
			exit(0);
		}
```

由于 `unshare(CLONE_NEWPID)` 只影响之后创建的子进程，代码再次 fork 出 stage-2 才能让最终进程真正进入新的 PID 命名空间。stage-1 把 stage-2 的 PID 发给 stage-0 并等待确认，再发送 `SYNC_CHILD_FINISH`，随后自己退出；这样 Go 侧拿到的是最终会成为容器 init 的 stage-2 PID。

### 9. stage-2：等待孙进程同步、建立会话并返回 Go 运行时

原文件 `libcontainer/nsenter/nsexec.c` L1173-1229：
```c
	case STAGE_INIT:{
			/*
			 * We're inside the child now, having jumped from the
			 * start_child() code after forking in the parent.
			 */
			enum sync_t s;

			/* For debugging. */
			current_stage = STAGE_INIT;

			/* We're in a child and thus need to tell the parent if we die. */
			syncfd = sync_grandchild_pipe[0];
			if (close(sync_grandchild_pipe[1]) < 0)
				bail("failed to close sync_grandchild_pipe[1] fd");

			if (close(sync_child_pipe[0]) < 0)
				bail("failed to close sync_child_pipe[0] fd");

			/* For debugging. */
			prctl(PR_SET_NAME, (unsigned long)"runc:[2:INIT]", 0, 0, 0);
			write_log(DEBUG, "~> nsexec stage-2");

			xread(syncfd, &s, sizeof(s), "failed to sync with parent: read(SYNC_GRANDCHILD)", -1, -1);
			if (s != SYNC_GRANDCHILD)
				bailx("failed to sync with parent: SYNC_GRANDCHILD: got %u", s);

			if (setsid() < 0)
				bail("setsid failed");

			if (setuid(0) < 0)
				bail("setuid failed");

			if (setgid(0) < 0)
				bail("setgid failed");

			if (!config.is_rootless_euid && config.is_setgroup) {
				if (setgroups(0, NULL) < 0)
					bail("setgroups failed");
			}

			write_log(DEBUG, "signal completion to stage-0");
			s = SYNC_CHILD_FINISH;
			xwrite(syncfd, &s, sizeof(s), "failed to sync with parent: write(SYNC_CHILD_FINISH)", -1, -1);

			/* Close sync pipes. */
			if (close(sync_grandchild_pipe[0]) < 0)
				bail("failed to close sync_grandchild_pipe[0] fd");

			/* Free netlink data. */
			nl_free(&config);

			/* Finish executing, let the Go runtime take over. */
			write_log(DEBUG, "<= nsexec container setup");
			write_log(DEBUG, "booting up go runtime ...");
			return;
		}
		break;
```

最终子进程等待父阶段发出 `SYNC_GRANDCHILD`，随后 `setsid` 建立新会话，执行 `setuid(0)` 与 `setgid(0)`；在非 rootless 且允许 setgroups 的场景下清空附加组，回复 `SYNC_CHILD_FINISH`，关闭同步 socket、释放 netlink 数据后从 `nsexec` 返回，由 Go 运行时继续执行 `init`。任何一步失败都会在返回前中止。

## 二、用户命名空间映射读取

### 10. 解析 id_map 文本

原文件 `libcontainer/internal/userns/userns_maps_linux.go` L23-37：
```go
func parseIdmapData(data []byte) (ms []configs.IDMap, err error) {
	scanner := bufio.NewScanner(bytes.NewReader(data))
	for scanner.Scan() {
		var m configs.IDMap
		line := scanner.Text()
		if _, err := fmt.Sscanf(line, "%d %d %d", &m.ContainerID, &m.HostID, &m.Size); err != nil {
			return nil, fmt.Errorf("parsing id map failed: invalid format in line %q: %w", line, err)
		}
		ms = append(ms, m)
	}
	if err := scanner.Err(); err != nil {
		return nil, fmt.Errorf("parsing id map failed: %w", err)
	}
	return ms, nil
}
```

`parseIdmapData` 逐行扫描 `/proc/<pid>/{uid,gid}_map` 输出，用 `%d %d %d` 解析出容器 ID、宿主 ID 与长度三个字段并追加到结果。任一行格式不符即返回错误；扫描器自身错误也被包装上抛。这里没有对重叠或越界做额外校验，完全信任内核导出的映射格式。

### 11. 读取 userns 映射：`/proc/<pid>` 快速路径与加入命名空间慢速路径

原文件 `libcontainer/internal/userns/userns_maps_linux.go` L112-171：
```go
func GetUserNamespaceMappings(nsPath string) (uidMap, gidMap []configs.IDMap, err error) {
	var (
		pid         int
		extra       rune
		tryFastPath bool
	)

	// nsPath is usually of the form /proc/<pid>/ns/user, which means that we
	// already have a pid that is part of the user namespace and thus we can
	// just use the pid to read from /proc/<pid>/*id_map.
	//
	// Note that Sscanf doesn't consume the whole input, so we check for any
	// trailing data with %c. That way, we can be sure the pattern matched
	// /proc/$pid/ns/user _exactly_ iff n === 1.
	if n, _ := fmt.Sscanf(nsPath, "/proc/%d/ns/user%c", &pid, &extra); n == 1 {
		tryFastPath = pid > 0
	}

	for _, mapType := range []struct {
		name  string
		idMap *[]configs.IDMap
	}{
		{"uid_map", &uidMap},
		{"gid_map", &gidMap},
	} {
		var mapData []byte

		if tryFastPath {
			path := fmt.Sprintf("/proc/%d/%s", pid, mapType.name)
			data, err := os.ReadFile(path)
			if err != nil {
				// Do not error out here -- we need to try the slow path if the
				// fast path failed.
				logrus.Debugf("failed to use fast path to read %s from userns %s (error: %s), falling back to slow userns-join path", mapType.name, nsPath, err)
			} else {
				mapData = data
			}
		} else {
			logrus.Debugf("cannot use fast path to read %s from userns %s, falling back to slow userns-join path", mapType.name, nsPath)
		}

		if mapData == nil {
			// We have to actually join the namespace if we cannot take the
			// fast path. The path is resolved with respect to the child
			// process, so just use /proc/self.
			data, err := spawnUserNamespaceCat(nsPath, "/proc/self/"+mapType.name)
			if err != nil {
				return nil, nil, err
			}
			mapData = data
		}
		idMap, err := parseIdmapData(mapData)
		if err != nil {
			return nil, nil, fmt.Errorf("failed to parse %s of userns %s: %w", mapType.name, nsPath, err)
		}
		*mapType.idMap = idMap
	}

	return uidMap, gidMap, nil
}
```

当传入路径严格匹配 `/proc/<pid>/ns/user` 且 PID 为正数时，代码直接读取 `/proc/<pid>/uid_map` 与 `/proc/<pid>/gid_map`；格式解析用 `%c` 检查尾随字符，确保输入模式完全匹配。快速路径失败或路径不是该形式时，退回到 `spawnUserNamespaceCat`，在子进程中 setns 进入目标用户命名空间后读取 `/proc/self` 下对应映射文件。

### 12. 慢速路径的 C 辅助：fork、setns 并管道回传

原文件 `libcontainer/internal/userns/userns_maps_linux.c` L32-81：
```c
int spawn_userns_cat(char *userns_path, char *path, int outfd, int errfd)
{
	char buffer[4096] = { 0 };

	pid_t child = fork();
	if (child != 0)
		return child;
	/* in child */

	/* Join the target userns. */
	int nsfd = open(userns_path, O_RDONLY);
	if (nsfd < 0)
		bail(errfd, "open userns path %s failed: %m", userns_path);

	int err = setns(nsfd, CLONE_NEWUSER);
	if (err < 0)
		bail(errfd, "setns %s failed: %m", userns_path);

	close(nsfd);

	/* Pipe the requested file contents. */
	int fd = open(path, O_RDONLY);
	if (fd < 0)
		bail(errfd, "open %s in userns %s failed: %m", path, userns_path);

	int nread, ntotal = 0;
	while ((nread = read(fd, buffer, sizeof(buffer))) != 0) {
		if (nread < 0)
			bail(errfd, "read bytes from %s failed (after %d total bytes read): %m", path, ntotal);
		ntotal += nread;

		int nwritten = 0;
		while (nwritten < nread) {
			int n = write(outfd, buffer, nread - nwritten);
			if (n < 0)
				bail(errfd, "write %d bytes from %s failed (after %d bytes written): %m",
				     nread - nwritten, path, nwritten);
			nwritten += n;
		}
		if (nread != nwritten)
			bail(errfd, "mismatch for bytes read and written: %d read != %d written", nread, nwritten);
	}

	close(fd);
	close(outfd);
	close(errfd);

	/* We must exit here, otherwise we would return into a forked runc. */
	exit(0);
}
```

`spawn_userns_cat` 在 fork 出的子进程中打开目标用户命名空间描述符，执行 `setns(nsfd, CLONE_NEWUSER)`，再打开目标映射文件，循环读取并写入父进程给出的输出描述符；出错时通过错误 fd 报告。完成后关闭三个描述符并调用 `exit(0)`，避免返回 Go 运行时线程栈。父进程侧只读取管道，不进入目标命名空间。

### 13. 为 idmapped 挂载派生临时用户命名空间进程

原文件 `libcontainer/internal/userns/usernsfd_linux.go` L77-108：
```go
func spawnProc(req Mapping) (*os.Process, error) {
	// We need to spawn a subprocess with the requested mappings, which is
	// unfortunately quite expensive. The "safe" way of doing this is natively
	// with Go (and then spawning something like "sleep infinity"), but
	// execve() is a waste of cycles because we just need some process to have
	// the right mapping, we don't care what it's executing. The "unsafe"
	// option of doing a clone() behind the back of Go is probably okay in
	// theory as long as we just do kill(getpid(), SIGSTOP). However, if we
	// tell Go to put the new process into PTRACE_TRACEME mode, we can avoid
	// the exec and not have to faff around with the mappings.
	//
	// Note that Go's stdlib does not support newuidmap, but in the case of
	// id-mapped mounts, it seems incredibly unlikely that the user will be
	// requesting us to do a remapping as an unprivileged user with mappings
	// they have privileges over.
	logrus.Debugf("spawning dummy process for id-mapping %s", req.id())
	uidMappings, gidMappings := req.toSys()
	// We don't need to use /proc/thread-self here because the exe mm of a
	// thread-group is guaranteed to be the same for all threads by definition.
	// This lets us avoid having to do runtime.LockOSThread.
	return os.StartProcess("/proc/self/exe", []string{"runc", "--help"}, &os.ProcAttr{
		Sys: &syscall.SysProcAttr{
			Cloneflags:                 unix.CLONE_NEWUSER,
			UidMappings:                uidMappings,
			GidMappings:                gidMappings,
			GidMappingsEnableSetgroups: false,
			// Put the process into PTRACE_TRACEME mode to allow us to get the
			// userns without having a proper execve() target.
			Ptrace: true,
		},
	})
}
```

`spawnProc` 用 `/proc/self/exe --help` 启动一个不实际执行的进程，以 `CLONE_NEWUSER` 携带期望的 uid/gid 映射，并设置 `GidMappingsEnableSetgroups=false` 与 `Ptrace=true`。利用 PTRACE_TRACEME 模式无需真正 execve 就能让内核创建带指定映射的用户命名空间；随后 `Handles.Get` 可经该进程 `/proc/<pid>/ns/user` 获取描述符并复制缓存。

## 三、capabilities 应用

### 14. 先降 bounding 与全部能力，再按组设置并逐项恢复 ambient

原文件 `libcontainer/capabilities/capabilities.go` L100-150：
```go
func (c *Caps) ApplyBoundingSet() error {
	if c.pid == nil {
		return nil
	}
	c.pid.Clear(capability.BOUNDING)
	c.pid.Set(capability.BOUNDING, c.caps[capability.BOUNDING]...)
	return c.pid.Apply(capability.BOUNDING)
}

// ApplyCaps sets all the capabilities for the current process in the config.
func (c *Caps) ApplyCaps() error {
	if c.pid == nil {
		return nil
	}
	c.pid.Clear(capability.CAPS | capability.BOUNDS)
	for _, g := range []capability.CapType{
		capability.EFFECTIVE,
		capability.PERMITTED,
		capability.INHERITABLE,
		capability.BOUNDING,
	} {
		c.pid.Set(g, c.caps[g]...)
	}
	if err := c.pid.Apply(capability.CAPS | capability.BOUNDS); err != nil {
		return fmt.Errorf("can't apply capabilities: %w", err)
	}

	// Old version of capability package used to ignore errors from setting
	// ambient capabilities, which is now fixed (see
	// https://github.com/kolyshkin/capability/pull/3).
	//
	// To maintain backward compatibility, set ambient caps one by one and
	// don't return any errors, only warn.
	ambs := c.caps[capability.AMBIENT]
	err := capability.ResetAmbient()

	// EINVAL is returned when the kernel doesn't support ambient capabilities.
	// We ignore this because runc supports running on older kernels.
	if err != nil && !errors.Is(err, syscall.EINVAL) {
		return err
	}

	for _, a := range ambs {
		err := capability.SetAmbient(true, a)
		if err != nil {
			logrus.Warnf("can't raise ambient capability %s: %v", capToStr(a), err)
		}
	}

	return nil
}
```

`ApplyBoundingSet` 清空并重设 bounding 集后应用，用于在切换用户前收窄可继承特权。`ApplyCaps` 先清空 `CAPS|BOUNDS`，再设置 effective、permitted、inheritable 与 bounding 四组并一次性应用；随后重置 ambient 集合并逐个提升配置中的 ambient 能力。为兼容旧内核与旧库，ambient 不支持时的 `EINVAL` 与逐项设置失败只告警，不阻断启动。

## 四、rootfs、挂载与路径安全

### 15. rootfs 准备：预打开根句柄、逐挂载处理与钩子时机

原文件 `libcontainer/rootfs_linux.go` L178-244：
```go
func prepareRootfs(pipe *syncSocket, iConfig *initConfig) (_ []roMount, err error) {
	config := iConfig.Config
	prepare := prepareRoot
	if !config.Namespaces.Contains(configs.NEWNS) {
		prepare = prepareRootInHostMountNS
	}
	if err := prepare(config); err != nil {
		return nil, fmt.Errorf("error preparing rootfs: %w", err)
	}

	// Pre-open rootfs. NOTE that if we need to re-enable support for mounting
	// on top of container root (see issue 5070), we will need to reopen rootFd
	// after such mounts.
	rootFd, err := os.OpenFile(config.Rootfs, unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_PATH, 0)
	if err != nil {
		return nil, fmt.Errorf("open rootfs handle: %w", err)
	}
	defer rootFd.Close()

	mountConfig := &mountConfig{
		root:            rootFd,
		label:           config.MountLabel,
		cgroup2Path:     iConfig.Cgroup2Path,
		rootlessCgroups: config.RootlessCgroups,
		cgroupns:        config.Namespaces.Contains(configs.NEWCGROUP),
	}
	for _, m := range config.Mounts {
		if err := setupAndMountToRootfs(pipe, config, mountConfig, m); err != nil {
			return nil, err
		}
	}

	setupDev := needsSetupDev(config)
	if setupDev {
		if err := doSetupDev(rootFd, config); err != nil {
			return nil, fmt.Errorf("configuring container /dev: %w", err)
		}
	}

	// Signal the parent to run the pre-start hooks.
	// The hooks are run after the mounts are setup, but before we switch to the new
	// root, so that the old root is still available in the hooks for any mount
	// manipulations.
	// Note that iConfig.Cwd is not guaranteed to exist here.
	if err := syncParentHooks(pipe); err != nil {
		return nil, err
	}

	// The reason these operations are done here rather than in finalizeRootfs
	// is because the console-handling code gets quite sticky if we have to set
	// up the console before doing the pivot_root(2). This is because the
	// Console API has to also work with the ExecIn case, which means that the
	// API must be able to deal with being inside as well as outside the
	// container. It's just cleaner to do this here (at the expense of the
	// operation not being perfectly split).

	if err := unix.Fchdir(int(rootFd.Fd())); err != nil {
		return nil, &os.PathError{Op: "chdir", Path: config.Rootfs, Err: err}
	}

	if s := iConfig.SpecState; s != nil {
		s.Pid = unix.Getpid()
		s.Status = specs.StateCreating
		if err := iConfig.Config.Hooks.Run(configs.CreateContainer, s); err != nil {
			return nil, err
		}
	}
```

`prepareRootfs` 先根据是否有私有挂载命名空间选择 root 准备方式，然后用 `O_DIRECTORY|O_PATH` 预打开 rootfs 目录句柄并让所有后续挂载基于该句柄操作。它遍历配置挂载，按需建立 `/dev`，在切换根之前同步父进程执行 prestart 类钩子；随后 `fchdir` 到根句柄，在设置 `StateCreating` 后运行 `createContainer` 钩子。此时旧根仍可见，方便钩子做挂载操作。

### 16. `tmpcopyup`：先在宿主临时目录建 tmpfs，关闭路径后复制再整体移动

原文件 `libcontainer/rootfs_linux.go` L449-523：
```go
func doTmpfsCopyUp(m *mountEntry, mountLabel string) (Err error) {
	// Set up a scratch dir for the tmpfs on the host.
	tmpdir, err := prepareTmp("/tmp")
	if err != nil {
		return fmt.Errorf("tmpcopyup: failed to setup tmpdir: %w", err)
	}
	defer cleanupTmp(tmpdir)
	tmpDir, err := os.MkdirTemp(tmpdir, "runctmpdir")
	if err != nil {
		return fmt.Errorf("tmpcopyup: failed to create tmpdir: %w", err)
	}
	defer os.RemoveAll(tmpDir)

	tmpDirFile, err := os.OpenFile(tmpDir, unix.O_DIRECTORY|unix.O_CLOEXEC, 0)
	if err != nil {
		return fmt.Errorf("tmpcopyup: %w", err)
	}
	defer tmpDirFile.Close()

	hostRootFd, err := os.OpenFile("/", unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_PATH, 0)
	if err != nil {
		return fmt.Errorf("tmpcopyup: open host root: %w", err)
	}
	defer hostRootFd.Close()

	// Configure the *host* tmpdir as if it's the container mount. We change
	// m.dstFile since we are going to mount *on the host*.
	hostMount := mountEntry{
		Mount:   m.Mount,
		dstFile: tmpDirFile,
	}
	if err := hostMount.mountPropagate(hostRootFd, mountLabel); err != nil {
		return err
	}
	hostRootFd.Close()

	// mountPropagate has replaced hostMount.dstFile with a handle to the root
	// of the new tmpfs. Do not look up tmpDir by its path from now on: it is
	// in the host's /tmp, which other containers may be able to write to.
	tmpfs := hostMount.dstFile
	defer func() {
		if Err != nil {
			defer tmpfs.Close()
			if err := utils.WithProcfdFile(tmpfs, func(fd string) error {
				return unmount(fd, unix.MNT_DETACH)
			}); err != nil {
				logrus.Warnf("tmpcopyup: %v", err)
			}
		}
	}()

	// Copy the container data to the host tmpdir.
	srcDir, err := pathrs.Reopen(m.dstFile, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC)
	if err != nil {
		return fmt.Errorf("tmpcopyup: failed to open %s: %w", m.Destination, err)
	}
	defer srcDir.Close()
	if err := copyDir(srcDir, tmpfs); err != nil {
		return fmt.Errorf("tmpcopyup: failed to copy %s to %s: %w", m.Destination, tmpDir, err)
	}

	if err := utils.WithProcfdFile(m.dstFile, func(dstFd string) error {
		// Now move the mount into the container.
		src := &mountSource{Type: mountSourcePlain, file: tmpfs}
		if err := mountViaFds(tmpDir, src, m.Destination, dstFd, "", unix.MS_MOVE, ""); err != nil {
			return fmt.Errorf("tmpcopyup: failed to move mount: %w", err)
		}
		return nil
	}); err != nil {
		return err
	}
	_ = m.dstFile.Close()
	m.dstFile = tmpfs
	return nil
}
```

`doTmpfsCopyUp` 在宿主 `/tmp` 下创建私有临时目录并配置成目标 tmpfs 挂载，得到新的 tmpfs 根句柄后明确不再按路径访问该临时目录，因为其他容器可能写入宿主 `/tmp`。它通过已保存的源目录句柄复制目录树，再用 `mountViaFds` 以 `MS_MOVE` 把临时挂载移动到容器目标位置，最后替换目标句柄；失败时通过 procfs 描述符卸载临时挂载。

### 17. 逐项复制目录树：`O_NOFOLLOW` 打开、拒绝覆盖、保留节点类型

原文件 `libcontainer/rootfs_linux.go` L546-638：
```go
func copyDirEntry(srcDir, dstDir *os.File, name string) error {
	// Get a handle to the source first, so that what we copy is the inode we
	// have checked the type of, whatever its name is made to refer to later.
	src, err := utils.Openat(srcDir, name, unix.O_PATH|unix.O_NOFOLLOW, 0)
	if err != nil {
		return fmt.Errorf("open %s: %w", srcDir.Name()+"/"+name, err)
	}
	defer src.Close()

	var st unix.Stat_t
	if err := unix.Fstat(int(src.Fd()), &st); err != nil {
		return &os.PathError{Op: "fstat", Path: src.Name(), Err: err}
	}
	var (
		dstDirFd = int(dstDir.Fd())
		dstPath  = dstDir.Name() + "/" + name
		uid, gid = int(st.Uid), int(st.Gid)
		mode     = st.Mode &^ unix.S_IFMT
	)

	switch st.Mode & unix.S_IFMT {
	case unix.S_IFDIR:
		if err := unix.Mkdirat(dstDirFd, name, 0o700); err != nil {
			return &os.PathError{Op: "mkdirat", Path: dstPath, Err: err}
		}
		dst, err := utils.Openat(dstDir, name, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_NOFOLLOW, 0)
		if err != nil {
			return fmt.Errorf("open %s: %w", dstPath, err)
		}
		defer dst.Close()
		srcSubdir, err := pathrs.Reopen(src, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC)
		if err != nil {
			return fmt.Errorf("reopen %s: %w", src.Name(), err)
		}
		defer srcSubdir.Close()
		// Keep as few handles as possible open while descending.
		src.Close()
		if err := copyDir(srcSubdir, dst); err != nil {
			return err
		}
		return fchownFchmod(dst, uid, gid, mode)
	case unix.S_IFREG:
		srcFile, err := pathrs.Reopen(src, unix.O_RDONLY|unix.O_CLOEXEC)
		if err != nil {
			return fmt.Errorf("reopen %s: %w", src.Name(), err)
		}
		defer srcFile.Close()
		dst, err := utils.Openat(dstDir, name, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW, 0o600)
		if err != nil {
			return fmt.Errorf("create %s: %w", dstPath, err)
		}
		defer dst.Close()
		if _, err := io.Copy(dst, srcFile); err != nil {
			return err
		}
		if err := fchownFchmod(dst, uid, gid, mode); err != nil {
			return err
		}
		return dst.Close()
	case unix.S_IFLNK:
		target, err := linux.Readlinkat(src, "")
		if err != nil {
			return err
		}
		if err := unix.Symlinkat(target, dstDirFd, name); err != nil {
			return &os.PathError{Op: "symlinkat", Path: dstPath, Err: err}
		}
		if err := unix.Fchownat(dstDirFd, name, uid, gid, unix.AT_SYMLINK_NOFOLLOW); err != nil {
			return &os.PathError{Op: "fchownat", Path: dstPath, Err: err}
		}
		return nil
	default:
		// A device node, a FIFO or a socket. These must not be opened, so use
		// an O_PATH handle to chown and chmod.
		if err := unix.Mknodat(dstDirFd, name, st.Mode, int(st.Rdev)); err != nil {
			return &os.PathError{Op: "mknodat", Path: dstPath, Err: err}
		}
		dst, err := utils.Openat(dstDir, name, unix.O_PATH|unix.O_NOFOLLOW, 0)
		if err != nil {
			return fmt.Errorf("open %s: %w", dstPath, err)
		}
		defer dst.Close()
		if err := unix.Fchownat(int(dst.Fd()), "", uid, gid, unix.AT_EMPTY_PATH); err != nil {
			return &os.PathError{Op: "fchownat", Path: dstPath, Err: err}
		}
		return utils.WithProcfdFile(dst, func(dstFd string) error {
			if err := unix.Chmod(dstFd, mode); err != nil {
				return &os.PathError{Op: "chmod", Path: dstPath, Err: err}
			}
			return nil
		})
	}
}
```

`copyDirEntry` 先用 `O_PATH|O_NOFOLLOW` 打开源项并 `fstat` 获知类型，再按类型处理：目录用 `Mkdirat` 后以 `O_DIRECTORY|O_NOFOLLOW` 重开并递归；普通文件以 `O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW` 新建后复制内容；符号链接用 `Readlinkat` 读出目标并以 `Symlinkat` 原样重建；设备、FIFO 与 socket 用 `Mknodat` 重建。所有对象最后按记录的属主与模式修正，目录项重复时创建操作会因 `EEXIST` 失败。

### 18. 挂载点创建：在 rootfs 句柄内创建并验证真实路径

原文件 `libcontainer/rootfs_linux.go` L695-755：
```go
func (m *mountEntry) createOpenMountpoint(root *os.File) (Err error) {
	rootfs := root.Name()
	unsafePath := pathrs.LexicallyCleanPath("/" + m.Destination)
	dstFile, err := pathrs.OpenInRoot(root, unsafePath, unix.O_PATH)
	defer func() {
		if dstFile != nil && Err != nil {
			_ = dstFile.Close()
		}
	}()
	if err == nil && m.Device == "tmpfs" {
		// If the original target exists, copy the mode for the tmpfs mount.
		stat, err := dstFile.Stat()
		if err != nil {
			return fmt.Errorf("check tmpfs source mode: %w", err)
		}
		dt := fmt.Sprintf("mode=%04o", syscallMode(stat.Mode()))
		if m.Data != "" {
			dt = dt + "," + m.Data
		}
		m.Data = dt
	}
	if err != nil {
		if !errors.Is(err, unix.ENOENT) {
			return fmt.Errorf("lookup mountpoint target: %w", err)
		}

		// If the mountpoint doesn't already exist, we want to create a mountpoint
		// that makes sense for the source. For file bind-mounts this is an empty
		// file, for everything else it's a directory.
		dstIsFile := false
		if m.Device == "bind" {
			fi, _, err := m.srcStat()
			if err != nil {
				// Error out if the source of a bind mount does not exist as we
				// will be unable to bind anything to it.
				return err
			}
			dstIsFile = !fi.IsDir()
		}
		if dstIsFile {
			dstFile, err = pathrs.CreateInRoot(root, unsafePath, 0o644)
		} else {
			dstFile, err = pathrs.MkdirAllInRoot(root, unsafePath, 0o755)
		}
		if err != nil {
			return fmt.Errorf("make mountpoint %q: %w", m.Destination, err)
		}
	}

	dstFullPath, err := procfs.ProcSelfFdReadlink(dstFile)
	if err != nil {
		return fmt.Errorf("get mount destination real path: %w", err)
	}
	if !pathrs.IsLexicallyInRoot(rootfs, dstFullPath) {
		return fmt.Errorf("mountpoint %q is outside of rootfs %q", dstFullPath, rootfs)
	}
	if relPath, err := filepath.Rel(rootfs, dstFullPath); err != nil {
		return fmt.Errorf("get relative path of %q: %w", dstFullPath, err)
	} else if relPath == "." {
		return fmt.Errorf("mountpoint %q is on the top of rootfs %q", dstFullPath, rootfs)
	}
```

`createOpenMountpoint` 用 `pathrs.OpenInRoot` 在 rootfs 内以 `O_PATH` 打开目标；若目标不存在且是绑定挂载，则根据源是文件还是目录分别用 `CreateInRoot` 建空文件或用 `MkdirAllInRoot` 建目录；对 tmpfs 则继承现有目标的模式。随后读取打开句柄的真实路径，要求它位于 rootfs 内且不能是 rootfs 根自身。后续紧接的 `checkProcMount` 调用需继续查看归档 L758 之后内容。

### 19. `/proc` 挂载白名单与 lxcfs 特例

原文件 `libcontainer/rootfs_linux.go` L1008-1071：
```go
func checkProcMount(rootfs, dest string, m mountEntry) error {
	const procPath = "/proc"
	path, err := filepath.Rel(filepath.Join(rootfs, procPath), dest)
	if err != nil {
		return err
	}
	// pass if the mount path is located outside of /proc
	if strings.HasPrefix(path, "..") {
		return nil
	}
	if path == "." {
		// Only allow bind-mounts on top of /proc, and only if the source is a
		// procfs mount.
		if m.IsBind() {
			fsSt, err := m.srcStatfs()
			if err != nil {
				return err
			}
			if fsSt.Type == unix.PROC_SUPER_MAGIC {
				if _, uSt, err := m.srcStat(); err != nil {
					return err
				} else if uSt.Ino != procRootIno {
					// We cannot error out in this case, because we've
					// supported these kinds of mounts for a long time.
					// However, we would expect users to bind-mount the root of
					// a real procfs on top of /proc in the container. We might
					// want to block this in the future.
					logrus.Warnf("bind-mount %v (source %v) is of type procfs but is not the root of a procfs (inode %d). Future versions of runc might block this configuration -- please report an issue to <https://github.com/opencontainers/runc> if you see this warning.", dest, m.srcName(), uSt.Ino)
				}
				return nil
			}
		} else if m.Device == "proc" {
			// Fresh procfs-type mounts are always safe to mount on top of /proc.
			return nil
		}
		return fmt.Errorf("%q cannot be mounted because it is not of type proc", dest)
	}

	// Here dest is definitely under /proc. Do not allow those,
	// except for a few specific entries emulated by lxcfs.
	validProcMounts := []string{
		"/proc/cpuinfo",
		"/proc/diskstats",
		"/proc/meminfo",
		"/proc/stat",
		"/proc/swaps",
		"/proc/uptime",
		"/proc/loadavg",
		"/proc/slabinfo",
		"/proc/sys/kernel/ns_last_pid",
		"/proc/sys/crypto/fips_enabled",
	}
	for _, valid := range validProcMounts {
		path, err := filepath.Rel(filepath.Join(rootfs, valid), dest)
		if err != nil {
			return err
		}
		if path == "." {
			return nil
		}
	}

	return fmt.Errorf("%q cannot be mounted because it is inside /proc", dest)
}
```

`checkProcMount` 仅对目标位于 rootfs `/proc` 下的挂载生效：在 `/proc` 本身上只允许真实 procfs 新挂载或源为 procfs 的绑定挂载，绑定源 inode 不是 procfs 根时只警告；`/proc` 子路径只允许固定列表（如 `/proc/cpuinfo`、`/proc/meminfo`、`/proc/stat`、`/proc/uptime`、`/proc/sys/kernel/ns_last_pid` 等 lxcfs 模拟项），其余一律拒绝，防止用挂载覆盖 `/proc` 中的敏感接口。

### 20. 绑定源与 idmapped 挂载的文件句柄准备

原文件 `libcontainer/mount_linux.go` L253-344：
```go
func mountFd(nsHandles *userns.Handles, m *configs.Mount) (_ *mountSource, retErr error) {
	if !m.IsBind() {
		return nil, errors.New("new mount api: only bind-mounts are supported")
	}
	if nsHandles == nil {
		nsHandles = new(userns.Handles)
		defer nsHandles.Release()
	}

	var mountFile *os.File
	var sourceType mountSourceType
	defer func() {
		if retErr != nil && mountFile != nil {
			mountFile.Close()
		}
	}()

	// Ideally, we would use OPEN_TREE_CLONE for everything, because we can
	// be sure that the file descriptor cannot be used to escape outside of
	// the mount root. Unfortunately, OPEN_TREE_CLONE is far more expensive
	// than open(2) because it requires doing mounts inside a new anonymous
	// mount namespace. So we use open(2) for standard bind-mounts, and
	// OPEN_TREE_CLONE when we need to set mount attributes here.
	//
	// While passing open(2)'d paths from the host rootfs isn't exactly the
	// safest thing in the world, the files will not survive across
	// execve(2) and "runc init" is non-dumpable so it should not be
	// possible for a malicious container process to gain access to the
	// file descriptors. We also don't do any of this for "runc exec",
	// lessening the risk even further.
	if m.IsIDMapped() {
		flags := uint(unix.OPEN_TREE_CLONE | unix.OPEN_TREE_CLOEXEC)
		if m.Flags&unix.MS_REC == unix.MS_REC {
			flags |= unix.AT_RECURSIVE
		}
		fd, err := unix.OpenTree(unix.AT_FDCWD, m.Source, flags)
		if err != nil {
			return nil, &os.PathError{Op: "open_tree(OPEN_TREE_CLONE)", Path: m.Source, Err: err}
		}
		mountFile = os.NewFile(uintptr(fd), m.Source)
		sourceType = mountSourceOpenTree

		// Configure the id mapping.
		var usernsFile *os.File
		if m.IDMapping.UserNSPath == "" {
			usernsFile, err = nsHandles.Get(userns.Mapping{
				UIDMappings: m.IDMapping.UIDMappings,
				GIDMappings: m.IDMapping.GIDMappings,
			})
			if err != nil {
				return nil, fmt.Errorf("failed to create userns for %s id-mapping: %w", m.Source, err)
			}
		} else {
			usernsFile, err = os.Open(m.IDMapping.UserNSPath)
			if err != nil {
				return nil, fmt.Errorf("failed to open existing userns for %s id-mapping: %w", m.Source, err)
			}
		}
		defer usernsFile.Close()

		setAttrFlags := uint(unix.AT_EMPTY_PATH)
		// If the mount has "ridmap" set, we apply the configuration
		// recursively. This allows you to create "rbind" mounts where only
		// the top-level mount has an idmapping. I'm not sure why you'd
		// want that, but still...
		if m.IDMapping.Recursive {
			setAttrFlags |= unix.AT_RECURSIVE
		}
		if err := unix.MountSetattr(int(mountFile.Fd()), "", setAttrFlags, &unix.MountAttr{
			Attr_set:  unix.MOUNT_ATTR_IDMAP,
			Userns_fd: uint64(usernsFile.Fd()),
		}); err != nil {
			extraMsg := ""
			if err == unix.EINVAL {
				extraMsg = " (maybe the filesystem used doesn't support idmap mounts on this kernel?)"
			}

			return nil, fmt.Errorf("failed to set MOUNT_ATTR_IDMAP on %s: %w%s", m.Source, err, extraMsg)
		}
	} else {
		var err error
		mountFile, err = os.OpenFile(m.Source, unix.O_PATH|unix.O_CLOEXEC, 0)
		if err != nil {
			return nil, err
		}
		sourceType = mountSourcePlain
	}
	return &mountSource{
		Type: sourceType,
		file: mountFile,
	}, nil
}
```

`mountFd` 只支持绑定挂载：普通绑定用 `O_PATH|O_CLOEXEC` 打开源路径，依赖 runc init 非 dumpable 且 fd 跨 execve 消失来降低风险；idmapped 挂载则用 `open_tree(OPEN_TREE_CLONE)` 克隆挂载，递归绑定带 `AT_RECURSIVE`，然后取得或创建对应 userns fd，通过 `MOUNT_ATTR_IDMAP` 设置映射并支持 `ridmap` 的递归应用。遇到 `EINVAL` 会在错误中提示文件系统可能不支持 idmap。

## 五、pathrs 辅助与文件描述符清理

### 21. 词法路径清理与根内判定

原文件 `internal/pathrs/path.go` L34-86：
```go
func IsLexicallyInRoot(root, path string) bool {
	root = strings.TrimRight(root, "/")
	path = strings.TrimRight(path, "/")
	return strings.HasPrefix(path+"/", root+"/")
}

// LexicallyCleanPath makes a path safe for use with filepath.Join. This is
// done by not only cleaning the path, but also (if the path is relative)
// adding a leading '/' and cleaning it (then removing the leading '/'). This
// ensures that a path resulting from prepending another path will always
// resolve to lexically be a subdirectory of the prefixed path. This is all
// done lexically, so paths that include symlinks won't be safe as a result of
// using CleanPath.
func LexicallyCleanPath(path string) string {
	// Deal with empty strings nicely.
	if path == "" {
		return ""
	}

	// Ensure that all paths are cleaned (especially problematic ones like
	// "/../../../../../" which can cause lots of issues).

	if filepath.IsAbs(path) {
		return filepath.Clean(path)
	}

	// If the path isn't absolute, we need to do more processing to fix paths
	// such as "../../../../<etc>/some/path". We also shouldn't convert absolute
	// paths to relative ones.
	path = filepath.Clean(string(os.PathSeparator) + path)
	// This can't fail, as (by definition) all paths are relative to root.
	path, _ = filepath.Rel(string(os.PathSeparator), path)

	return path
}

// LexicallyStripRoot returns the passed path, stripping the root path if it
// was (lexicially) inside it. Note that both passed paths will always be
// treated as absolute, and the returned path will also always be absolute. In
// addition, the paths are cleaned before stripping the root.
func LexicallyStripRoot(root, path string) string {
	// Make the paths clean and absolute.
	root, path = LexicallyCleanPath("/"+root), LexicallyCleanPath("/"+path)
	switch {
	case path == root:
		path = "/"
	case root == "/":
		// do nothing
	default:
		path = strings.TrimPrefix(path, root+"/")
	}
	return LexicallyCleanPath("/" + path)
}
```

`IsLexicallyInRoot` 通过补斜杠比较来避免前缀误判；`LexicallyCleanPath` 对空串原样返回，对绝对路径直接清理，对相对路径先补 `/` 再清理并去掉前导斜杠，保证拼到任意前缀目录后仍位于该目录下；`LexicallyStripRoot` 先统一清理并绝对化，再剥离根前缀。注释强调这些只是词法层面的约束，不解析符号链接，真正的安全打开仍依赖句柄式 API。

### 22. 根内打开与创建文件的安全语义

原文件 `internal/pathrs/root_pathrslite.go` L35-68：
```go
func OpenInRoot(root *os.File, subpath string, flags int) (*os.File, error) {
	handle, err := retryEAGAIN(func() (*os.File, error) {
		return pathrs.OpenatInRoot(root, subpath)
	})
	if err != nil {
		return nil, err
	}
	defer handle.Close()

	return Reopen(handle, flags)
}

// CreateInRoot creates a new file inside a root (as well as any missing parent
// directories) and returns a handle to said file. This effectively has
// open(O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC) semantics. The fileMode argument
// uses unix.* mode bits, *not* os.FileMode.
func CreateInRoot(root *os.File, subpath string, fileMode uint32) (*os.File, error) {
	dirFd, filename, err := MkdirAllParentInRoot(root, subpath, 0o755)
	if err != nil {
		return nil, err
	}
	defer dirFd.Close()

	// We know that the filename does not have any "/" components, and that
	// dirFd is inside the root. O_NOFOLLOW will stop us from following
	// trailing symlinks, so this is safe to do. libpathrs's Root::create_file
	// works the same way.
	const flags = unix.O_CREAT | unix.O_EXCL | unix.O_NOFOLLOW | unix.O_CLOEXEC
	fd, err := linux.Openat(int(dirFd.Fd()), filename, flags, fileMode)
	if err != nil {
		return nil, err
	}
	return os.NewFile(uintptr(fd), root.Name()+"/"+subpath), nil
}
```

`OpenInRoot` 先通过 `pathrs.OpenatInRoot` 在根句柄内解析路径并重试 `EAGAIN`，再用 `Reopen` 取得请求权限的文件句柄。`CreateInRoot` 先确保父目录存在并取得父目录 fd，最后以 `O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC` 相对父目录创建文件，不允许尾随符号链接且要求文件此前不存在；返回句柄名称仅用于日志，不参与后续路径访问。

### 23. `MkdirAllInRoot` 与模式位校验

原文件 `internal/pathrs/mkdirall_pathrslite.go` L29-63：
```go
// MkdirAllInRoot attempts to make
//
//	path, _ := securejoin.SecureJoin(root.Name(), unsafePath)
//	os.MkdirAll(path, mode)
//	os.Open(path)
//
// safer against attacks where components in the path are changed between
// SecureJoin returning and MkdirAll (or Open) being called. In particular, we
// try to detect any symlink components in the path while we are doing the
// MkdirAll.
//
// This uses (pathrs-lite).MkdirAllHandle under the hood.
func MkdirAllInRoot(root *os.File, unsafePath string, mode os.FileMode) (*os.File, error) {
	unsafePath, err := hallucinateUnsafePath(root.Name(), unsafePath)
	if err != nil {
		return nil, fmt.Errorf("failed to construct hallucinated target path: %w", err)
	}

	// Check for any silly mode bits.
	if mode&^0o7777 != 0 {
		return nil, fmt.Errorf("tried to include non-mode bits in MkdirAll mode: 0o%.3o", mode)
	}
	// Linux (and thus os.MkdirAll) silently ignores the suid and sgid bits if
	// passed. While it would make sense to return an error in that case (since
	// the user has asked for a mode that won't be applied), for compatibility
	// reasons we have to ignore these bits.
	if ignoredBits := mode &^ 0o1777; ignoredBits != 0 {
		logrus.Warnf("MkdirAll called with no-op mode bits that are ignored by Linux: 0o%.3o", ignoredBits)
		mode &= 0o1777
	}

	return retryEAGAIN(func() (*os.File, error) {
		return pathrs.MkdirAllHandle(root, unsafePath, mode)
	})
}
```

该函数意在提供比“先 `SecureJoin` 再 `MkdirAll` 再 `Open`”更安全的路径创建：解析与建目录全程基于根句柄并在逐层下降时检测符号链接。`hallucinateUnsafePath` 先构造用于错误信息的假定路径；模式参数必须只含权限位，suid/sgid 等被内核忽略的位只警告并清除；最终调用 `pathrs.MkdirAllHandle` 并带 `EAGAIN` 重试。

### 24. 通过 procfs 句柄安全打开当前线程相关文件

原文件 `internal/pathrs/procfs_pathrslite.go` L48-101：
```go
func ProcSelfOpen(subpath string, flags int) (*os.File, error) {
	proc, err := retryEAGAIN(procfs.OpenProcRoot)
	if err != nil {
		return nil, err
	}
	defer proc.Close()
	return procOpenReopen(proc.OpenSelf, subpath, flags)
}

// ProcPidOpen is a wrapper around [procfs.Handle.OpenPid] and [pathrs.Reopen],
// to let you one-shot open a procfs file with the given flags.
func ProcPidOpen(pid int, subpath string, flags int) (*os.File, error) {
	proc, err := retryEAGAIN(procfs.OpenProcRoot)
	if err != nil {
		return nil, err
	}
	defer proc.Close()
	return procOpenReopen(func(subpath string) (*os.File, error) {
		return proc.OpenPid(pid, subpath)
	}, subpath, flags)
}

// ProcThreadSelfOpen is a wrapper around [procfs.Handle.OpenThreadSelf] and
// [pathrs.Reopen], to let you one-shot open a procfs file with the given
// flags. The returned [procfs.ProcThreadSelfCloser] needs the same handling as
// when using pathrs-lite.
func ProcThreadSelfOpen(subpath string, flags int) (_ *os.File, _ procfs.ProcThreadSelfCloser, Err error) {
	proc, err := retryEAGAIN(procfs.OpenProcRoot)
	if err != nil {
		return nil, nil, err
	}
	defer proc.Close()

	handle, closer, err := retryEAGAIN2(func() (*os.File, procfs.ProcThreadSelfCloser, error) {
		return proc.OpenThreadSelf(subpath)
	})
	if err != nil {
		return nil, nil, err
	}
	if closer != nil {
		defer func() {
			if Err != nil {
				closer()
			}
		}()
	}
	defer handle.Close()

	f, err := Reopen(handle, flags)
	if err != nil {
		return nil, nil, fmt.Errorf("reopen %s: %w", handle.Name(), err)
	}
	return f, closer, nil
}
```

三个封装都先打开 procfs 根句柄，再在根内解析相对子路径并 `Reopen` 成目标权限句柄：`ProcSelfOpen` 对应 `self`，`ProcPidOpen` 指定 PID，`ProcThreadSelfOpen` 对应 `thread-self` 并返回一个 `ProcThreadSelfCloser`。若 `thread-self` 需要绑定线程或清理状态，调用方在出错路径必须调用 closer，成功时则由调用方在完成操作后处理后关闭语义。

### 25. 从 `/proc/thread-self/fd` 枚举并设置 close-on-exec

原文件 `libcontainer/utils/utils_unix.go` L41-90：
```go
func fdRangeFrom(minFd int, fn fdFunc) error {
	fdDir, closer, err := pathrs.ProcThreadSelfOpen("fd/", unix.O_DIRECTORY|unix.O_CLOEXEC)
	if err != nil {
		return fmt.Errorf("get handle to /proc/thread-self/fd: %w", err)
	}
	defer closer()
	defer fdDir.Close()

	fdList, err := fdDir.Readdirnames(-1)
	if err != nil {
		return err
	}
	for _, fdStr := range fdList {
		fd, err := strconv.Atoi(fdStr)
		// Ignore non-numeric file names.
		if err != nil {
			continue
		}
		// Ignore descriptors lower than our specified minimum.
		if fd < minFd {
			continue
		}
		// Ignore the file descriptor we used for readdir, as it will be closed
		// when we return.
		if uintptr(fd) == fdDir.Fd() {
			continue
		}
		// Run the closure.
		fn(fd)
	}
	return nil
}

// CloseExecFrom sets the O_CLOEXEC flag on all file descriptors greater or
// equal to minFd in the current process.
func CloseExecFrom(minFd int) error {
	// Use close_range(CLOSE_RANGE_CLOEXEC) if possible.
	if haveCloseRangeCloexec() {
		err := unix.CloseRange(uint(minFd), math.MaxInt32, unix.CLOSE_RANGE_CLOEXEC)
		if err == nil {
			return nil
		}

		logrus.Debugf("close_range failed, closing range one at a time (error: %v)", err)

		// If close_range fails, we fall back to the standard loop.
	}
	// Otherwise, fall back to the standard loop.
	return fdRangeFrom(minFd, unix.CloseOnExec)
}
```

`fdRangeFrom` 打开 `/proc/thread-self/fd/` 目录后枚举名字并解析数字，跳过低于最小描述符值和目录自身 fd，对每个目标调用回调。`CloseExecFrom` 优先使用 `close_range(CLOSE_RANGE_CLOEXEC)` 批量设置 O_CLOEXEC，失败时回退到逐个 `unix.CloseOnExec`。这套机制用于防止不应传递到容器的文件描述符泄漏过 `execve`。

### 26. 可执行文件封存：只读 lower-only overlayfs 挂载

原文件 `libcontainer/exeseal/overlayfs_linux.go` L53-122：
```go
func sealedOverlayfs(binPath, tmpDir string) (_ *os.File, Err error) {
	// Try to do the superblock creation first to bail out early if we can't
	// use this method.
	overlayCtx, err := fsopen("overlay", unix.FSOPEN_CLOEXEC)
	if err != nil {
		return nil, err
	}
	defer overlayCtx.Close()

	// binPath is going to be /proc/self/exe, so do a readlink to get the real
	// path. overlayfs needs the real underlying directory for this protection
	// mode to work properly.
	if realPath, err := os.Readlink(binPath); err == nil {
		binPath = realPath
	}
	binLowerDirPath, binName := filepath.Split(binPath)
	// Escape any ":"s or "\"s in the path.
	binLowerDirPath = escapeOverlayLowerDir(binLowerDirPath)

	// Overlayfs requires two lowerdirs in order to run in "lower-only" mode,
	// where writes are completely blocked. Ideally we would create a dummy
	// tmpfs for this, but it turns out that overlayfs doesn't allow for
	// anonymous mountns paths.
	// NOTE: I'm working on a patch to fix this but it won't be backported.
	dummyLowerDirPath := escapeOverlayLowerDir(tmpDir)

	// Configure the lowerdirs. The binary lowerdir needs to be on the top to
	// ensure that a file called "runc" (binName) in the dummy lowerdir doesn't
	// mask the binary.
	lowerDirStr := binLowerDirPath + ":" + dummyLowerDirPath
	if err := unix.FsconfigSetString(int(overlayCtx.Fd()), "lowerdir", lowerDirStr); err != nil {
		return nil, fmt.Errorf("fsconfig set overlayfs lowerdir=%s: %w", lowerDirStr, err)
	}

	// We don't care about xino (Linux 4.17) but it will be auto-enabled on
	// some systems (if /run/runc and /usr/bin are on different filesystems)
	// and this produces spurious dmesg log entries. We can safely ignore
	// errors when disabling this because we don't actually care about the
	// setting and we're just opportunistically disabling it.
	_ = unix.FsconfigSetString(int(overlayCtx.Fd()), "xino", "off")

	// Get an actual handle to the overlayfs.
	if err := unix.FsconfigCreate(int(overlayCtx.Fd())); err != nil {
		return nil, os.NewSyscallError("fsconfig create overlayfs", err)
	}
	overlayFd, err := fsmount(overlayCtx, unix.FSMOUNT_CLOEXEC, unix.MS_RDONLY|unix.MS_NODEV|unix.MS_NOSUID)
	if err != nil {
		return nil, err
	}
	defer overlayFd.Close()

	// Grab a handle to the binary through overlayfs.
	exeFile, err := utils.Openat(overlayFd, binName, unix.O_PATH|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if err != nil {
		return nil, fmt.Errorf("open %s from overlayfs (lowerdir=%s): %w", binName, lowerDirStr, err)
	}
	// NOTE: We would like to check that exeFile is the same as /proc/self/exe,
	// except this is a little difficult. Depending on what filesystems the
	// layers are on, overlayfs can remap the inode numbers (and it always
	// creates its own device numbers -- see ovl_map_dev_ino) so we can't do a
	// basic stat-based check. The only reasonable option would be to hash both
	// files and compare them, but this would require fully reading both files
	// which would produce a similar performance overhead to memfd cloning.
	//
	// Ultimately, there isn't a real attack to be worried about here. An
	// attacker would need to be able to modify files in /usr/sbin (or wherever
	// runc lives), at which point they could just replace the runc binary with
	// something malicious anyway.
	return exeFile, nil
}
```

`sealedOverlayfs` 用新挂载 API 先 `fsopen("overlay")`，读取 `/proc/self/exe` 的真实路径并转义 lowerdir 中的冒号与反斜杠；为满足 overlayfs 的 lower-only 模式要求准备第二个 dummy lowerdir，把二进制目录放在上层避免被同名文件遮挡。创建 overlay 后以 `FSMOUNT_CLOEXEC` 和 `MS_RDONLY|MS_NODEV|MS_NOSUID` 挂载，再用 `O_PATH|O_NOFOLLOW|O_CLOEXEC` 从 overlay 中取回可执行文件句柄。
