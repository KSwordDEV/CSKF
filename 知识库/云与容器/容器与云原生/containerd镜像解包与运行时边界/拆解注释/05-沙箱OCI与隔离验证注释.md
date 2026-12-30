# containerd 沙箱、OCI 隔离与镜像验证注释

本篇围绕 containerd 标签 `v2.4.4` 固定提交中的沙箱控制器与 ttrpc/grpc 桥、OCI 规格生成与选项、Linux 设备与默认挂载、seccomp 支持探测、AppArmor 支持探测、能力位图解析、命名空间上下文、用户命名空间与 `unshare` 辅助、镜像验证器接口与目录实现，以及安全与用户命名空间文档，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 containerd、runc、seccomp/AppArmor 工具、镜像验证器或任何依赖，未创建沙箱、容器、用户命名空间或验证器进程；全部机制判断未执行、未实测。行号均相对 `上游原文/containerd-v2.4.4/`。本篇节选 18 处。

## 一、沙箱控制器、桥接与 OCI 规格选项

### 1. 沙箱创建选项与 WithRootFS/WithOptions/WithNetNSPath/WithAnnotations

原文件 `core/sandbox/controller.go` L30-78：
```go
type CreateOptions struct {
	Rootfs []mount.Mount
	// Options are used to pass arbitrary options to the shim when creating a new sandbox.
	// CRI will use this to pass PodSandboxConfig.
	// Don't confuse this with Runtime options, which are passed at shim instance start
	// to setup global shim configuration.
	Options     typeurl.Any
	NetNSPath   string
	Annotations map[string]string
}

type CreateOpt func(*CreateOptions) error

// WithRootFS is used to create a sandbox with the provided rootfs mount
func WithRootFS(m []mount.Mount) CreateOpt {
	return func(co *CreateOptions) error {
		co.Rootfs = m
		return nil
	}
}

// WithOptions allows passing arbitrary options when creating a new sandbox.
func WithOptions(options any) CreateOpt {
	return func(co *CreateOptions) error {
		var err error
		co.Options, err = typeurl.MarshalAny(options)
		if err != nil {
			return fmt.Errorf("failed to marshal sandbox options: %w", err)
		}

		return nil
	}
}

// WithNetNSPath used to assign network namespace path of a sandbox.
func WithNetNSPath(netNSPath string) CreateOpt {
	return func(co *CreateOptions) error {
		co.NetNSPath = netNSPath
		return nil
	}
}

// WithAnnotations sets the provided annotations for sandbox creation.
func WithAnnotations(annotations map[string]string) CreateOpt {
	return func(co *CreateOptions) error {
		co.Annotations = annotations
		return nil
	}
}
```

`CreateOptions` 包含 `Rootfs` 挂载列表、传给 shim 的任意 `Options`（注释说明 CRI 用它传 `PodSandboxConfig`，并提醒不要与 shim 实例启动时的 Runtime 选项混淆）、`NetNSPath` 与 `Annotations`。四个选项函数分别设置根文件系统、把任意对象序列化为 `typeurl.Any`、设置网络命名空间路径与注解。该段说明沙箱创建请求如何把根文件系统与任意选项打包传给下层 shim，具体语义由沙箱实现解释，接口本身不做字段校验。

### 2. NewClient 的 ttrpc/grpc 适配与 grpcBridge 方法转发

原文件 `core/sandbox/bridge.go` L30-85：
```go
func NewClient(client any) (api.TTRPCSandboxService, error) {
	switch c := client.(type) {
	case *ttrpc.Client:
		return api.NewTTRPCSandboxClient(c), nil
	case grpc.ClientConnInterface:
		return &grpcBridge{api.NewSandboxClient(c)}, nil
	default:
		return nil, fmt.Errorf("unsupported client type %T", client)
	}
}

type grpcBridge struct {
	client api.SandboxClient
}

var _ api.TTRPCSandboxService = (*grpcBridge)(nil)

func (g *grpcBridge) CreateSandbox(ctx context.Context, request *api.CreateSandboxRequest) (*api.CreateSandboxResponse, error) {
	return g.client.CreateSandbox(ctx, request)
}

func (g *grpcBridge) StartSandbox(ctx context.Context, request *api.StartSandboxRequest) (*api.StartSandboxResponse, error) {
	return g.client.StartSandbox(ctx, request)
}

func (g *grpcBridge) Platform(ctx context.Context, request *api.PlatformRequest) (*api.PlatformResponse, error) {
	return g.client.Platform(ctx, request)
}

func (g *grpcBridge) StopSandbox(ctx context.Context, request *api.StopSandboxRequest) (*api.StopSandboxResponse, error) {
	return g.client.StopSandbox(ctx, request)
}

func (g *grpcBridge) WaitSandbox(ctx context.Context, request *api.WaitSandboxRequest) (*api.WaitSandboxResponse, error) {
	return g.client.WaitSandbox(ctx, request)
}

func (g *grpcBridge) SandboxStatus(ctx context.Context, request *api.SandboxStatusRequest) (*api.SandboxStatusResponse, error) {
	return g.client.SandboxStatus(ctx, request)
}

func (g *grpcBridge) PingSandbox(ctx context.Context, request *api.PingRequest) (*api.PingResponse, error) {
	return g.client.PingSandbox(ctx, request)
}

func (g *grpcBridge) ShutdownSandbox(ctx context.Context, request *api.ShutdownSandboxRequest) (*api.ShutdownSandboxResponse, error) {
	return g.client.ShutdownSandbox(ctx, request)
}

func (g *grpcBridge) SandboxMetrics(ctx context.Context, request *api.SandboxMetricsRequest) (*api.SandboxMetricsResponse, error) {
	return g.client.SandboxMetrics(ctx, request)
}

func (g *grpcBridge) UpdateSandbox(ctx context.Context, request *api.UpdateSandboxRequest) (*api.UpdateSandboxResponse, error) {
	return g.client.UpdateSandbox(ctx, request)
}
```

