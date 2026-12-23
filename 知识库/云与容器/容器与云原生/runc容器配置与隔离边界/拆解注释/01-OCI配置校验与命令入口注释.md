# 拆解注释 01：OCI 配置、校验与命令入口

本篇围绕 runc 标签 `v1.6.1`（annotated tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交日期 2026-12-18）的OCI 配置结构、威胁模型、规范偏差、校验器、specconv 转换与命令入口，节选 28 处上游原文并逐段说明。全部路径相对归档目录 `上游原文/runc-v1.6.1/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行、无 CR。全部内容为静态阅读，未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs 或任何依赖，未运行任何容器、钩子、检查点恢复或测试；本专题结论未执行、未实测。

相关页面：[拆解注释索引](README.md)、[专题主文](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)。

## 一、威胁模型与规范边界

### 1. 威胁模型的核心原则：只执行配置要求

原文件 `THREAT_MODEL.md` L23-44：
```md
## Core principle

runc is responsible for correctly enforcing the isolation that the OCI
configuration asks for. If runc implements what `config.json` requests and the
container behaves as configured, there is no runc vulnerability, even if the
configuration is insecure. A vulnerability exists when untrusted content makes
runc's actual behavior weaker than the isolation it was asked to provide.

runc does not sanitize, harden or second-guess the configuration. For example:

- The set of masked and read-only paths is defined entirely by the
  configuration. If it omits `/proc/kcore` or `/proc/sysrq-trigger`, the
  container can access them.
- Mounts are performed in the order they are listed, and a later mount
  shadows an earlier one. If the configuration lists a mount on top of
  `/sys` or `/dev`, the container gets what it asked for. Masked and
  read-only paths are applied after all mounts.

runc does enforce a few safety checks regardless of the configuration, and a
way to bypass them is in scope. For example, it only allows a procfs to be
mounted on top of `/proc`, and only a few specific files (those emulated by
lxcfs) to be mounted under it.
```

这段核心原则说明 runc 的职责是正确执行 OCI 配置所要求的隔离，而不是替调用方做安全加固。掩码路径、只读路径与挂载顺序都由配置决定；若配置未列出掩码项或后面又挂载覆盖，容器得到的就是配置要求的结果。runc 仍强制少数安全不变量，例如 `/proc` 上只允许真实 procfs 或受限绑定，绕过这些检查才是安全边界问题。

### 2. 信任边界表：rootfs 与可写卷属于不可信输入

原文件 `THREAT_MODEL.md` L58-72：
```md
## Trust boundaries

| Input | Trust level | Notes |
|-------|-------------|-------|
| OCI runtime configuration (`config.json`) | **Trusted**, with exceptions (see "Configuration" below) | Provided by the container engine, which is responsible for validating user input. This includes hooks; most of them run on the host, while `createContainer` and `startContainer` run in the container's namespaces. |
| Command line, global options and environment (`--root`, `--log`, `--criu`, `--systemd-cgroup`, `--no-pivot`, `runc exec --process`, console socket, pid file, checkpoint image directory) | **Trusted** | Provided by the engine/operator. |
| Annotations listed under `potentiallyUnsafeConfigAnnotations` in `runc features` (`bundle`, `org.systemd.property.*`, `org.criu.config`) | **Trusted** | Callers must validate them. |
| Container state directory (`--root`, `/run/runc` by default) | **Trusted** | Host-side, not accessible to the container. |
| Callers of the `libcontainer` Go API | **Trusted** | |
| Container rootfs contents (binaries, libraries, symlinks, device nodes, mount points) | **Untrusted** | Primary attacker-controlled input. |
| Contents of volumes and other bind-mount sources the container can write to, including those shared with other containers | **Untrusted** | Can be modified concurrently while runc sets up another container. |
| Processes running inside the container | **Untrusted** | They can race runc during `run`, `create` and `exec`. |
| Files read by runc from the rootfs (`/etc/passwd`, `/etc/group`) | **Untrusted** | |
| What runc sees through the container's `/proc`, `/dev`, `/sys` and cgroup files the container can write to (delegated or writable cgroup hierarchy) | **Untrusted** | The container may replace or shadow them. |
| Bundle files other than `config.json` and the rootfs | **Trusted** | Provided by the engine. |
```

表格把输入分成可信与不可信两类：OCI 配置、命令行、全局选项、状态目录、`libcontainer` 调用方以及除 `config.json` 外的 bundle 文件视为可信；容器 rootfs 内容、可写卷与绑定源内容、容器内进程、rootfs 中的账号文件以及容器能改写的 `/proc`、`/dev`、`/sys` 与 cgroup 文件均不可信。可见 rootfs 路径解析、并发修改可写卷和容器内进程竞态是主要攻防面。

### 3. 配置字段的两组划分与未来字段默认归类

原文件 `THREAT_MODEL.md` L81-109：
```md
Fields that define the isolation and privileges of the container. An untrusted
user must never control them; if an engine allows that, it is a bug in the
engine, not in runc:

- mount sources, types and options (the bind-mount source path is trusted,
  even though the contents of a writable volume are not);
- the rootfs path; the rootfs must be in a directory that only root or the
  container's owner can access, as containerd, CRI-O, umoci and others do;
- devices, device cgroup rules, cgroup path and resource limits;
- capabilities, seccomp, AppArmor and SELinux labels, `noNewPrivileges`,
  masked and read-only paths;
- namespace paths and user namespace mappings;
- sysctls (engines must only allow safe ones);
- hooks and the annotations listed above.

Fields that only describe what runs inside the container: process arguments,
environment, working directory, uid and gid, hostname, and mount destinations.
Engines commonly take them from untrusted input (`ENTRYPOINT`, `ENV`,
`WORKDIR` and `USER` in an image; `command`, `env`, `workingDir` and
`mountPath` in a pod spec). runc does not validate them and does not need to:
they cannot give the container more than the first group allows. If some value
of these fields makes runc break the requested isolation, it is a runc
vulnerability. For example, CVE-2024-21626 could be exploited by setting the
working directory to `/proc/self/fd/<N>`, which pointed to a leaked host
directory; and a mount destination must be resolved inside the rootfs even if
it contains `..` or goes through a symlink in the rootfs.

Fields added to the runtime spec in the future are in the first group unless
this document says otherwise.
```

文中把配置字段分成两组：定义隔离与特权的一组绝不能被不受信任用户控制，包括挂载源与选项、rootfs 路径、设备、cgroup 规则与限制、能力、seccomp、LSM 标签、`noNewPrivileges`、掩码与只读路径、命名空间路径与映射、sysctl、钩子与特定注解；只描述容器内进程的一组包括参数、环境、工作目录、uid/gid、主机名与挂载目标。后者可由引擎从镜像或编排输入填入，但必须仍受前一组约束。

### 4. 规范符合性声明与两处明确偏差

原文件 `docs/spec-conformance.md` L1-17：
```md
# Spec conformance