`NewClient` 接受 `*ttrpc.Client` 直接构造 ttrpc 沙箱客户端，接受 `grpc.ClientConnInterface` 则包装为 `grpcBridge`，其它类型返回不支持错误。`grpcBridge` 逐个把 `CreateSandbox`、`StartSandbox`、`Platform`、`StopSandbox`、`WaitSandbox`、`SandboxStatus`、`PingSandbox`、`ShutdownSandbox`、`SandboxMetrics` 与 `UpdateSandbox` 转发给内部 `api.SandboxClient`。该桥接说明沙箱控制器既可以用 ttrpc 也可以用 gRPC 与实现通信，检测时需区分两种协议与对应 socket/端口。

### 3. GenerateSpec 的平台分派与选项应用

原文件 `pkg/oci/spec.go` L73-118：
```go
// GenerateSpec will generate a default spec from the provided image
// for use as a containerd container
func GenerateSpec(ctx context.Context, client Client, c *containers.Container, opts ...SpecOpts) (*Spec, error) {
	return GenerateSpecWithPlatform(ctx, client, platforms.DefaultString(), c, opts...)
}

// GenerateSpecWithPlatform will generate a default spec from the provided image
// for use as a containerd container in the platform requested.
func GenerateSpecWithPlatform(ctx context.Context, client Client, platform string, c *containers.Container, opts ...SpecOpts) (*Spec, error) {
	var s Spec
	if err := generateDefaultSpecWithPlatform(ctx, platform, c.ID, &s); err != nil {
		return nil, err
	}

	return &s, ApplyOpts(ctx, client, c, &s, opts...)
}

func generateDefaultSpecWithPlatform(ctx context.Context, platform, id string, s *Spec) error {
	plat, err := platforms.Parse(platform)
	if err != nil {
		return err
	}

	switch plat.OS {
	case "windows":
		err = populateDefaultWindowsSpec(ctx, s, id)
	case "darwin":
		err = populateDefaultDarwinSpec(s)
	default:
		err = populateDefaultUnixSpec(ctx, s, id)
		if err == nil && runtime.GOOS == "windows" {
			// To run LCOW we have a Linux and Windows section. Add an empty one now.
			s.Windows = &specs.Windows{}
		}
	}

	return err
}

// ApplyOpts applies the options to the given spec, injecting data from the
// context, client and container instance.
func ApplyOpts(ctx context.Context, client Client, c *containers.Container, s *Spec, opts ...SpecOpts) error {
	for _, o := range opts {
		if err := o(ctx, client, c, s); err != nil {
			return err
		}
```

`GenerateSpec` 使用默认平台字符串调用 `GenerateSpecWithPlatform`；后者先生成空 `Spec`，调用 `generateDefaultSpecWithPlatform` 按平台 OS 分派：Windows 调 `populateDefaultWindowsSpec`，Darwin 调 `populateDefaultDarwinSpec`，其余调 `populateDefaultUnixSpec`（在 Windows 上运行 Linux 容器时还会补空 Windows 段），然后再逐个应用调用方传入的 `SpecOpts`。该流程说明默认规格由平台模板加选项链共同决定，选项顺序会影响最终字段。

### 4. WithRootFSReadonly 与 WithNoNewPrivileges

原文件 `pkg/oci/spec_opts.go` L500-513：
```go
func WithRootFSReadonly() SpecOpts {
	return func(_ context.Context, _ Client, _ *containers.Container, s *Spec) error {
		setRoot(s)
		s.Root.Readonly = true
		return nil
	}
}

// WithNoNewPrivileges sets no_new_privileges on the process for the container
func WithNoNewPrivileges(_ context.Context, _ Client, _ *containers.Container, s *Spec) error {
	setProcess(s)
	s.Process.NoNewPrivileges = true
	return nil
}
```

`WithRootFSReadonly` 确保 `Root` 存在后把 `Root.Readonly` 设为 true；`WithNoNewPrivileges` 确保 `Process` 存在后把 `Process.NoNewPrivileges` 设为 true。两者都只修改规格布尔字段，不检查内核是否支持或是否已有其它选项覆盖；最终是否生效取决于运行时（如 runc）对 `config.json` 字段的解释与权限条件。

### 5. WithUserNamespace 的命名空间去重与 UID/GID 映射追加

原文件 `pkg/oci/spec_opts.go` L550-569：
```go
func WithUserNamespace(uidMap, gidMap []specs.LinuxIDMapping) SpecOpts {
	return func(_ context.Context, _ Client, _ *containers.Container, s *Spec) error {
		var hasUserns bool
		setLinux(s)
		for _, ns := range s.Linux.Namespaces {
			if ns.Type == specs.UserNamespace {
				hasUserns = true
				break
			}
		}
		if !hasUserns {
			s.Linux.Namespaces = append(s.Linux.Namespaces, specs.LinuxNamespace{
				Type: specs.UserNamespace,
			})
		}
		s.Linux.UIDMappings = append(s.Linux.UIDMappings, uidMap...)
		s.Linux.GIDMappings = append(s.Linux.GIDMappings, gidMap...)
		return nil
	}
}
```

`WithUserNamespace` 先遍历 `Linux.Namespaces` 检查是否已有用户命名空间，没有则追加一个 `UserNamespace` 条目；随后把传入的 UID 映射与 GID 映射追加到 `Linux.UIDMappings` 与 `GIDMappings`。该函数不会校验映射区间是否有效、是否与已有映射重叠或是否包含 0；重复调用可能追加重复映射，实际校验需由后续运行时或镜像/沙箱逻辑完成。

## 二、Linux 设备、挂载、seccomp、AppArmor、能力与命名空间

### 6. WithHostDevices、WithDevices 与能力集合选项

原文件 `pkg/oci/spec_opts_linux.go` L27-77：
```go
// WithHostDevices adds all the hosts device nodes to the container's spec
func WithHostDevices(_ context.Context, _ Client, _ *containers.Container, s *Spec) error {
	setLinux(s)

	devs, err := HostDevices()
	if err != nil {
		return err
	}
	s.Linux.Devices = append(s.Linux.Devices, devs...)
	return nil
}

// WithDevices recursively adds devices from the passed in path and associated cgroup rules for that device.
// If devicePath is a dir it traverses the dir to add all devices in that dir.
// If devicePath is not a dir, it attempts to add the single device.
// If containerPath is not set then the device path is used for the container path.
func WithDevices(devicePath, containerPath, permissions string) SpecOpts {
	return func(_ context.Context, _ Client, _ *containers.Container, s *Spec) error {
		devs, err := getDevices(devicePath, containerPath)
		if err != nil {
			return err
		}
		for i := range devs {
			s.Linux.Devices = append(s.Linux.Devices, devs[i])
			s.Linux.Resources.Devices = append(s.Linux.Resources.Devices, specs.LinuxDeviceCgroup{
				Allow:  true,
				Type:   devs[i].Type,
				Major:  &devs[i].Major,
				Minor:  &devs[i].Minor,
				Access: permissions,
			})
		}
		return nil
	}
}

// WithAllCurrentCapabilities propagates the effective capabilities of the caller process to the container process.
// The capability set may differ from [WithAllKnownCapabilities] when running in a container.
func WithAllCurrentCapabilities(ctx context.Context, client Client, c *containers.Container, s *Spec) error {
	caps, err := cap.Current()
	if err != nil {
		return err
	}
	return WithCapabilities(caps)(ctx, client, c, s)
}

// WithAllKnownCapabilities sets all the known linux capabilities for the container process.
func WithAllKnownCapabilities(ctx context.Context, client Client, c *containers.Container, s *Spec) error {
	return WithCapabilities(cap.Known())(ctx, client, c, s)
}

```

`WithHostDevices` 读取宿主设备列表并追加到 `Linux.Devices`；`WithDevices` 从指定设备路径读取设备（目录则递归遍历），追加设备项并为每个设备添加 `Allow: true` 的设备 cgroup 规则，权限字符串来自参数；`WithAllCurrentCapabilities` 读取调用进程当前有效能力并交给 `WithCapabilities`，`WithAllKnownCapabilities` 则传入 `cap.Known()` 的全部已知能力。这些选项直接扩大容器可见设备与能力范围，是否允许使用由调用方与上层策略决定。

### 7. defaultMounts 的 /proc、/dev、/dev/pts、/dev/shm、/dev/mqueue、/sys、/run

原文件 `pkg/oci/mounts.go` L25-70：
```go
func defaultMounts() []specs.Mount {
	return []specs.Mount{
		{
			Destination: "/proc",
			Type:        "proc",
			Source:      "proc",
			Options:     []string{"nosuid", "noexec", "nodev"},
		},
		{
			Destination: "/dev",
			Type:        "tmpfs",
			Source:      "tmpfs",
			Options:     []string{"nosuid", "strictatime", "mode=755", "size=65536k"},
		},
		{
			Destination: "/dev/pts",
			Type:        "devpts",
			Source:      "devpts",
			Options:     []string{"nosuid", "noexec", "newinstance", "ptmxmode=0666", "mode=0620", "gid=5"},
		},
		{
			Destination: "/dev/shm",
			Type:        "tmpfs",
			Source:      "shm",
			Options:     []string{"nosuid", "noexec", "nodev", "mode=1777", "size=65536k"},
		},
		{
			Destination: "/dev/mqueue",
			Type:        "mqueue",
			Source:      "mqueue",
			Options:     []string{"nosuid", "noexec", "nodev"},
		},
		{
			Destination: "/sys",
			Type:        "sysfs",
			Source:      "sysfs",
			Options:     []string{"nosuid", "noexec", "nodev", "ro"},
		},
		{
			Destination: "/run",
			Type:        "tmpfs",
			Source:      "tmpfs",
			Options:     []string{"nosuid", "strictatime", "mode=755", "size=65536k"},
		},
	}
}
```