This branch of runc implements the [OCI Runtime Spec v1.3.0](https://github.com/opencontainers/runtime-spec/tree/v1.3.0)
for the `linux` platform.

## Deviations

runc deviates from the spec in the following ways:

* [`ociVersion`](https://github.com/opencontainers/runtime-spec/blob/v1.3.0/config.md#specification-version)
  is not validated: runc does not generate an error if it is missing, empty, not
  in SemVer format, or specifies a version not supported by runc (e.g. with a
  different major version).
* If [`umask`](https://github.com/opencontainers/runtime-spec/blob/v1.3.0/config.md#user)
  is not specified, the umask of the container init process is set to `0022`,
  rather than left unchanged from the calling process' umask. For `runc exec`,
  the umask is left unchanged.
```

文档声明该分支面向 OCI Runtime Spec v1.3.0 的 Linux 平台实现，并列出两处偏差：其一是不校验 `ociVersion`，缺失、为空、非 SemVer 或主版本不受支持时均不报错；其二是未指定 `umask` 时容器 init 进程默认设为 `0022`，而非沿用调用进程的 umask，但 `runc exec` 会保留调用方 umask。这两点直接决定检测方对配置字段与进程属性的预期。

### 5. OCI Spec 顶层结构

原文件 `vendor/github.com/opencontainers/runtime-spec/specs-go/config.go` L6-36：
```go
type Spec struct {
	// Version of the Open Container Initiative Runtime Specification with which the bundle complies.
	Version string `json:"ociVersion"`
	// Process configures the container process.
	Process *Process `json:"process,omitempty"`
	// Root configures the container's root filesystem.
	Root *Root `json:"root,omitempty"`
	// Hostname configures the container's hostname.
	Hostname string `json:"hostname,omitempty"`
	// Domainname configures the container's domainname.
	Domainname string `json:"domainname,omitempty"`
	// Mounts configures additional mounts (on top of Root).
	Mounts []Mount `json:"mounts,omitempty"`
	// Hooks configures callbacks for container lifecycle events.
	Hooks *Hooks `json:"hooks,omitempty" platform:"linux,solaris,zos"`
	// Annotations contains arbitrary metadata for the container.
	Annotations map[string]string `json:"annotations,omitempty"`

	// Linux is platform-specific configuration for Linux based containers.
	Linux *Linux `json:"linux,omitempty" platform:"linux"`
	// Solaris is platform-specific configuration for Solaris based containers.
	Solaris *Solaris `json:"solaris,omitempty" platform:"solaris"`
	// Windows is platform-specific configuration for Windows based containers.
	Windows *Windows `json:"windows,omitempty" platform:"windows"`
	// VM specifies configuration for virtual-machine-based containers.
	VM *VM `json:"vm,omitempty" platform:"vm"`
	// ZOS is platform-specific configuration for z/OS based containers.
	ZOS *ZOS `json:"zos,omitempty" platform:"zos"`
	// FreeBSD is platform-specific configuration for FreeBSD based containers.
	FreeBSD *FreeBSD `json:"freebsd,omitempty" platform:"freebsd"`
}
```

`Spec` 结构列出了 `config.json` 的顶层字段：`ociVersion`、`process`、`root`、`hostname`、`domainname`、`mounts`、`hooks`、`annotations` 以及各平台专用块。Linux 容器主要使用 `linux` 块；`solaris`、`windows`、`vm`、`zos`、`freebsd` 字段在该 Linux 构建中不参与 libcontainer 配置转换。

### 6. Linux 平台字段总览

原文件 `vendor/github.com/opencontainers/runtime-spec/specs-go/config.go` L223-262：
```go
type Linux struct {
	// UIDMapping specifies user mappings for supporting user namespaces.
	UIDMappings []LinuxIDMapping `json:"uidMappings,omitempty"`
	// GIDMapping specifies group mappings for supporting user namespaces.
	GIDMappings []LinuxIDMapping `json:"gidMappings,omitempty"`
	// Sysctl are a set of key value pairs that are set for the container on start
	Sysctl map[string]string `json:"sysctl,omitempty"`
	// Resources contain cgroup information for handling resource constraints
	// for the container
	Resources *LinuxResources `json:"resources,omitempty"`
	// CgroupsPath specifies the path to cgroups that are created and/or joined by the container.
	// The path is expected to be relative to the cgroups mountpoint.
	// If resources are specified, the cgroups at CgroupsPath will be updated based on resources.
	CgroupsPath string `json:"cgroupsPath,omitempty"`
	// Namespaces contains the namespaces that are created and/or joined by the container
	Namespaces []LinuxNamespace `json:"namespaces,omitempty"`
	// Devices are a list of device nodes that are created for the container
	Devices []LinuxDevice `json:"devices,omitempty"`
	// NetDevices are key-value pairs, keyed by network device name on the host, moved to the container's network namespace.
	NetDevices map[string]LinuxNetDevice `json:"netDevices,omitempty"`
	// Seccomp specifies the seccomp security settings for the container.
	Seccomp *LinuxSeccomp `json:"seccomp,omitempty"`
	// RootfsPropagation is the rootfs mount propagation mode for the container.
	RootfsPropagation string `json:"rootfsPropagation,omitempty"`
	// MaskedPaths masks over the provided paths inside the container.
	MaskedPaths []string `json:"maskedPaths,omitempty"`
	// ReadonlyPaths sets the provided paths as RO inside the container.
	ReadonlyPaths []string `json:"readonlyPaths,omitempty"`
	// MountLabel specifies the selinux context for the mounts in the container.
	MountLabel string `json:"mountLabel,omitempty"`
	// IntelRdt contains Intel Resource Director Technology (RDT) information for
	// handling resource constraints and monitoring metrics (e.g., L3 cache, memory bandwidth) for the container
	IntelRdt *LinuxIntelRdt `json:"intelRdt,omitempty"`
	// MemoryPolicy contains NUMA memory policy for the container.
	MemoryPolicy *LinuxMemoryPolicy `json:"memoryPolicy,omitempty"`
	// Personality contains configuration for the Linux personality syscall
	Personality *LinuxPersonality `json:"personality,omitempty"`
	// TimeOffsets specifies the offset for supporting time namespaces.
	TimeOffsets map[string]LinuxTimeOffset `json:"timeOffsets,omitempty"`
}
```

`Linux` 结构把隔离与资源边界集中在同一块中：uid/gid 映射、sysctl、资源限制、`cgroupsPath`、命名空间数组、设备数组、网络设备映射、seccomp、rootfs 传播模式、掩码与只读路径、`mountLabel`、Intel RDT、NUMA 内存策略、personality 与时间命名空间偏移。理解这些字段如何映射到 `configs.Config` 与 `initConfig`，是后续检查点分析的起点。

## 二、OCI 配置约定与钩子

### 7. libcontainer 的 Config 结构（上半部分）

原文件 `libcontainer/configs/config.go` L95-160：
```go
type Config struct {
	// NoPivotRoot will use MS_MOVE and a chroot to jail the process into the container's rootfs
	// This is a common option when the container is running in ramdisk.
	NoPivotRoot bool `json:"no_pivot_root,omitempty"`

	// ParentDeathSignal specifies the signal that is sent to the container's process in the case
	// that the parent process dies.
	ParentDeathSignal int `json:"parent_death_signal,omitempty"`

	// Path to a directory containing the container's root filesystem.
	Rootfs string `json:"rootfs"`

	// Umask is the umask to use inside of the container.
	Umask *uint32 `json:"umask,omitempty"`

	// Readonlyfs will remount the container's rootfs as readonly where only externally mounted
	// bind mounts are writable.
	Readonlyfs bool `json:"readonlyfs,omitempty"`

	// Specifies the mount propagation flags to be applied to /.
	RootPropagation int `json:"rootPropagation,omitempty"`

	// Mounts specify additional source and destination paths that will be mounted inside the container's
	// rootfs and mount namespace if specified.
	Mounts []*Mount `json:"mounts"`

	// The device nodes that should be automatically created within the container upon container start.  Note, make sure that the node is marked as allowed in the cgroup as well!
	Devices []*devices.Device `json:"devices"`

	// NetDevices are key-value pairs, keyed by network device name, moved to the container's network namespace.
	NetDevices map[string]*LinuxNetDevice `json:"netDevices,omitempty"`

	MountLabel string `json:"mount_label,omitempty"`

	// Hostname optionally sets the container's hostname if provided.
	Hostname string `json:"hostname,omitempty"`

	// Domainname optionally sets the container's domainname if provided.
	Domainname string `json:"domainname,omitempty"`

	// Namespaces specifies the container's namespaces that it should setup when cloning the init process
	// If a namespace is not provided that namespace is shared from the container's parent process.
	Namespaces Namespaces `json:"namespaces"`

	// Capabilities specify the capabilities to keep when executing the process inside the container
	// All capabilities not specified will be dropped from the processes capability mask.
	Capabilities *Capabilities `json:"capabilities,omitempty"`

	// Networks specifies the container's network setup to be created.
	Networks []*Network `json:"networks,omitempty"`

	// Routes can be specified to create entries in the route table as the container is started.
	Routes []*Route `json:"routes,omitempty"`

	// Cgroups specifies specific cgroup settings for the various subsystems that the container is
	// placed into to limit the resources the container has available.
	Cgroups *cgroups.Cgroup `json:"cgroups"`

	// AppArmorProfile specifies the profile to apply to the process running in the container and is
	// change at the time the process is executed.
	AppArmorProfile string `json:"apparmor_profile,omitempty"`

	// ProcessLabel specifies the label to apply to the process running in the container.  It is
	// commonly used by selinux.
	ProcessLabel string `json:"process_label,omitempty"`

```

`Config` 把 OCI 字段转换成运行时内部表示：是否 `NoPivotRoot`、父进程死亡信号、rootfs 绝对路径、umask、只读根文件系统、根传播标志、挂载数组、设备与绑定设备、`MountLabel`、主机名与域名、命名空间集合、能力集、网络与路由、cgroup 配置等。注意这里的挂载、设备与命名空间都是运行时对象，校验器随后对它们做严格检查。

### 8. 六类钩子名称与 `HasHook`

原文件 `libcontainer/configs/config.go` L418-455：
```go
const (
	// Prestart commands are executed after the container namespaces are created,
	// but before the user supplied command is executed from init.
	// Note: This hook is now deprecated
	// Prestart commands are called in the Runtime namespace.
	Prestart HookName = "prestart"

	// CreateRuntime commands MUST be called as part of the create operation after
	// the runtime environment has been created but before the pivot_root has been executed.
	// CreateRuntime is called immediately after the deprecated Prestart hook.
	// CreateRuntime commands are called in the Runtime Namespace.
	CreateRuntime HookName = "createRuntime"

	// CreateContainer commands MUST be called as part of the create operation after
	// the runtime environment has been created but before the pivot_root has been executed.
	// CreateContainer commands are called in the Container namespace.
	CreateContainer HookName = "createContainer"

	// StartContainer commands MUST be called as part of the start operation and before
	// the container process is started.
	// StartContainer commands are called in the Container namespace.
	StartContainer HookName = "startContainer"

	// Poststart commands are executed after the container init process starts.
	// Poststart commands are called in the Runtime Namespace.
	Poststart HookName = "poststart"

	// Poststop commands are executed after the container init process exits.
	// Poststop commands are called in the Runtime Namespace.
	Poststop HookName = "poststop"
)

// HasHook checks if config has any hooks with any given names configured.
func (c *Config) HasHook(names ...HookName) bool {
	if c.Hooks == nil {
		return false
	}
	for _, h := range names {
```

钩子常量覆盖 `prestart`（已弃用）、`createRuntime`、`createContainer`、`startContainer`、`poststart` 与 `poststop`；注释明确各自运行在运行时命名空间还是容器命名空间，以及在 `create` 或 `start` 的哪个阶段执行。`HasHook` 用于在收集 OCI 状态或准备进程时判断是否需要执行相应钩子。

### 9. 钩子运行与默认环境填充

原文件 `libcontainer/configs/config.go` L536-555：
```go
func (hooks Hooks) Run(name HookName, state *specs.State) error {
	list := hooks[name]
	for i, h := range list {
		if err := h.Run(state); err != nil {
			return fmt.Errorf("error running %s hook #%d: %w", name, i, err)
		}
	}

	return nil
}

// SetDefaultEnv sets the environment for those CommandHook entries
// that do not have one set.
func (hooks HookList) SetDefaultEnv(env []string) {
	for _, h := range hooks {
		if ch, ok := h.(CommandHook); ok && len(ch.Env) == 0 {
			ch.Env = env
		}
	}
}
```

`Hooks.Run` 按配置顺序执行同一名称下的全部钩子，任一失败立即返回带名称与序号包装的错误；`HookList.SetDefaultEnv` 为没有设置环境的命令钩子补上默认环境变量。这里没有静默忽略失败的逻辑，因此钩子错误会沿 `init` 状态机或容器生命周期向上传播。

### 10. 命令钩子执行、标准输入与超时强杀

原文件 `libcontainer/configs/config.go` L577-635：
```go
type Command struct {
	Path    string         `json:"path"`
	Args    []string       `json:"args"`
	Env     []string       `json:"env"`
	Dir     string         `json:"dir"`
	Timeout *time.Duration `json:"timeout"`
}

// NewCommandHook will execute the provided command when the hook is run.
func NewCommandHook(cmd *Command) CommandHook {
	return CommandHook{
		Command: cmd,
	}
}

type CommandHook struct {
	*Command
}

func (c *Command) Run(s *specs.State) error {
	b, err := json.Marshal(s)
	if err != nil {
		return err
	}
	var stdout, stderr bytes.Buffer
	cmd := exec.Cmd{
		Path:   c.Path,
		Args:   c.Args,
		Env:    c.Env,
		Stdin:  bytes.NewReader(b),
		Stdout: &stdout,
		Stderr: &stderr,
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	errC := make(chan error, 1)
	go func() {
		err := cmd.Wait()
		if err != nil {
			err = fmt.Errorf("%w, stdout: %s, stderr: %s", err, stdout.String(), stderr.String())
		}
		errC <- err
	}()
	var timerCh <-chan time.Time
	if c.Timeout != nil {
		timer := time.NewTimer(*c.Timeout)
		defer timer.Stop()
		timerCh = timer.C
	}
	select {
	case err := <-errC:
		return err
	case <-timerCh:
		_ = cmd.Process.Kill()
		<-errC //nolint:errcheck // Wait error is expected after Kill.
		return fmt.Errorf("hook ran past specified timeout of %.1fs", c.Timeout.Seconds())
	}
}
```

`Command` 描述钩子的路径、参数、环境、工作目录与超时。`Run` 把 OCI 状态序列化为 JSON 写入钩子标准输入，同时缓存标准输出与标准错误；若配置了超时，计时器到点后杀掉子进程并等待回收，再返回超时错误。未配置超时则一直等待。失败信息会附带输出内容，可成为配置错误或钩子异常的证据。

### 11. 挂载结构及绑定、只读延迟、idmapped 判定

原文件 `libcontainer/configs/mount_linux.go` L9-64：
```go
type MountIDMapping struct {
	// Recursive indicates if the mapping needs to be recursive.
	Recursive bool `json:"recursive,omitempty"`

	// UserNSPath is a path to a user namespace that indicates the necessary
	// id-mappings for MOUNT_ATTR_IDMAP. If set to non-"", UIDMappings and
	// GIDMappings must be set to nil.
	UserNSPath string `json:"userns_path,omitempty"`

	// UIDMappings is the uid mapping set for this mount, to be used with
	// MOUNT_ATTR_IDMAP.
	UIDMappings []IDMap `json:"uid_mappings,omitempty"`

	// GIDMappings is the gid mapping set for this mount, to be used with
	// MOUNT_ATTR_IDMAP.
	GIDMappings []IDMap `json:"gid_mappings,omitempty"`
}

type Mount struct {
	// Source path for the mount.
	Source string `json:"source"`

	// Destination path for the mount inside the container.
	Destination string `json:"destination"`

	// Device the mount is for.
	Device string `json:"device"`

	// Mount flags.
	Flags int `json:"flags,omitempty"`

	// Mount flags that were explicitly cleared in the configuration (meaning
	// the user explicitly requested that these flags *not* be set).
	ClearedFlags int `json:"cleared_flags,omitempty"`

	// Propagation flags.
	PropagationFlags []int `json:"propagation_flags,omitempty"`

	// Mount data applied to the mount.
	Data string `json:"data,omitempty"`

	// Relabel field is ignored.
	//
	// Deprecated: do not use. This field will be removed in runc 1.7.
	Relabel string `json:"-"`

	// RecAttr represents mount properties to be applied recursively (AT_RECURSIVE), see mount_setattr(2).
	RecAttr *unix.MountAttr `json:"rec_attr,omitempty"`

	// Extensions are additional flags that are specific to runc.
	Extensions int `json:"extensions,omitempty"`

	// Mapping is the MOUNT_ATTR_IDMAP configuration for the mount. If non-nil,
	// the mount is configured to use MOUNT_ATTR_IDMAP-style id mappings.
	IDMapping *MountIDMapping `json:"id_mapping,omitempty"`
}
```

`Mount` 结构在 OCI 挂载字段外增加了 `Data`、`IDMapping`、`RecAttr`、`Extensions`、`DstFile` 等内部字段；`MountIDMapping` 保存 UID/GID 映射、`UserNSPath` 与是否递归。`IsBind` 判断 `MS_BIND`，`IsIDMapped` 判断是否带 idmap 元数据，`IsReadonlyDeferred` 判断是否推迟到 rootfs 收尾阶段再 remount 只读，这些判定直接驱动校验器与挂载路径。

## 三、配置校验器

### 12. 校验顺序：严格检查与向后兼容警告

原文件 `libcontainer/configs/validate/validator.go` L21-55：
```go
func Validate(config *configs.Config) error {
	checks := []check{
		cgroupsCheck,
		intelrdtCheck,
		ioPriority,
		memoryPolicy,
		mountns,
		mountsStrict,
		namespaces,
		netdevices,
		network,
		rootfs,
		rootlessEUIDCheck,
		scheduler,
		seccompCheck,
		selinuxCheck,
		sysctl,
		uts,
	}
	for _, c := range checks {
		if err := c(config); err != nil {
			return err
		}
	}
	// Relaxed validation rules for backward compatibility
	warns := []check{
		mountsWarn,
	}
	for _, c := range warns {
		if err := c(config); err != nil {
			logrus.WithError(err).Warn("configuration")
		}
	}
	return nil
}
```

`Validate` 依次执行 cgroup、Intel RDT、IO 优先级、内存策略、挂载命名空间、挂载严格规则、命名空间、网络设备、网络、rootfs、rootless、调度器、seccomp、SELinux、sysctl 与 UTS 检查，任一失败即返回。`mountsWarn` 单独作为宽松检查，只对相对目标路径记录警告以保持向后兼容，不阻止创建。

### 13. rootfs 校验：绝对路径、非符号链接、不能是根

原文件 `libcontainer/configs/validate/validator.go` L59-81：
```go
func rootfs(config *configs.Config) error {
	if _, err := os.Stat(config.Rootfs); err != nil {
		return fmt.Errorf("invalid rootfs: %w", err)
	}
	cleaned, err := filepath.Abs(config.Rootfs)
	if err != nil {
		return fmt.Errorf("invalid rootfs: %w", err)
	}
	if cleaned, err = filepath.EvalSymlinks(cleaned); err != nil {
		return fmt.Errorf("invalid rootfs: %w", err)
	}
	if filepath.Clean(config.Rootfs) != cleaned {
		return errors.New("invalid rootfs: not an absolute path, or a symlink")
	}
	// Host's / can't be used as the container rootfs. With a private mount
	// namespace, pivot_root (or MS_MOVE with no-pivot) fails. Without it,
	// container mounts (such as proc, dev etc.) are mounted on top of the
	// host ones.
	if cleaned == "/" {
		return errors.New("invalid rootfs: / is not allowed")
	}
	return nil
}
```

`rootfs` 先 `Stat` 路径，再做 `Abs` 与 `EvalSymlinks`，要求清理后的输入路径与解析结果完全一致，从而拒绝相对路径和符号链接；随后明确拒绝 `/`。注释解释了原因：私有挂载命名空间中 `pivot_root` 或 `MS_MOVE` 无法把宿主根作为目标，共享挂载命名空间时容器挂载又会覆盖宿主挂载点。

### 14. 缺少私有挂载命名空间时的限制集合

原文件 `libcontainer/configs/validate/validator.go` L142-172：
```go
func mountns(config *configs.Config) error {
	if config.Namespaces.Contains(configs.NEWNS) {
		return nil
	}
	// Restricting sys entries is done by mounting over them.
	if len(config.MaskPaths) > 0 || len(config.ReadonlyPaths) > 0 {
		return errors.New("unable to restrict sys entries without a private MNT namespace")
	}
	// A read-only rootfs is implemented by remounting / read-only.
	if config.Readonlyfs {
		return errors.New("unable to make rootfs read-only without a private MNT namespace")
	}
	// Same for mounts which can only be made read-only by a remount.
	for _, m := range config.Mounts {
		if m.IsReadonlyDeferred() {
			return fmt.Errorf("unable to make %s read-only without a private MNT namespace", m.Destination)
		}
	}
	// Without pivot_root, the container rootfs is moved on top of /
	// (and host's procfs and sysfs mounts are unmounted).
	if config.NoPivotRoot {
		return errors.New("unable to use no-pivot without a private MNT namespace")
	}
	// Rootfs propagation is applied to / and to the parent mount of
	// the container rootfs.
	if config.RootPropagation != 0 {
		return errors.New("unable to set rootfs propagation without a private MNT namespace")
	}

	return nil
}
```

当配置没有私有 `NEWNS` 时，任何依赖挂载覆盖或 remount 的隔离都不能生效：非空掩码或只读路径被拒绝，只读 rootfs 被拒绝，任何需要延迟只读的挂载被拒绝，`NoPivotRoot` 被拒绝，非零根传播标志也被拒绝。这组检查防止调用方误以为配置了限制而实际共享宿主挂载视图。

### 15. 用户、cgroup 与时间命名空间检查

原文件 `libcontainer/configs/validate/validator.go` L182-223：
```go
func namespaces(config *configs.Config) error {
	if config.Namespaces.Contains(configs.NEWUSER) {
		if _, err := os.Stat("/proc/self/ns/user"); errors.Is(err, os.ErrNotExist) {
			return errors.New("user namespaces aren't enabled in the kernel")
		}
		hasPath := config.Namespaces.PathOf(configs.NEWUSER) != ""
		hasMappings := config.UIDMappings != nil || config.GIDMappings != nil
		if !hasPath && !hasMappings {
			return errors.New("user namespaces enabled, but no namespace path to join nor mappings to apply specified")
		}
		// The hasPath && hasMappings validation case is handled in specconv --
		// we cache the mappings in Config during specconv in the hasPath case,
		// so we cannot do that validation here.
	} else {
		if config.UIDMappings != nil || config.GIDMappings != nil {
			return errors.New("user namespace mappings specified, but user namespace isn't enabled in the config")
		}
	}

	if config.Namespaces.Contains(configs.NEWCGROUP) {
		if _, err := os.Stat("/proc/self/ns/cgroup"); errors.Is(err, os.ErrNotExist) {
			return errors.New("cgroup namespaces aren't enabled in the kernel")
		}
	}

	if config.Namespaces.Contains(configs.NEWTIME) {
		if _, err := os.Stat("/proc/self/timens_offsets"); errors.Is(err, os.ErrNotExist) {
			return errors.New("time namespaces aren't enabled in the kernel")
		}
		hasPath := config.Namespaces.PathOf(configs.NEWTIME) != ""
		hasOffsets := config.TimeOffsets != nil
		if hasPath && hasOffsets {
			return errors.New("time namespace enabled, but both namespace path and time offsets specified -- you may only provide one")
		}
	} else {
		if config.TimeOffsets != nil {
			return errors.New("time namespace offsets specified, but time namespace isn't enabled in the config")
		}
	}

	return nil
}
```

`namespaces` 检查内核是否暴露 `/proc/self/ns/user`、`/proc/self/ns/cgroup` 与 `/proc/self/timens_offsets`；启用用户命名空间时必须有路径或映射，未启用时禁止携带映射；时间命名空间不允许同时给出路径与偏移，未启用时禁止偏移。对于同时给 userns 路径与映射的兼容情况，检查交由 specconv 的缓存映射逻辑处理。

### 16. sysctl 白名单、主机网络命名空间与 ucounts 限制

原文件 `libcontainer/configs/validate/validator.go` L257-316：
```go
func sysctl(config *configs.Config) error {
	validSysctlMap := map[string]bool{
		"kernel.msgmax":          true,
		"kernel.msgmnb":          true,
		"kernel.msgmni":          true,
		"kernel.sem":             true,
		"kernel.shmall":          true,
		"kernel.shmmax":          true,
		"kernel.shmmni":          true,
		"kernel.shm_rmid_forced": true,
	}

	var (
		netOnce    sync.Once
		hostnet    bool
		hostnetErr error
	)

	for s := range config.Sysctl {
		s := convertSysctlVariableToDotsSeparator(s)
		if validSysctlMap[s] || strings.HasPrefix(s, "fs.mqueue.") {
			if config.Namespaces.Contains(configs.NEWIPC) {
				continue
			} else {
				return fmt.Errorf("sysctl %q is not allowed in the hosts ipc namespace", s)
			}
		}
		if strings.HasPrefix(s, "net.") {
			// Is container using host netns?
			// Here "host" means "current", not "initial".
			netOnce.Do(func() {
				if !config.Namespaces.Contains(configs.NEWNET) {
					hostnet = true
					return
				}
				path := config.Namespaces.PathOf(configs.NEWNET)
				if path == "" {
					// own netns, so hostnet = false
					return
				}
				hostnet, hostnetErr = isHostNetNS(path)
			})
			if hostnetErr != nil {
				return fmt.Errorf("invalid netns path: %w", hostnetErr)
			}
			if hostnet {
				return fmt.Errorf("sysctl %q not allowed in host network namespace", s)
			}
			continue
		}
		if config.Namespaces.Contains(configs.NEWUTS) {
			switch s {
			case "kernel.domainname":
				// This is namespaced and there's no explicit OCI field for it.
				continue
			case "kernel.hostname":
				// This is namespaced but there's a conflicting (dedicated) OCI field for it.
				return fmt.Errorf("sysctl %q is not allowed as it conflicts with the OCI %q field", s, "hostname")
			}
		}
```

`sysctl` 只允许 IPC 白名单与 `fs.mqueue.*`（且需私有 IPC 命名空间），或位于命名空间内的 `net.*`；若容器使用主机网络命名空间（没有 `NEWNET` 或 `NEWNET` 路径指向宿主），则拒绝所有 `net.*`。`kernel.hostname` 因与 OCI 专用字段冲突被拒绝，`kernel.domainname` 在私有 UTS 下允许。`user.*` 属于 ucounts，只有带用户命名空间才放行，防止改写宿主全局计数。

### 17. 绑定挂载不得带文件系统选项，idmapped 挂载需绑定且非 rootless

原文件 `libcontainer/configs/validate/validator.go` L398-446：
```go
func checkBindOptions(m *configs.Mount) error {
	if !m.IsBind() {
		return nil
	}
	// We must reject bind-mounts that also have filesystem-specific mount
	// options, because the kernel will completely ignore these flags and we
	// cannot set them per-mountpoint.
	//
	// It should be noted that (due to how the kernel caches superblocks), data
	// options could also silently ignored for other filesystems even when
	// doing a fresh mount, but there is no real way to avoid this (and it
	// matches how everything else works). There have been proposals to make it
	// possible for userspace to detect this caching, but this wouldn't help
	// runc because the behaviour wouldn't even be desirable for most users.
	if m.Data != "" {
		return errors.New("bind mounts cannot have any filesystem-specific options applied")
	}
	return nil
}

func checkIDMapMounts(config *configs.Config, m *configs.Mount) error {
	// Make sure MOUNT_ATTR_IDMAP is not set on any of our mounts. This
	// attribute is handled differently to all other attributes (through
	// m.IDMapping), so make sure we never store it in the actual config. This
	// really shouldn't ever happen.
	if m.RecAttr != nil && (m.RecAttr.Attr_set|m.RecAttr.Attr_clr)&unix.MOUNT_ATTR_IDMAP != 0 {
		return errors.New("mount configuration cannot contain recAttr for MOUNT_ATTR_IDMAP")
	}
	if !m.IsIDMapped() {
		return nil
	}
	if !m.IsBind() {
		return errors.New("id-mapped mounts are only supported for bind-mounts")
	}
	if config.RootlessEUID {
		return errors.New("id-mapped mounts are not supported for rootless containers")
	}
	if m.IDMapping.UserNSPath == "" {
		if len(m.IDMapping.UIDMappings) == 0 || len(m.IDMapping.GIDMappings) == 0 {
			return errors.New("id-mapped mounts must have both uid and gid mappings specified")
		}
	} else {
		if m.IDMapping.UIDMappings != nil || m.IDMapping.GIDMappings != nil {
			// should never happen
			return errors.New("[internal error] id-mapped mounts cannot have both userns_path and uid and gid mappings specified")
		}
	}
	return nil
}
```

`checkBindOptions` 拒绝在绑定挂载上同时设置 `Data`，因为内核会忽略每个挂载点的文件系统专用选项。`checkIDMapMounts` 禁止在 `RecAttr` 中直接携带 `MOUNT_ATTR_IDMAP`，要求 idmapped 挂载必须是绑定挂载、非 rootless，并且要么同时具备 uid/gid 映射，要么只给用户命名空间路径，二者不可混用。

### 18. rootless 模式下的用户命名空间与挂载 uid/gid 校验

原文件 `libcontainer/configs/validate/rootless.go` L14-87：
```go
func rootlessEUIDCheck(config *configs.Config) error {
	if !config.RootlessEUID {
		return nil
	}
	if err := rootlessEUIDMappings(config); err != nil {
		return err
	}
	if err := rootlessEUIDMount(config); err != nil {
		return err
	}

	// XXX: We currently can't verify the user config at all, because
	//      configs.Config doesn't store the user-related configs. So this
	//      has to be verified by setupUser() in init_linux.go.

	return nil
}

func rootlessEUIDMappings(config *configs.Config) error {
	if !config.Namespaces.Contains(configs.NEWUSER) {
		return errors.New("rootless container requires user namespaces")
	}
	// We only require mappings if we are not joining another userns.
	if config.Namespaces.IsPrivate(configs.NEWUSER) {
		if len(config.UIDMappings) == 0 {
			return errors.New("rootless containers requires at least one UID mapping")
		}
		if len(config.GIDMappings) == 0 {
			return errors.New("rootless containers requires at least one GID mapping")
		}
	}
	return nil
}

// rootlessEUIDMount verifies that all mounts have valid uid=/gid= options,
// i.e. their arguments has proper ID mappings.
func rootlessEUIDMount(config *configs.Config) error {
	// XXX: We could whitelist allowed devices at this point, but I'm not
	//      convinced that's a good idea. The kernel is the best arbiter of
	//      access control.

	// Check that the options list doesn't contain any uid= or gid= entries
	// that don't resolve to root.
	for _, mount := range config.Mounts {
		// Look for a common substring; skip further processing
		// if there can't be any uid= or gid= options.
		if !strings.Contains(mount.Data, "id=") {
			continue
		}
		for opt := range strings.SplitSeq(mount.Data, ",") {
			if str, ok := strings.CutPrefix(opt, "uid="); ok {
				uid, err := strconv.Atoi(str)
				if err != nil {
					// Ignore unknown mount options.
					continue
				}
				if _, err := config.HostUID(uid); err != nil {
					return fmt.Errorf("cannot specify %s mount option for rootless container: %w", opt, err)
				}
			} else if str, ok := strings.CutPrefix(opt, "gid="); ok {
				gid, err := strconv.Atoi(str)
				if err != nil {
					// Ignore unknown mount options.
					continue
				}
				if _, err := config.HostGID(gid); err != nil {
					return fmt.Errorf("cannot specify %s mount option for rootless container: %w", opt, err)
				}
			}
		}
	}

	return nil
}
```

`rootlessEUIDCheck` 在 `RootlessEUID` 为真时要求存在用户命名空间；如果用户命名空间是私有的，则需要至少一条 UID 映射与一条 GID 映射，若只是加入已有 userns 则无需新建映射。随后检查每个挂载的 `uid=`、`gid=` 选项，要求这些数值必须能通过当前配置映射到宿主 root；无法解析为数字的选项被忽略，其余不可映射值直接报错。

## 四、OCI 到 libcontainer 的转换

### 19. 私有网络自动 loopback 与 idmap/ridmap 继承 userns 映射

原文件 `libcontainer/specconv/spec_linux.go` L459-483：
```go
		if config.Namespaces.IsPrivate(configs.NEWNET) {
			config.Networks = []*configs.Network{
				{
					Type: "loopback",
				},
			}
		}
		if config.Namespaces.Contains(configs.NEWUSER) {
			if err := setupUserNamespace(spec, config); err != nil {
				return nil, err
			}
			// For idmap and ridmap mounts without explicit mappings, use the
			// ones from the container's userns. If we are joining another
			// userns, stash the path.
			for _, m := range config.Mounts {
				if m.IDMapping != nil && m.IDMapping.UIDMappings == nil && m.IDMapping.GIDMappings == nil {
					if path := config.Namespaces.PathOf(configs.NEWUSER); path != "" {
						m.IDMapping.UserNSPath = path
					} else {
						m.IDMapping.UIDMappings = config.UIDMappings
						m.IDMapping.GIDMappings = config.GIDMappings
					}
				}
			}
		}
```

`CreateLibcontainerConfig` 在存在私有 `NEWNET` 时自动加入 `loopback` 网络配置；存在 `NEWUSER` 时调用 `setupUserNamespace`，并对未显式给出 `uidMappings`/`gidMappings` 的 idmap/ridmap 挂载做处理：若容器是加入已有 userns 路径，则把该路径写入 `m.IDMapping.UserNSPath`；否则继承容器的 UID/GID 映射。这使挂载映射与容器身份边界保持一致。

### 20. 挂载转换：绑定源相对路径与空字节拒绝

原文件 `libcontainer/specconv/spec_linux.go` L641-678：
```go
func createLibcontainerMount(cwd string, m specs.Mount) (*configs.Mount, error) {
	mnt := parseMountOptions(m.Options)

	mnt.Destination = m.Destination
	mnt.Source = m.Source
	mnt.Device = m.Type
	if mnt.Flags&unix.MS_BIND != 0 {
		// Any "type" the user specified is meaningless (and ignored) for
		// bind-mounts -- so we set it to "bind" because rootfs_linux.go
		// (incorrectly) relies on this for some checks.
		mnt.Device = "bind"
		if !filepath.IsAbs(mnt.Source) {
			mnt.Source = filepath.Join(cwd, m.Source)
		}
	}

	if m.UIDMappings != nil || m.GIDMappings != nil {
		if mnt.IDMapping == nil {
			// Neither "idmap" nor "ridmap" were specified.
			mnt.IDMapping = new(configs.MountIDMapping)
		}
		mnt.IDMapping.UIDMappings = toConfigIDMap(m.UIDMappings)
		mnt.IDMapping.GIDMappings = toConfigIDMap(m.GIDMappings)
	}

	// None of the mount arguments can contain a null byte. Normally such
	// strings would either cause some other failure or would just be truncated
	// when we hit the null byte, but because we serialise these strings as
	// netlink messages (which don't have special null-byte handling) we need
	// to block this as early as possible.
	if strings.IndexByte(mnt.Source, 0) >= 0 ||
		strings.IndexByte(mnt.Destination, 0) >= 0 ||
		strings.IndexByte(mnt.Device, 0) >= 0 {
		return nil, errors.New("mount field contains null byte")
	}

	return mnt, nil
}
```

`createLibcontainerMount` 解析挂载选项，并对绑定挂载把非绝对源路径相对 bundle 当前目录拼接；若 OCI 挂载显式带 uid/gid 映射则转换成 `MountIDMapping`。函数最后检查源、目标与设备类型字段是否含 NUL 字节并报错，原因是这些字符串会被序列化进 netlink 消息，netlink 不对 NUL 做特殊处理，提前拒绝可避免截断或语义歧义。

### 21. cgroup 路径词法清理与 systemd 三元组解析

原文件 `libcontainer/specconv/spec_linux.go` L772-824：
```go
func CreateCgroupConfig(opts *CreateOpts, defaultDevs []*devices.Device) (*cgroups.Cgroup, error) {
	var (
		myCgroupPath string

		spec             = opts.Spec
		useSystemdCgroup = opts.UseSystemdCgroup
		name             = opts.CgroupName
	)

	c := &cgroups.Cgroup{
		Systemd:   useSystemdCgroup,
		Rootless:  opts.RootlessCgroups,
		Resources: &cgroups.Resources{},
	}

	if useSystemdCgroup {
		sp, err := initSystemdProps(spec)
		if err != nil {
			return nil, err
		}
		c.SystemdProps = sp
	}

	if spec.Linux != nil && spec.Linux.CgroupsPath != "" {
		if useSystemdCgroup {
			myCgroupPath = spec.Linux.CgroupsPath
		} else {
			myCgroupPath = pathrs.LexicallyCleanPath(spec.Linux.CgroupsPath)
		}
	}

	if useSystemdCgroup {
		if myCgroupPath == "" {
			// Default for c.Parent is set by systemd cgroup drivers.
			c.ScopePrefix = "runc"
			c.Name = name
		} else {
			// Parse the path from expected "slice:prefix:name"
			// for e.g. "system.slice:docker:1234"
			parts := strings.Split(myCgroupPath, ":")
			if len(parts) != 3 {
				return nil, fmt.Errorf("expected cgroupsPath to be of format \"slice:prefix:name\" for systemd cgroups, got %q instead", myCgroupPath)
			}
			c.Parent = parts[0]
			c.ScopePrefix = parts[1]
			c.Name = parts[2]
		}
	} else {
		if myCgroupPath == "" {
			c.Name = name
		}
		c.Path = myCgroupPath
	}
```

`CreateCgroupConfig` 在 cgroupfs 模式下用 `pathrs.LexicallyCleanPath` 清理 `cgroupsPath`；在 systemd 模式下将其解释为 `slice:prefix:name` 三元组，缺失时默认 `ScopePrefix=runc` 并以容器名作为 scope 名。空路径情况下 cgroupfs 模式只设置名称并由后续逻辑处理父路径。该处决定 cgroup 目录布局与 systemd 单元命名。

### 22. 按路径加入 userns 时缓存当前映射

原文件 `libcontainer/specconv/spec_linux.go` L1074-1088：
```go
func setupUserNamespace(spec *specs.Spec, config *configs.Config) error {
	if spec.Linux != nil {
		config.UIDMappings = toConfigIDMap(spec.Linux.UIDMappings)
		config.GIDMappings = toConfigIDMap(spec.Linux.GIDMappings)
	}
	if path := config.Namespaces.PathOf(configs.NEWUSER); path != "" {
		// Cache the current userns mappings in our configuration, so that we
		// can calculate uid and gid mappings within runc. These mappings are
		// never used for configuring the container if the path is set.
		uidMap, gidMap, err := userns.GetUserNamespaceMappings(path)
		if err != nil {
			return fmt.Errorf("failed to cache mappings for userns: %w", err)
		}
		// We cannot allow uid or gid mappings to be set if we are also asked
		// to join a userns.
```

`setupUserNamespace` 先把 OCI 映射复制到配置；如果指定了要加入的 userns 路径，就调用 `userns.GetUserNamespaceMappings` 读取该命名空间的当前 uid_map 与 gid_map 并缓存。注释强调这些缓存只用于在 runc 内计算宿主 ID，若路径存在则不应用于配置容器本身。读取失败直接终止配置转换。

### 23. userns 路径与显式映射并存时的兼容判断

原文件 `libcontainer/specconv/spec_linux.go` L1091-1126：
```go
			// path and the mappings of the namespace in the same config.json.
			// Such a configuration is technically not valid, but we used to
			// require mappings be specified, and thus users worked around our
			// bug -- so we can't regress it at the moment. But we also don't
			// want to produce broken behaviour if the mapping doesn't match
			// the userns. So (for now) we output a warning if the actual
			// userns mappings match the configuration, otherwise we return an
			// error.
			if !userns.IsSameMapping(uidMap, config.UIDMappings) ||
				!userns.IsSameMapping(gidMap, config.GIDMappings) {
				return errors.New("user namespaces enabled, but both namespace path and non-matching mapping specified -- you may only provide one")
			}
			logrus.Warnf("config.json has both a userns path to join and a matching userns mapping specified -- you may only provide one. Future versions of runc may return an error with this configuration, please report a bug on <https://github.com/opencontainers/runc> if you see this warning and cannot update your configuration.")
		}

		config.UIDMappings = uidMap
		config.GIDMappings = gidMap
		logrus.WithFields(logrus.Fields{
			"uid_map": uidMap,
			"gid_map": gidMap,
		}).Debugf("config uses path-based userns configuration -- current uid and gid mappings cached")
	}
	rootUID, err := config.HostRootUID()
	if err != nil {
		return err
	}
	rootGID, err := config.HostRootGID()
	if err != nil {
		return err
	}
	for _, node := range config.Devices {
		node.Uid = uint32(rootUID)
		node.Gid = uint32(rootGID)
	}
	return nil
}
```

对同时给出 userns 路径与映射的配置，代码用 `IsSameMapping` 做严格顺序比较：映射不一致则报错，一致则只记录警告并向后兼容，因为历史上曾要求必须填写映射。随后无论是否按路径加入，都把设备节点的 uid/gid 设置为配置所解析出的宿主 root UID/GID。

### 24. seccomp 转换：默认标志、架构、动作与监听器字段

原文件 `libcontainer/specconv/spec_linux.go` L1188-1240：
```go
func SetupSeccomp(config *specs.LinuxSeccomp) (*configs.Seccomp, error) {
	if config == nil {
		return nil, nil
	}

	// No default action specified, no syscalls listed, assume seccomp disabled
	if config.DefaultAction == "" && len(config.Syscalls) == 0 {
		return nil, nil
	}

	newConfig := new(configs.Seccomp)
	newConfig.Syscalls = []*configs.Syscall{}

	// The list of flags defined in runtime-spec is a subset of the flags
	// in the seccomp() syscall.
	if config.Flags == nil {
		// No flags are set explicitly (not even the empty set);
		// set the default of specs.LinuxSeccompFlagSpecAllow,
		// if it is supported by the libseccomp and the kernel.
		if err := seccomp.FlagSupported(specs.LinuxSeccompFlagSpecAllow); err == nil {
			newConfig.Flags = []specs.LinuxSeccompFlag{specs.LinuxSeccompFlagSpecAllow}
		}
	} else {
		// Fail early if some flags are unknown or unsupported.
		for _, flag := range config.Flags {
			if err := seccomp.FlagSupported(flag); err != nil {
				return nil, err
			}
			newConfig.Flags = append(newConfig.Flags, flag)
		}
	}

	if len(config.Architectures) > 0 {
		newConfig.Architectures = []string{}
		for _, arch := range config.Architectures {
			newArch, err := seccomp.ConvertStringToArch(string(arch))
			if err != nil {
				return nil, err
			}
			newConfig.Architectures = append(newConfig.Architectures, newArch)
		}
	}

	// Convert default action from string representation
	newDefaultAction, err := seccomp.ConvertStringToAction(string(config.DefaultAction))
	if err != nil {
		return nil, err
	}
	newConfig.DefaultAction = newDefaultAction
	newConfig.DefaultErrnoRet = config.DefaultErrnoRet

	newConfig.ListenerPath = config.ListenerPath
	newConfig.ListenerMetadata = config.ListenerMetadata
```

`SetupSeccomp` 在默认动作与系统调用列表都为空时视为未启用。`Flags` 为 nil 时在运行环境支持的前提下默认加入 `specAllow`，显式标志则逐项验证并保留；架构与动作字符串由 seccomp 包转换，`defaultErrnoRet`、`listenerPath` 与 `listenerMetadata` 直接传下去。该转换阶段就拒绝未知或不受支持的标志与架构。

### 25. 钩子转换与秒到纳秒超时设置

原文件 `libcontainer/specconv/spec_linux.go` L1279-1320：
```go
func createHooks(rspec *specs.Spec, config *configs.Config) {
	config.Hooks = configs.Hooks{}
	if rspec.Hooks != nil {
		for _, h := range rspec.Hooks.Prestart { //nolint:staticcheck // Ignore SA1019. Need to keep deprecated package for compatibility.
			cmd := createCommandHook(h)
			config.Hooks[configs.Prestart] = append(config.Hooks[configs.Prestart], configs.NewCommandHook(cmd))
		}
		for _, h := range rspec.Hooks.CreateRuntime {
			cmd := createCommandHook(h)
			config.Hooks[configs.CreateRuntime] = append(config.Hooks[configs.CreateRuntime], configs.NewCommandHook(cmd))
		}
		for _, h := range rspec.Hooks.CreateContainer {
			cmd := createCommandHook(h)
			config.Hooks[configs.CreateContainer] = append(config.Hooks[configs.CreateContainer], configs.NewCommandHook(cmd))
		}
		for _, h := range rspec.Hooks.StartContainer {
			cmd := createCommandHook(h)
			config.Hooks[configs.StartContainer] = append(config.Hooks[configs.StartContainer], configs.NewCommandHook(cmd))
		}
		for _, h := range rspec.Hooks.Poststart {
			cmd := createCommandHook(h)
			config.Hooks[configs.Poststart] = append(config.Hooks[configs.Poststart], configs.NewCommandHook(cmd))
		}
		for _, h := range rspec.Hooks.Poststop {
			cmd := createCommandHook(h)
			config.Hooks[configs.Poststop] = append(config.Hooks[configs.Poststop], configs.NewCommandHook(cmd))
		}
	}
}

func createCommandHook(h specs.Hook) *configs.Command {
	cmd := &configs.Command{
		Path: h.Path,
		Args: h.Args,
		Env:  h.Env,
	}
	if h.Timeout != nil {
		d := time.Duration(*h.Timeout) * time.Second
		cmd.Timeout = &d
	}
	return cmd
}
```

`createHooks` 把 OCI 的六类钩子逐一转换：每一项包装成 `Command` 并加上 `CommandHook`，保留原始顺序；`Prestart` 虽已弃用仍被保留以兼容旧配置。`createCommandHook` 把 OCI 以秒为单位的超时转换为 `time.Duration`，未给出超时则保持 nil，由执行端决定是否无限等待。

## 五、命令入口与 exec 约束

### 26. 根命令、全局选项与子命令注册

原文件 `main.go` L88-160：
```go
func main() {
	app := &cli.Command{}
	app.Name = "runc"
	app.Version = strings.TrimSpace(version) + extraVersion
	app.Usage = usage
	// Disable comma as separator for slice flags.
	app.DisableSliceFlagSeparator = true

	cli.VersionPrinter = printVersion

	root := "/run/runc"
	xdgDirUsed := false
	xdgRuntimeDir := os.Getenv("XDG_RUNTIME_DIR")
	if xdgRuntimeDir != "" && shouldHonorXDGRuntimeDir() {
		root = xdgRuntimeDir + "/runc"
		xdgDirUsed = true
	}

	app.Flags = []cli.Flag{
		&cli.BoolFlag{
			Name:  "debug",
			Usage: "enable debug logging",
		},
		&cli.StringFlag{
			Name:  "log",
			Value: "",
			Usage: "set the log file to write runc logs to (default is '/dev/stderr')",
		},
		&cli.StringFlag{
			Name:  "log-format",
			Value: "text",
			Usage: "set the log format ('text' (default), or 'json')",
		},
		&cli.StringFlag{
			Name:  "root",
			Value: root,
			Usage: "root directory for storage of container state (this should be located in tmpfs)",
		},
		&cli.StringFlag{
			Name:  "cgroup-manager",
			Value: "cgroupfs",
			Usage: "cgroup manager to use ('cgroupfs' or 'systemd'); the latter expects cgroupsPath to be of form \"slice:prefix:name\" for e.g. \"system.slice:runc:434234\"",
		},
		&cli.BoolFlag{
			Name:  "systemd-cgroup",
			Usage: "same as --cgroup-manager=systemd (deprecated)",
		},
		&cli.StringFlag{
			Name:  "rootless",
			Value: "auto",
			Usage: "ignore cgroup permission errors ('true', 'false', or 'auto')",
		},
	}
	app.Commands = []*cli.Command{
		checkpointCommand,
		createCommand,
		deleteCommand,
		eventsCommand,
		execCommand,
		killCommand,
		listCommand,
		pauseCommand,
		psCommand,
		restoreCommand,
		resumeCommand,
		runCommand,
		specCommand,
		startCommand,
		stateCommand,
		updateCommand,
		featuresCommand,
	}
	app.Before = func(ctx context.Context, cmd *cli.Command) (context.Context, error) {
```

`main` 注册程序名、版本输出与全局选项：`--debug`、`--log`、`--log-format`（text 或 json）、`--root`、`--cgroup-manager`（cgroupfs 或 systemd）、已弃用的 `--systemd-cgroup` 与 `--rootless`。root 默认 `/run/runc`，满足条件且设置了 `XDG_RUNTIME_DIR` 时改用 `$XDG_RUNTIME_DIR/runc`。子命令表涵盖生命周期、检查点恢复、事件、信号、状态、更新与特性查询。

### 27. `create` 命令的选项与执行路径

原文件 `create.go` L11-75：
```go
var createCommand = &cli.Command{
	Name:  "create",
	Usage: "create a container",
	ArgsUsage: `<container-id>

Where "<container-id>" is your name for the instance of the container that you
are starting. The name you provide for the container instance must be unique on
your host.`,
	Description: `The create command creates an instance of a container for a bundle. The bundle
is a directory with a specification file named "` + specConfig + `" and a root
filesystem.

The specification file includes an args parameter. The args parameter is used
to specify command(s) that get run when the container is started. To change the
command(s) that get executed on start, edit the args parameter of the spec. See
"runc spec --help" for more explanation.`,
	// Disable comma as separator for slice flags.
	DisableSliceFlagSeparator: true,
	Flags: []cli.Flag{
		&cli.StringFlag{
			Name:    "bundle",
			Aliases: []string{"b"},
			Value:   "",
			Usage:   `path to the root of the bundle directory, defaults to the current directory`,
		},
		&cli.StringFlag{
			Name:  "console-socket",
			Value: "",
			Usage: "path to an AF_UNIX socket which will receive a file descriptor referencing the master end of the console's pseudoterminal",
		},
		&cli.StringFlag{
			Name:  "pidfd-socket",
			Usage: "path to an AF_UNIX socket which will receive a file descriptor referencing the init process",
		},
		&cli.StringFlag{
			Name:  "pid-file",
			Value: "",
			Usage: "specify the file to write the process id to",
		},
		&cli.BoolFlag{
			Name:  "no-pivot",
			Usage: "do not use pivot root to jail process inside rootfs.  This should be used whenever the rootfs is on top of a ramdisk",
		},
		&cli.BoolFlag{
			Name:  "no-new-keyring",
			Usage: "do not create a new session keyring for the container.  This will cause the container to inherit the calling processes session key",
		},
		&cli.IntFlag{
			Name:  "preserve-fds",
			Usage: "Pass N additional file descriptors to the container (stdio + $LISTEN_FDS + N in total)",
		},
	},
	Action: func(_ context.Context, cmd *cli.Command) error {
		if err := checkArgs(cmd, 1, exactArgs); err != nil {
			return err
		}
		status, err := startContainer(cmd, CT_ACT_CREATE, nil)
		if err == nil {
			// exit with the container's exit status so any external supervisor
			// is notified of the exit with the correct exit status.
			os.Exit(status)
		}
		return fmt.Errorf("runc create failed: %w", err)
	},
}
```

`create` 接受容器 ID 与 bundle、`console-socket`、`pidfd-socket`、`pid-file`、`no-pivot`、`no-new-keyring`、`preserve-fds` 等选项。Action 校验参数个数后调用 `startContainer(cmd, CT_ACT_CREATE, nil)`；成功时以容器退出状态退出，让外部监督进程获得正确状态，失败则包装为 `runc create failed` 返回。`startContainer` 本身位于未归档的 `utils.go`。

### 28. `exec` 拒绝停止或暂停容器并构造 runner

原文件 `exec.go` L168-207：
```go
func execProcess(cmd *cli.Command) (int, error) {
	container, err := getContainer(cmd)
	if err != nil {
		return -1, err
	}
	status, err := container.Status()
	if err != nil {
		return -1, err
	}
	if status == libcontainer.Stopped {
		return -1, errors.New("cannot exec in a stopped container")
	}
	if status == libcontainer.Paused && !cmd.Bool("ignore-paused") {
		return -1, errors.New("cannot exec in a paused container (use --ignore-paused to override)")
	}
	p, err := getProcess(cmd, container)
	if err != nil {
		return -1, err
	}

	cgPaths, err := getSubCgroupPaths(cmd.StringSlice("cgroup"))
	if err != nil {
		return -1, err
	}

	r := &runner{
		enableSubreaper: false,
		shouldDestroy:   false,
		container:       container,
		consoleSocket:   cmd.String("console-socket"),
		pidfdSocket:     cmd.String("pidfd-socket"),
		detach:          cmd.Bool("detach"),
		pidFile:         cmd.String("pid-file"),
		action:          CT_ACT_RUN,
		init:            false,
		preserveFDs:     cmd.Int("preserve-fds"),
		subCgroupPaths:  cgPaths,
	}
	return r.run(p)
}
```

`execProcess` 先加载容器并读取状态：处于 `Stopped` 直接报错，处于 `Paused` 且未给 `--ignore-paused` 也报错。随后从 `--process` 配置或参数构造进程，再校验 `--cgroup` 子路径并组装 `runner`：不启用 subreaper、不销毁容器、动作设为 `CT_ACT_RUN`、`init=false`，同时传入 console/pidfd socket、detach、pid-file、`preserve-fds` 与子 cgroup 路径。