`defaultMounts` 返回默认挂载表：`/proc` 为 proc 并带 `nosuid,noexec,nodev`；`/dev` 为 tmpfs（`nosuid,strictatime,mode=755,size=65536k`）；`/dev/pts` 为 devpts（`nosuid,noexec,newinstance,ptmxmode=0666,mode=0620,gid=5`）；`/dev/shm` 为 tmpfs（`nosuid,noexec,nodev,mode=1777,size=65536k`）；`/dev/mqueue` 为 mqueue；`/sys` 为 sysfs（`nosuid,noexec,nodev,ro`）；`/run` 为 tmpfs（`nosuid,strictatime,mode=755,size=65536k`）。这些默认选项是 OCI 规格的基线，可被后续选项覆盖或追加。

### 8. seccomp isEnabled 通过 PR_SET_SECCOMP 返回值判断支持

原文件 `pkg/seccomp/seccomp_linux.go` L46-78：
```go
// isEnabled returns whether the kernel has been configured to support seccomp
// (including the check for CONFIG_SECCOMP_FILTER kernel option).
func isEnabled() bool {
	// Excerpts from prctl(2), section ERRORS:
	//
	// EACCES
	//      option is PR_SET_SECCOMP and arg2 is SECCOMP_MODE_FILTER, but
	//      the process does not have the CAP_SYS_ADMIN capability or has
	//      not set the no_new_privs attribute <...>.
	// <...>
	// EFAULT
	//      option is PR_SET_SECCOMP, arg2 is SECCOMP_MODE_FILTER, the
	//      system was built with CONFIG_SECCOMP_FILTER, and arg3 is an
	//      invalid address.
	// <...>
	// EINVAL
	//      option is PR_SET_SECCOMP or PR_GET_SECCOMP, and the kernel
	//      was not configured with CONFIG_SECCOMP.
	//
	// EINVAL
	//      option is PR_SET_SECCOMP, arg2 is SECCOMP_MODE_FILTER,
	//      and the kernel was not configured with CONFIG_SECCOMP_FILTER.
	// <end of quote>
	//
	// Meaning, in case these kernel options are set (this is what we check
	// for here), we will get some other error (most probably EACCES or
	// EFAULT). IOW, EINVAL means "seccomp not supported", any other error
	// means it is supported.

	enabledOnce.Do(func() {
		enabled = unix.Prctl(unix.PR_SET_SECCOMP, unix.SECCOMP_MODE_FILTER, 0, 0, 0) != unix.EINVAL
	})

```

`isEnabled` 的注释引用 `prctl(2)` 错误说明：`EACCES` 表示缺少 `CAP_SYS_ADMIN` 或未设置 `no_new_privs`，`EFAULT` 表示地址非法，`EINVAL` 表示内核未配置 `CONFIG_SECCOMP` 或 `CONFIG_SECCOMP_FILTER`。代码据此在 `enabledOnce` 中调用 `Prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, 0, 0, 0)`，只要返回值不是 `EINVAL` 就认为支持。也就是说该探测把 `EINVAL` 解释为不支持、其它任何错误解释为支持，并不真正安装过滤器；真正的过滤器安装由后续运行时完成。

### 9. AppArmor hostSupports 的路径、环境与启用参数检查

原文件 `pkg/apparmor/apparmor_linux.go` L29-45：
```go
// hostSupports returns true if apparmor is enabled for the host, if
// apparmor_parser is enabled, and if we are not running docker-in-docker.
//
// This is derived from libcontainer/apparmor.IsEnabled(), with the addition
// of checks for apparmor_parser to be present and docker-in-docker.
func hostSupports() bool {
	checkAppArmor.Do(func() {
		// see https://github.com/opencontainers/runc/blob/0d49470392206f40eaab3b2190a57fe7bb3df458/libcontainer/apparmor/apparmor_linux.go
		if _, err := os.Stat("/sys/kernel/security/apparmor"); err == nil && os.Getenv("container") == "" {
			if _, err = os.Stat("/sbin/apparmor_parser"); err == nil {
				buf, err := os.ReadFile("/sys/module/apparmor/parameters/enabled")
				appArmorSupported = err == nil && len(buf) > 1 && buf[0] == 'Y'
			}
		}
	})
	return appArmorSupported
}
```

`hostSupports` 用 `sync.Once` 缓存结果：要求 `/sys/kernel/security/apparmor` 存在、环境变量 `container` 为空、`/sbin/apparmor_parser` 存在，且 `/sys/module/apparmor/parameters/enabled` 可读且首字节为 `Y`、长度大于 1。注释说明该判断参考 libcontainer 并额外检查解析器与 docker-in-docker 场景。由于 `container` 环境变量非空时直接不启用，宿主机上容器化运行 containerd 的环境中 AppArmor 配置可能被判定为不支持。

### 10. FromNumber 与 FromBitmap 的 64 位能力位解析

原文件 `pkg/cap/cap_linux.go` L32-58：
```go
// FromNumber returns an empty string for unknown cap number.
func FromNumber(num int) string {
	if num < 0 || num > len(capsLatest)-1 {
		return ""
	}
	return capsLatest[num]
}

// FromBitmap parses an uint64 bitmap into string slice like
// []{"CAP_SYS_ADMIN", ...}.
//
// Unknown cap numbers are returned as []int.
func FromBitmap(v uint64) ([]string, []int) {
	var (
		res     []string
		unknown []int
	)
	for i := 0; i <= 63; i++ {
		if b := (v >> i) & 0x1; b == 0x1 {
			if s := FromNumber(i); s != "" {
				res = append(res, s)
			} else {
				unknown = append(unknown, i)
			}
		}
	}
	return res, unknown
```

`FromNumber` 对负数或超过最新能力表长度的编号返回空字符串；`FromBitmap` 遍历 0 到 63 位，逐位检查 `uint64` 位图，若该位为 1 则把编号转为能力名加入结果，未知编号加入 `unknown` 切片。该段只做位图到名称的转换，不判断能力是否在宿主支持、也不处理大于 63 位的能力或内核新增能力；编号边界与未知项由返回值显式分开。

### 11. ParseProcPIDStatus 解析 /proc 的五个能力字段

原文件 `pkg/cap/cap_linux.go` L78-110：
```go
func ParseProcPIDStatus(r io.Reader) (map[Type]uint64, error) {
	res := make(map[Type]uint64)
	scanner := bufio.NewScanner(r)
	for scanner.Scan() {
		line := scanner.Text()
		k, v, ok := strings.Cut(line, ":")
		if !ok {
			continue
		}
		k = strings.TrimSpace(k)
		switch k {
		case "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb":
			ui64, err := strconv.ParseUint(strings.TrimSpace(v), 16, 64)
			if err != nil {
				return nil, fmt.Errorf("failed to parse line %q", line)
			}
			switch k {
			case "CapInh":
				res[Inheritable] = ui64
			case "CapPrm":
				res[Permitted] = ui64
			case "CapEff":
				res[Effective] = ui64
			case "CapBnd":
				res[Bounding] = ui64
			case "CapAmb":
				res[Ambient] = ui64
			}
		}
	}
	if err := scanner.Err(); err != nil {
		return nil, err
	}
```

`ParseProcPIDStatus` 逐行扫描输入，以冒号分割键值并只处理 `CapInh`、`CapPrm`、`CapEff`、`CapBnd`、`CapAmb` 五项，按十六进制解析为 `uint64` 并映射到 `Inheritable`、`Permitted`、`Effective`、`Bounding`、`Ambient` 类型；解析失败返回带原始行的错误，扫描器错误也会返回。该函数是读取 `/proc/<pid>/status` 能力字段的静态实现，只做格式解析，不推断能力是否构成风险；它也是检测侧把能力位图转成能力名的参考路径。

### 12. WithNamespace 的 context 值与 gRPC/ttrpc 头双写

原文件 `pkg/namespaces/context.go` L29-43：
```go
	// NamespaceEnvVar is the environment variable key name
	NamespaceEnvVar = "CONTAINERD_NAMESPACE"
	// Default is the name of the default namespace
	Default = "default"
)

type namespaceKey struct{}

// WithNamespace sets a given namespace on the context
func WithNamespace(ctx context.Context, namespace string) context.Context {
	ctx = context.WithValue(ctx, namespaceKey{}, namespace) // set our key for namespace
	// also store on the grpc and ttrpc headers so it gets picked up by any clients that
	// are using this.
	return withTTRPCNamespaceHeader(withGRPCNamespaceHeader(ctx, namespace), namespace)
}
```

该段定义环境变量键 `CONTAINERD_NAMESPACE`、默认命名空间 `default` 与私有 context 键；`WithNamespace` 把命名空间写入 context 值，同时调用 `withGRPCNamespaceHeader` 与 `withTTRPCNamespaceHeader` 把它放入 gRPC 与 ttrpc 请求头，注释说明这样任何使用这些协议的客户端都能读到命名空间。这说明命名空间既用于本地上下文，也被放到跨进程请求头中，服务端需以请求头与上下文为准隔离租户；空值或非法命名空间的校验位于其它辅助函数。

### 13. UnshareAfterEnterUserns 的用户命名空间限制与 pidfd 清理

原文件 `pkg/sys/unshare_linux.go` L33-84：
```go
func UnshareAfterEnterUserns(uidMap, gidMap string, unshareFlags uintptr, f func(pid int) error) (retErr error) {
	if unshareFlags&syscall.CLONE_NEWUSER == syscall.CLONE_NEWUSER {
		return fmt.Errorf("unshare flags should not include user namespace")
	}

	if !SupportsPidFD() {
		return fmt.Errorf("kernel doesn't support pidfd")
	}

	uidMaps, err := parseIDMapping(uidMap)
	if err != nil {
		return err
	}

	gidMaps, err := parseIDMapping(gidMap)
	if err != nil {
		return err
	}

	targetUID := uidMaps[0].HostID
	pid, pidfd, err := startProcessWithUserNamespace(targetUID, unshareFlags, uidMaps, gidMaps)
	if err != nil {
		return err
	}

	defer unix.Close(pidfd)
	defer func() {
		derr := unix.PidfdSendSignal(pidfd, unix.SIGKILL, nil, 0)
		if derr != nil {
			if !errors.Is(derr, unix.ESRCH) {
				retErr = derr
			}
			return
		}
		pidfdWaitid(pidfd)
	}()

	if f != nil {
		if err := f(pid); err != nil {
			return err
		}
	}

	// Ensure the child process is still alive. If the err is ESRCH, we
	// should return error because the pid could be reused. It's safe to
	// return error and retry.
	if err := unix.PidfdSendSignal(pidfd, 0, nil, 0); err != nil {
		return fmt.Errorf("failed to ensure child process is alive: %w", err)
	}
	return nil
}

```

`UnshareAfterEnterUserns` 首先拒绝 `unshareFlags` 中包含 `CLONE_NEWUSER` 的调用，要求内核支持 pidfd，否则报错；随后解析 UID/GID 映射，取第一条映射的宿主 UID 作为目标 UID，调用 `startProcessWithUserNamespace` 启动子进程并取得 pid 与 pidfd。延迟清理会通过 `PidfdSendSignal` 发送 `SIGKILL` 并等待（忽略 `ESRCH`），执行回调后再用信号 0 检查子进程仍存活，以 `ESRCH` 视为失败并允许重试。该段说明子进程在独立用户命名空间启动后的生命周期由 pidfd 管理，失败清理使用强制终止。

## 三、镜像验证与安全文档契约

### 14. ImageVerifier 接口与 Judgement 结构

原文件 `pkg/imageverifier/image_verifier.go` L25-32：
```go
type ImageVerifier interface {
	VerifyImage(ctx context.Context, name string, desc ocispec.Descriptor) (*Judgement, error)
}

type Judgement struct {
	OK     bool
	Reason string
}
```

`ImageVerifier` 接口只有一个方法 `VerifyImage(ctx, name, desc)` 返回 `Judgement` 与错误；`Judgement` 只有 `OK` 布尔值与 `Reason` 字符串。接口极简，把镜像名称与描述符交给实现判断，具体验证策略、签名来源与失败处理由实现决定；调用方在拉取前按名称与摘要调用并据此阻断或放行，接口本身不规定超时、资源限制或审计日志。

### 15. bindir 验证器目录扫描、最大数量与退出码判定

原文件 `pkg/imageverifier/bindir/bindir.go` L38-111：
```go
const outputLimitBytes = 1 << 15 // 32 KiB

type Config struct {
	BinDir             string           `toml:"bin_dir"`
	MaxVerifiers       int              `toml:"max_verifiers"`
	PerVerifierTimeout tomlext.Duration `toml:"per_verifier_timeout"`
}

type ImageVerifier struct {
	config *Config
}

var _ imageverifier.ImageVerifier = (*ImageVerifier)(nil)

func NewImageVerifier(c *Config) *ImageVerifier {
	return &ImageVerifier{
		config: c,
	}
}

func (v *ImageVerifier) VerifyImage(ctx context.Context, name string, desc ocispec.Descriptor) (*imageverifier.Judgement, error) {
	// os.ReadDir sorts entries by name.
	entries, err := os.ReadDir(v.config.BinDir)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return &imageverifier.Judgement{
				OK:     true,
				Reason: fmt.Sprintf("image verifier directory %v does not exist", v.config.BinDir),
			}, nil
		}

		return nil, fmt.Errorf("failed to list directory contents: %w", err)
	}

	if len(entries) == 0 {
		return &imageverifier.Judgement{
			OK:     true,
			Reason: fmt.Sprintf("no image verifier binaries found in %v", v.config.BinDir),
		}, nil
	}

	reason := &strings.Builder{}
	for i, entry := range entries {
		if (i+1) > v.config.MaxVerifiers && v.config.MaxVerifiers >= 0 {
			log.G(ctx).Warnf("image verifiers are being skipped since directory %v has %v entries, more than configured max of %v verifiers", v.config.BinDir, len(entries), v.config.MaxVerifiers)
			break
		}

		bin := entry.Name()
		start := time.Now()
		exitCode, vr, err := v.runVerifier(ctx, bin, name, desc)
		runtime := time.Since(start)
		if err != nil {
			return nil, fmt.Errorf("failed to call verifier %v (runtime %v): %w", bin, runtime, err)
		}

		if exitCode != 0 {
			return &imageverifier.Judgement{
				OK:     false,
				Reason: fmt.Sprintf("verifier %v rejected image (exit code %v): %v", bin, exitCode, vr),
			}, nil
		}

		if i > 0 {
			reason.WriteString(", ")
		}
		reason.WriteString(bin + " => " + vr)
	}

	return &imageverifier.Judgement{
		OK:     true,
		Reason: reason.String(),
	}, nil
}
```

`Config` 定义 `bin_dir`、`max_verifiers` 与 `per_verifier_timeout`，输出上限常量为 32 KiB。`VerifyImage` 读取目录项（按名称排序）：目录不存在或为空时返回 `OK=true` 并给出原因，表示不阻止拉取；遍历时若超过 `max_verifiers` 且该值为非负则告警并停止调用后续验证器；每个验证器调用 `runVerifier` 得到退出码与输出，调用出错时返回错误并阻止拉取，退出码非 0 时返回 `OK=false` 与拒绝原因，退出码为 0 时把输出追加到理由字符串。该实现说明“目录缺失即放行”、数量上限与退出码语义，配置错误或验证器缺失会直接影响是否拦截。

### 16. OPERATOR_GUIDELINES 的权限、TLS、插件与出站控制

原文件 `docs/security/OPERATOR_GUIDELINES.md` L18-39：
```markdown
### 1.3. Permissions Constraints
*   **Socket Permissions:** containerd sets socket permissions to `0660` on startup. Restrict access to `containerd.sock` and `nri.sock` (usually at `/var/run/nri/nri.sock`) by assigning GID ownership to a system GID (like `kubelet` or a custom admin group) that has no unprivileged users. Allowing groups with unprivileged users to write to the socket is a major risk; socket access is equivalent to root and bypasses `sudo` auditing. Never mount these sockets inside unprivileged containers.
*   **Directory Permissions:** Enforce strict GID/UID boundaries on containerd's directories:
    *   **Daemon root (`/var/lib/containerd`):** `0700`.
    *   **Runtime state root (`/run/containerd`):** `0711`, and some subdirectories under it are also created `0711`. UID/GID-remapped (user-namespaced) workloads depend on this to traverse those paths, so do not set them to `0700`.
    *   **Sensitive per-plugin directories:** `0700`. This includes the CRI directory (`io.containerd.grpc.v1.cri`), which can contain pod volume contents.
*   **File Permissions:** Host binaries (`containerd`, `runc`, shims), systemd service files (like `containerd.service`), daemon environment files (like `/etc/default/containerd`), and `config.toml` must be owned by `root`. They should not be writable by unprivileged users (use `0640` or `0755` as appropriate) and must not have setuid or setgid flags.

### 1.4. Registry TLS
*   **HTTPS Enforcement:** Only connect to registries over HTTPS with verified certificates. Disable insecure HTTP registries in production.

### 1.5. Trusted Plugins
*   **Plugin Security Controls:** Plugins run inside containerd's Trusted Computing Base (TCB), so there is no security boundary between containerd and its plugins; a plugin runs with the same privileges as containerd itself. Vet NRI, CNI, and snapshotter plugins before deploying them, applying the same scrutiny you would to any code you run as root: obtain the plugin from a source you trust, review or audit its code where you can, and pin to a known version. Make sure only `root` can write to plugin binaries (e.g., `/opt/cni/bin/`) and configurations (e.g., `/etc/cni/net.d/`, `/etc/nri/`), so an attacker cannot replace a vetted plugin with a malicious one.

### 1.6. Debug & Metrics Endpoints
*   **Debug Endpoint:** containerd serves pprof on the debug endpoint when an address is configured (`[debug]` in `config.toml`); no address is set by default. pprof output includes heap dumps of daemon memory, which may contain registry credentials and other secrets, and profiling requests consume host CPU and memory. Restrict access as you would for `containerd.sock`: containerd sets file permissions to `0660` for a Unix domain socket address and applies the configured UID/GID, so assign GID ownership to a system GID with no unprivileged users. No permissions are enforced for a TCP socket address; never configure one.
*   **Metrics Endpoint:** containerd serves Prometheus metrics at `/v1/metrics` when an address is configured (`[metrics]` in `config.toml`); no address is set by default. The listener is TCP only, with no authentication or TLS, and the metrics describe the daemon and the containers it runs. Bind it to a loopback or management interface, never a public one.

### 1.7. Network Egress Controls
*   **Host Egress Controls:** containerd connects to the registry named in a requested image reference (and configured mirrors) and screens outbound HTTP destinations (see [Destination Policy](../destination-policy.md)). Operators should use orchestrator admission control to restrict which registries tenants may reference, and host or network egress policy to block unauthorized registries, sensitive internal services on public or same-class addresses, and direct references to internal or cloud metadata endpoints.
*   **Proxy Egress Policy:** When containerd reaches registries through an outbound proxy, the proxy opens the connection to the destination. Operators should enforce network egress policy on the proxy itself.
*   **Destination Policy Enforcement:** Keep `enforce_destination_policy` (and `enforce_local_pull_destination_policy` for local CRI pulls) enabled. When set to false, containerd logs any denials that would have occurred with enforcement turned on, but does not actually block any requests.
```

文档建议：socket 权限启动时设为 `0660`，并限制对 containerd socket 的访问；守护进程根目录 `/var/lib/containerd` 设为 `0700`，运行时状态根 `/run/containerd` 设为 `0711` 且部分子目录与敏感插件目录为 `0700`；宿主二进制、systemd 单元与服务文件应保持受控权限；注册表只经 HTTPS 并校验证书，禁用不安全配置；插件运行在 containerd 的 TCB 内没有隔离保证；调试与指标端点仅在配置地址时启用；出站方面强调主机出口控制、代理出口策略与目的策略执行（如 `enforce_destination_policy`）。这些是文档建议，具体默认值与实现开关需结合源码与配置。

### 17. 镜像验证器调用方契约

原文件 `docs/image-verification.md` L41-51：
```markdown
## Image Verifier Caller Contract

- If `bin_dir` does not exist or contains no files, the image verifier does not block image pulls.
- An image is pulled only if all verifiers that are called return an "ok" judgement (exit with status code 0). In other words, image pull judgements are combined with an `AND` operator.
- If any verifiers exceeds the `per_verifier_timeout` or fails to exec, the verification fails with an error and a `nil` judgement is returned.
- If `max_verifiers < 0`, there is no imposed limit on the number of image verifiers called.
- If `max_verifiers >= 0`, there is a limit imposed on the number of image verifiers called. The entries in `bin_dir` are lexicographically sorted by name, and the first `n = max_verifiers` of the verifiers will be called, and the rest will be skipped.
- There is no guarantee for the order of execution of verifier binaries.
- Standard error output of verifier binaries is logged at debug level by containerd, subject to truncation.
- Standard output of verifier binaries (the "reason" for the judgement) is subject to truncation.
- System resources used by verifier binaries are currently accounted for in and constrained by containerd's own cgroup, but this is subject to change.
```

调用方契约写明：`bin_dir` 不存在或目录为空时不阻止拉取；只有所有被调用的验证器都返回退出码 0 才拉取镜像；任一验证器超过 `per_verifier_timeout` 或执行失败都会使验证失败；`max_verifiers < 0` 表示不限制数量，非负时按目录顺序限制调用数量且超出后告警跳过；不保证验证器执行顺序；标准错误在 debug 级别记录并可能截断，标准输出的理由也可能截断；验证器占用的系统资源计入 containerd 自身资源。该契约与 `bindir` 源码共同界定了镜像验证的放行、失败与观测语义。

### 18. 用户命名空间、idmap 挂载与 slow_chown 错误文本

原文件 `docs/user-namespaces/README.md` L104-140：
````markdown
### containerd 2.0 and above

The storage and latency limitation from containerd 1.7 are not present in container 2.0 and above,
if you use the overlay snapshotter (this is used by default). It will not use more storage at all,
and there is no startup latency.

This is achieved by using the kernel feature idmap mounts with the container rootfs (the container
image). This allows an overlay file-system to expose the image with different UID/GID without copying
the files nor the inodes, just using a bind-mount.

Containerd by default will refuse to create a container with user namespaces, if overlayfs is the
snapshotter and the kernel running doesn't support idmap mounts for overlayfs.  This is to make sure
before falling back to the expensive chown (in terms of storage and pod startup latency), you
understand the implications and decide to opt-in. Please read the containerd 1.7 limitations for an
explanation of those.

If your kernel doesn't support idmap mounts for the overlayfs snapshotter, you will see an error
like:

```
failed to create containerd container: snapshotter "overlayfs" doesn't support idmap mounts on this host, configure `slow_chown` to allow a slower and expensive fallback
```

Linux supports idmap mounts on an overlayfs since version 5.19.

You can opt-in for the slow chown by adding the `slow_chown` field to your config in the overlayfs
snapshotter section, like this:

```
  [plugins."io.containerd.snapshotter.v1.overlayfs"]
    slow_chown = true
```

Note that only overlayfs users need to opt-in for the slow chown, as it as it is the only one that
containerd provides a better option (only the overlayfs snapshotter supports idmap mounts in
containerd). If you use another snapshotter, you will fall-back to the expensive chown without the
need to opt-in.
````

文档说明 containerd 2.0 及以上配合默认 overlay 快照器时，使用内核的 idmap 挂载把容器 rootfs 以不同 UID/GID 暴露，不再需要复制文件或 inode，因此没有 1.7 的存储与启动延迟限制。若内核不支持 overlayfs 的 idmap 挂载，containerd 默认拒绝创建用户命名空间容器，避免自动退回昂贵的 chown，并给出错误文本 `snapshotter "overlayfs" doesn't support idmap mounts on this host, ...`；需要显式在 overlayfs 插件配置中加入 `slow_chown = true` 才会退回慢速 chown。文档还说明 Linux 自 5.19 起支持 overlayfs 的 idmap 挂载，其它快照器会直接退回 chown。该段把错误文本、内核版本与配置开关关联起来，是 C8/C9 的观测依据。
