# containerd 挂载、环回设备与 runtime v2/shim 注释

本篇围绕 containerd 标签 `v2.4.4` 固定提交中的挂载结构、idmap overlay 准备、挂载选项解析、环回设备建立与清理、挂载管理器、runtime v2 bundle、shim 加载与引导、任务插件注册、shim 命令行参数、vsock 地址解析与 runc init 创建流程，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 containerd、containerd-shim-runc-v2、runc、mount/umount、losetup、Go 工具链或任何依赖，未创建任何挂载、环回设备、bundle 或 shim 进程；全部机制判断未执行、未实测。行号均相对 `上游原文/containerd-v2.4.4/`。本篇节选 16 处。

## 一、挂载结构、选项解析、环回设备与 idmap

### 1. Mount 结构的类型、源、目标与选项语义

原文件 `core/mount/mount.go` L35-53：
```go
type Mount struct {
	// Type specifies the host-specific of the mount.
	Type string
	// Source specifies where to mount from. Depending on the host system, this
	// can be a source path or device.
	Source string
	// Target specifies an optional subdirectory as a mountpoint. It assumes that
	// the subdirectory exists in a parent mount.
	Target string
	// Options contains zero or more fstab-style mount options. Typically,
	// these are platform specific.
	//
	// These options are formatted as required for passing to mount(8) or
	// the legacy mount(2) API after joining with ",", so some values may
	// have option-specific quoting or escaping applied. For example,
	// SELinux contexts (which can contain commas) are quoted, and
	// overlayfs uses backslash escaping on paths.
	Options []string
}
```

`Mount` 结构包含 `Type`（挂载类型）、`Source`（源路径或设备）、`Target`（可选子目录挂载点，要求父挂载中已存在）与 `Options`（fstab 风格选项切片）。注释说明选项会以逗号拼接后传给 `mount(8)` 或旧 `mount(2)` 接口，因此部分值可能带选项级引号或转义，例如含逗号的 SELinux 上下文和 overlayfs 中对路径的反斜杠转义。该定义说明挂载选项最终按平台语义拼接，调用方必须保证选项来自可信来源，代码本身不做语义白名单。

### 2. idmap overlay 的 lowerdir 准备与清理函数

原文件 `core/mount/mount_linux.go` L43-74：
```go
	pagesize              = 4096
	allowedHelperBinaries = []string{"mount.fuse", "mount.fuse3"}
)

func init() {
	pagesize = os.Getpagesize()
}

// prepareIDMappedOverlay is a helper function to obtain
// actual "lowerdir=..." mount options. It creates and
// applies id mapping for each lowerdir.
//
// It returns:
//  1. New options that include new "lowedir=..." mount option.
//  2. "Clean up" function -- it should be called only if no error is returned.
//  3. Error -- nil if everything's fine, otherwise an error.
func prepareIDMappedOverlay(usernsFd int, options []string) ([]string, func(), error) {
	lowerIdx, lowerDirs := findOverlayLowerdirs(options)
	if lowerIdx == -1 {
		return options, nil, fmt.Errorf("failed to parse overlay lowerdir's from given options")
	}

	tmpLowerdirs, idMapCleanUp, err := doPrepareIDMappedOverlay(tempMountLocation, lowerDirs, usernsFd)
	if err != nil {
		return options, idMapCleanUp, fmt.Errorf("failed to create idmapped mount: %w", err)
	}

	options = append(options[:lowerIdx], options[lowerIdx+1:]...)
	options = append(options, fmt.Sprintf("lowerdir=%s", strings.Join(tmpLowerdirs, ":")))

	return options, idMapCleanUp, nil
}
```

文件头部定义 `pagesize` 并在 `init` 中读取系统页大小，`allowedHelperBinaries` 只允许 `mount.fuse` 与 `mount.fuse3`。`prepareIDMappedOverlay` 从选项中找出 `lowerdir`，若找不到返回解析错误；随后调用 `doPrepareIDMappedOverlay` 为每个 lowerdir 建立 idmapped 挂载并返回清理函数，再把原 `lowerdir=` 项删除并在末尾追加新路径列表。该函数把用户命名空间 fd 与每个下层目录的 idmap 转换结合起来，清除函数只在没有错误时调用。

### 3. parseMountOptions 的标志表与内部选项拒绝

原文件 `core/mount/mount_linux.go` L337-368：
```go
func parseMountOptions(options []string) (opt mountOpt, err error) {
	loopOpt := "loop"
	flagsMap := map[string]struct {
		clear bool
		flag  int
	}{
		"async":         {true, unix.MS_SYNCHRONOUS},
		"atime":         {true, unix.MS_NOATIME},
		"bind":          {false, unix.MS_BIND},
		"defaults":      {false, 0},
		"dev":           {true, unix.MS_NODEV},
		"diratime":      {true, unix.MS_NODIRATIME},
		"dirsync":       {false, unix.MS_DIRSYNC},
		"exec":          {true, unix.MS_NOEXEC},
		"mand":          {false, unix.MS_MANDLOCK},
		"noatime":       {false, unix.MS_NOATIME},
		"nodev":         {false, unix.MS_NODEV},
		"nodiratime":    {false, unix.MS_NODIRATIME},
		"noexec":        {false, unix.MS_NOEXEC},
		"nomand":        {true, unix.MS_MANDLOCK},
		"norelatime":    {true, unix.MS_RELATIME},
		"nostrictatime": {true, unix.MS_STRICTATIME},
		"nosuid":        {false, unix.MS_NOSUID},
		"rbind":         {false, unix.MS_BIND | unix.MS_REC},
		"relatime":      {false, unix.MS_RELATIME},
		"remount":       {false, unix.MS_REMOUNT},
		"ro":            {false, unix.MS_RDONLY},
		"rw":            {true, unix.MS_RDONLY},
		"strictatime":   {false, unix.MS_STRICTATIME},
		"suid":          {true, unix.MS_NOSUID},
		"sync":          {false, unix.MS_SYNCHRONOUS},
	}
```

`parseMountOptions` 把常见选项映射为挂载标志：`bind`/`rbind` 设置 `MS_BIND`（递归时加 `MS_REC`），`ro`/`rw` 设置或清除 `MS_RDONLY`，`nosuid`/`suid`、`nodev`/`dev`、`noexec`/`exec`、`noatime`/`atime` 等以 `clear` 标记决定是置位还是清除，`remount`、`mand`/`nomand`、`sync`/`async` 等也在此表中。循环部分先检查以 `X-containerd.` 开头的内部选项，若到达该层说明挂载管理器未消费它，直接返回错误；表中不存在或标志为 0 的选项作为文件系统特定数据保留。该表决定选项到内核 flags 的映射与校验边界。

### 4. setupLoopDev 的 backing 文件、loop 设备与 ioctl 配置

原文件 `core/mount/losetup_linux.go` L67-115：
```go
func setupLoopDev(backingFile, loopDev string, param LoopParams) (_ *os.File, retErr error) {
	// 1. Open backing file and loop device
	flags := os.O_RDWR
	if param.Readonly {
		flags = os.O_RDONLY
	}

	back, err := os.OpenFile(backingFile, flags, 0)
	if err != nil {
		return nil, fmt.Errorf("could not open backing file: %s: %w", backingFile, err)
	}
	defer back.Close()

	loop, err := os.OpenFile(loopDev, flags, 0)
	if err != nil {
		return nil, fmt.Errorf("could not open loop device: %s: %w", loopDev, err)
	}
	defer func() {
		if retErr != nil {
			loop.Close()
		}
	}()

	fiveDotEight := kernel.KernelVersion{Kernel: 5, Major: 8}
	if ok, err := kernel.GreaterEqualThan(fiveDotEight); err == nil && ok {
		config := unix.LoopConfig{
			Fd: uint32(back.Fd()),
		}

		copy(config.Info.File_name[:], backingFile)
		if param.Readonly {
			config.Info.Flags |= unix.LO_FLAGS_READ_ONLY
		}

		if param.Autoclear {
			config.Info.Flags |= unix.LO_FLAGS_AUTOCLEAR
		}

		if param.Direct {
			config.Info.Flags |= unix.LO_FLAGS_DIRECT_IO
		}

		if err := unix.IoctlLoopConfigure(int(loop.Fd()), &config); err != nil {
			return nil, fmt.Errorf("failed to configure loop device: %s: %w", loopDev, err)
		}

		return loop, nil
	}

```

`setupLoopDev` 按只读参数选择 `O_RDONLY` 或 `O_RDWR` 打开 backing 文件与 loop 设备，失败时关闭已打开的描述符。内核不低于 5.8 时走新接口：构造 `unix.LoopConfig`，写入 backing 文件 fd 与文件名，根据 `Readonly`、`Autoclear`、`Direct` 分别设置 `LO_FLAGS_READ_ONLY`、`LO_FLAGS_AUTOCLEAR`、`LO_FLAGS_DIRECT_IO`，再调用 `unix.IoctlLoopConfigure` 一次性配置；失败返回错误。旧内核分支位于后续代码，本段展示新版内核上环回设备的配置项与错误文本。

### 5. loopbackHandler.Mount 建立 loop 设备并写符号链接

原文件 `core/mount/loopback_handler_linux.go` L46-66：
```go
	t := time.Now()
	loop, err := SetupLoop(m.Source, params)
	if err != nil {
		return ActiveMount{}, err
	}
	defer loop.Close()

	if err := os.Symlink(loop.Name(), mp); err != nil {
		return ActiveMount{}, err
	}

	if err := setLoopAutoclear(loop, false); err != nil {
		return ActiveMount{}, err
	}

	return ActiveMount{
		Mount:      m,
		MountedAt:  &t,
		MountPoint: mp,
	}, nil
}
```

该挂载处理器只处理 `Type == "loop"`，其它类型返回未实现。它记录当前时间，以 `Autoclear: true` 调用 `SetupLoop` 配置源文件，成功后延迟关闭描述符，并在挂载点路径创建指向 loop 设备路径的符号链接，随后把 loop 设备的 autoclear 取消，最后返回包含原始挂载、时间和挂载点的活动挂载记录。取消 autoclear 意味着设备生命周期需由后续卸载与清理逻辑负责，若清理失败可能留下 loop 设备或符号链接。

### 6. parseIDMapping 的三段式用户命名空间映射解析

原文件 `core/mount/mount_idmapped_linux.go` L29-63：
```go
func parseIDMapping(mapping string) (syscall.SysProcIDMap, error) {
	var retval syscall.SysProcIDMap

	parts := strings.Split(mapping, ":")
	if len(parts) != 3 {
		return retval, fmt.Errorf("user namespace mappings require the format `container-id:host-id:size`")
	}

	cID, err := strconv.Atoi(parts[0])
	if err != nil {
		return retval, fmt.Errorf("invalid container id for user namespace remapping, %w", err)
	}

	hID, err := strconv.Atoi(parts[1])
	if err != nil {
		return retval, fmt.Errorf("invalid host id for user namespace remapping, %w", err)
	}

	size, err := strconv.Atoi(parts[2])
	if err != nil {
		return retval, fmt.Errorf("invalid size for user namespace remapping, %w", err)
	}

	if cID < 0 || hID < 0 || size < 0 {
		return retval, fmt.Errorf("invalid mapping %s, all IDs and size must be positive integers", mapping)
	}

	retval = syscall.SysProcIDMap{
		ContainerID: cID,
		HostID:      hID,
		Size:        size,
	}

	return retval, nil
}
```

`parseIDMapping` 按冒号拆分映射字符串并要求恰为三段，分别解析容器 ID、宿主 ID 与大小；任一段非整数或出现负值时返回错误，否则构造 `syscall.SysProcIDMap` 返回。该函数只做整数解析与非负校验，不检查容器 ID 与宿主 ID 是否与调用进程权限匹配、大小是否溢出或映射区间是否重叠，这些约束属于后续创建用户命名空间与写映射文件的调用方。

### 7. 挂载管理器 Activate 的命名空间与名称串行化

原文件 `core/mount/manager/manager.go` L132-160：
```go
func (mm *mountManager) Activate(ctx context.Context, name string, mounts []mount.Mount, opts ...mount.ActivateOpt) (info mount.ActivationInfo, retErr error) {
	namespace, err := namespaces.NamespaceRequired(ctx)
	if err != nil {
		return mount.ActivationInfo{}, err
	}

	// Serialize concurrent activations of the same name to prevent a
	// racing Activate from misidentifying an in-progress activation as
	// a stale record and destroying it.
	if err := mm.activate.Lock(ctx, name); err != nil {
		return mount.ActivationInfo{}, err
	}
	defer mm.activate.Unlock(name)

	log.G(ctx).WithField("name", name).WithField("mounts", mounts).Debugf("activating mount")

	lid, leased := leases.FromContext(ctx)

	var config mount.ActivateOptions
	for _, opt := range opts {
		opt(&config)
	}

	transforms := map[string]mount.Transformer{
		"format": mountFormatter{},
		"mkfs": &mkfs{
			rootMap: mm.rootMap,
		},
		"mkdir": &mkdir{
```

`Activate` 首先从上下文取必需命名空间，缺失则报错；随后按名称获取激活锁，注释说明这是为了串行化同一名称的并发激活，避免竞争的 `Activate` 把正在进行的激活误判为陈旧记录并销毁。该段展示挂载管理器如何用名称锁与命名空间区分不同激活请求；具体激活记录写入、陈旧检测与清理分支位于后续代码，本专题未执行任何激活或挂载操作。

## 二、bundle 目录、shim 启动与加载

### 8. NewBundle 的 ID 校验、目录权限与工作目录

原文件 `core/runtime/v2/bundle.go` L50-105：
```go
func NewBundle(ctx context.Context, root, state, id string, spec typeurl.Any) (b *Bundle, err error) {
	if err := identifiers.Validate(id); err != nil {
		return nil, fmt.Errorf("invalid task id %s: %w", id, err)
	}

	ns, err := namespaces.NamespaceRequired(ctx)
	if err != nil {
		return nil, err
	}
	work := filepath.Join(root, ns, id)
	b = &Bundle{
		ID:        id,
		Path:      filepath.Join(state, ns, id),
		Namespace: ns,
	}
	var paths []string
	defer func() {
		if err != nil {
			for _, d := range paths {
				os.RemoveAll(d)
			}
		}
	}()
	// create state directory for the bundle
	if err := os.MkdirAll(filepath.Dir(b.Path), 0711); err != nil {
		return nil, err
	}
	if err := os.Mkdir(b.Path, 0700); err != nil {
		return nil, err
	}
	if typeurl.Is(spec, &specs.Spec{}) {
		if err := prepareBundleDirectoryPermissions(b.Path, spec.GetValue()); err != nil {
			return nil, err
		}
	}
	paths = append(paths, b.Path)
	// create working directory for the bundle
	if err := os.MkdirAll(filepath.Dir(work), 0711); err != nil {
		return nil, err
	}
	rootfs := filepath.Join(b.Path, "rootfs")
	if err := os.MkdirAll(rootfs, 0711); err != nil {
		return nil, err
	}
	paths = append(paths, rootfs)
	if err := os.Mkdir(work, 0711); err != nil {
		if !os.IsExist(err) {
			return nil, err
		}
		os.RemoveAll(work)
		if err := os.Mkdir(work, 0711); err != nil {
			return nil, err
		}
	}
	paths = append(paths, work)
	// symlink workdir
```

`NewBundle` 先调用 `identifiers.Validate` 校验任务 ID，并要求上下文包含命名空间；bundle 路径由 `state/<namespace>/<id>` 组成，工作目录由 `root/<namespace>/<id>` 组成。失败时延迟删除已记录的路径。随后创建状态目录父目录（0711）与状态目录（0700），若 spec 是 OCI `Spec` 类型则调用 `prepareBundleDirectoryPermissions`，再创建 rootfs（0711）与工作目录（0711，若已存在则删除重建），并把目录路径加入失败清理列表。该结构说明 bundle 的权限与创建顺序，失败清理路径会删除本次创建的目录。

### 9. bundle 的 work 符号链接与 config.json 写入

原文件 `core/runtime/v2/bundle.go` L105-132：
```go
	// symlink workdir
	if err := os.Symlink(work, filepath.Join(b.Path, "work")); err != nil {
		return nil, err
	}
	// Spec may be nil for some sandboxers that do not initialize the spec, for
	// example the shim sandboxer with a hostNetwork container.
	if spec != nil {
		if specVal := spec.GetValue(); specVal != nil {
			logger := log.G(ctx)
			if logger.Logger.IsLevelEnabled(log.TraceLevel) && typeurl.Is(spec, &specs.Spec{}) {
				var s specs.Spec
				if err := json.Unmarshal(specVal, &s); err == nil && s.Linux != nil {
					logger.WithFields(log.Fields{
						"bundle":        b.Path,
						"maskedPaths":   s.Linux.MaskedPaths,
						"readonlyPaths": s.Linux.ReadonlyPaths,
					}).Trace("configured bundle paths")
				}
			}
			// write the spec to the bundle
			specPath := filepath.Join(b.Path, oci.ConfigFilename)
			err = os.WriteFile(specPath, specVal, 0666)
			if err != nil {
				return nil, fmt.Errorf("failed to write bundle spec: %w", err)
			}
		}
	}
	return b, nil
```

创建完目录后，`NewBundle` 在状态 bundle 内创建指向工作目录的 `work` 符号链接。若 spec 非空，代码在 Trace 级别记录 `maskedPaths` 与 `readonlyPaths` 字段用于调试，随后把 spec 值以 0666 权限写入 `config.json`（OCI 配置文件名常量）。注释特别说明某些沙箱器（例如 hostNetwork 容器的 shim 沙箱器）可能不初始化 spec，此时允许 spec 为空。该段是 OCI 配置落盘与路径调试信息的来源，也提示 bundle 中的 `config.json` 可能含敏感路径字段。

### 10. binary.Start 的 shim 命令、日志管道与合并输出

原文件 `core/runtime/v2/binary.go` L66-120：
```go
func (b *binary) Start(ctx context.Context, opts *types.Any, onClose func()) (_ *shim, err error) {
	cmd, err := command(
		ctx,
		&commandConfig{
			ID:           b.bundle.ID,
			RuntimePath:  b.runtime,
			GRPCAddress:  b.containerdAddress,
			TTRPCAddress: b.containerdTTRPCAddress,
			WorkDir:      b.bundle.Path,
			Opts:         opts,
			Env:          b.env,
			LogLevel:     log.GetLevel(),
			Action:       "start",
			SocketDir:    b.socketDir,
		})
	if err != nil {
		return nil, err
	}
	// Windows needs a namespace when openShimLog
	ns, _ := namespaces.Namespace(ctx)
	shimCtx, cancelShimLog := context.WithCancel(namespaces.WithNamespace(context.Background(), ns))
	defer func() {
		if err != nil {
			cancelShimLog()
		}
	}()
	f, err := openShimLog(shimCtx, b.bundle, client.AnonDialer)
	if err != nil {
		return nil, fmt.Errorf("open shim log pipe: %w", err)
	}
	defer func() {
		if err != nil {
			f.Close()
		}
	}()
	// open the log pipe and block until the writer is ready
	// this helps with synchronization of the shim
	// copy the shim's logs to containerd's output
	go func() {
		defer f.Close()
		_, err := io.Copy(os.Stderr, f)
		// To prevent flood of error messages, the expected error
		// should be reset, like os.ErrClosed or os.ErrNotExist, which
		// depends on platform.
		err = checkCopyShimLogError(ctx, err)
		if err != nil {
			log.G(ctx).WithError(err).Error("copy shim log")
		}
	}()
	out, err := cmd.CombinedOutput()
	if err != nil {
		return nil, shimCallError(ctx.Err(), out, err)
	}
	onCloseWithShimLog := func() {
		onClose()
```

`binary.Start` 用 `command` 构造 shim 启动命令，参数包含任务 ID、运行时路径、containerd 的 gRPC/TTRPC 地址、bundle 路径、启动选项、环境、日志级别、动作 `start` 与 socket 目录；随后打开 shim 日志管道，并启动 goroutine 把管道输出复制到 containerd 的 stderr，同时过滤 `os.ErrClosed`/`os.ErrNotExist` 等预期错误以避免刷屏。最后以 `cmd.CombinedOutput()` 启动命令，失败时用 `shimCallError` 包装上下文与输出。该段展示 shim 进程的参数来源、日志转发路径与失败包装方式。

### 11. LoadExistingShims 与 loadShims 的状态目录扫描

原文件 `core/runtime/v2/shim_load.go` L39-95：
```go
func (m *ShimManager) LoadExistingShims(ctx context.Context, stateDir string, rootDir string) error {
	nsDirs, err := os.ReadDir(stateDir)
	if err != nil {
		return err
	}
	for _, nsd := range nsDirs {
		if !nsd.IsDir() {
			continue
		}
		ns := nsd.Name()
		// skip hidden directories
		if len(ns) > 0 && ns[0] == '.' {
			continue
		}
		log.G(ctx).WithField("namespace", ns).Debug("loading tasks in namespace")
		if err := m.loadShims(namespaces.WithNamespace(ctx, ns), stateDir); err != nil {
			log.G(ctx).WithField("namespace", ns).WithError(err).Error("loading tasks in namespace")
			continue
		}
		if err := m.cleanupWorkDirs(namespaces.WithNamespace(ctx, ns), rootDir); err != nil {
			log.G(ctx).WithField("namespace", ns).WithError(err).Error("cleanup working directory in namespace")
			continue
		}
	}
	return nil
}

func (m *ShimManager) loadShims(ctx context.Context, stateDir string) error {
	ns, err := namespaces.NamespaceRequired(ctx)
	if err != nil {
		return err
	}
	ctx = log.WithLogger(ctx, log.G(ctx).WithField("namespace", ns))

	shimDirs, err := os.ReadDir(filepath.Join(stateDir, ns))
	if err != nil {
		return err
	}
	eg, ctx2 := errgroup.WithContext(ctx)
	eg.SetLimit(runtime.GOMAXPROCS(0))
	var errLoad error
	for _, sd := range shimDirs {
		if !sd.IsDir() {
			continue
		}
		id := sd.Name()
		// skip hidden directories
		if len(id) > 0 && id[0] == '.' {
			continue
		}
		bundle, err := LoadBundle(ctx, stateDir, id)
		if err != nil {
			errLoad = err
			// fine to return error here, it is a programmer error if the context
			// does not have a namespace
			break
		}
```

`LoadExistingShims` 读取状态目录，跳过非目录与以点开头的隐藏目录，对每个命名空间调用 `loadShims` 并清理工作目录，失败时仅记录错误并继续下一个命名空间。`loadShims` 读取命名空间下的 shim 目录并用 `errgroup` 限制并发为 `GOMAXPROCS`，跳过隐藏目录，逐个调用 `LoadBundle`；对每个 bundle 先走快路径 `os.Open(bundle.Path)` 并读取目录项，失败则删除 bundle 并记录错误后继续。该逻辑说明重启后 shim 恢复以扫描状态目录和 bundle 内容为依据，清理失败与目录缺失都会留下日志线索。

### 12. loadShim 恢复 bootstrap 参数并建立 ttrpc 连接

原文件 `core/runtime/v2/shim.go` L80-145：
```go
func loadShim(ctx context.Context, bundle *Bundle, onClose func()) (_ ShimInstance, retErr error) {
	shimCtx, cancelShimLog := context.WithCancel(ctx)
	defer func() {
		if retErr != nil {
			cancelShimLog()
		}
	}()
	f, err := openShimLog(shimCtx, bundle, client.AnonReconnectDialer)
	if err != nil {
		return nil, fmt.Errorf("open shim log pipe when reload: %w", err)
	}
	defer func() {
		if retErr != nil {
			f.Close()
		}
	}()
	// open the log pipe and block until the writer is ready
	// this helps with synchronization of the shim
	// copy the shim's logs to containerd's output
	go func() {
		defer f.Close()
		_, err := io.Copy(os.Stderr, f)
		// To prevent flood of error messages, the expected error
		// should be reset, like os.ErrClosed or os.ErrNotExist, which
		// depends on platform.
		err = checkCopyShimLogError(shimCtx, err)
		if err != nil {
			log.G(shimCtx).WithError(err).Error("copy shim log after reload")
		}
	}()
	onCloseWithShimLog := func() {
		onClose()
		cancelShimLog()
		f.Close()
	}

	params, err := restoreBootstrapParams(bundle.Path)
	if err != nil {
		return nil, fmt.Errorf("failed to read bootstrap.json when restoring bundle %q: %w", bundle.ID, err)
	}

	conn, err := makeConnection(ctx, bundle.ID, params, onCloseWithShimLog, client.AnonReconnectDialer)
	if err != nil {
		return nil, fmt.Errorf("unable to make connection: %w", err)
	}

	defer func() {
		if retErr != nil {
			conn.Close()
		}
	}()

	// The address is in the form like ttrpc+unix://<uds-path> or grpc+vsock://<cid>:<port>
	address := fmt.Sprintf("%s+%s", params.Protocol, params.Address)

	shim := &shim{
		bundle:    bundle,
		client:    conn,
		address:   address,
		version:   int(params.Version),
		bootstrap: params,
	}

	return shim, nil
}

```

`loadShim` 在恢复时先打开 shim 日志管道并转发到 containerd stderr，然后调用 `restoreBootstrapParams(bundle.Path)` 读取 `bootstrap.json` 恢复引导参数，失败返回带 bundle ID 的错误；随后调用 `makeConnection` 建立连接，地址由 `params.Protocol` 与 `params.Address` 拼接成类似 `ttrpc+unix://<uds-path>` 或 `grpc+vsock://<cid>:<port>` 的形式，最后构造包含 bundle、连接、地址、版本与引导参数的 shim 实例。该段说明 shim 重连依赖 bundle 中的引导参数与日志管道，地址格式由参数决定。

### 13. task 运行时插件注册、平台与日志 scheme 导出

原文件 `core/runtime/v2/task_manager.go` L56-102：
```go
func init() {
	registry.Register(&plugin.Registration{
		Type: plugins.RuntimePluginV2,
		ID:   "task",
		Requires: []plugin.Type{
			plugins.ShimPlugin,
			plugins.MountManagerPlugin,
			plugins.WarningPlugin,
		},
		Config: &TaskConfig{
			Platforms: defaultPlatforms(),
		},
		InitFn: func(ic *plugin.InitContext) (any, error) {
			config := ic.Config.(*TaskConfig)

			supportedPlatforms, err := platforms.ParseAll(config.Platforms)
			if err != nil {
				return nil, err
			}
			ic.Meta.Platforms = supportedPlatforms
			if ic.Meta.Exports == nil {
				ic.Meta.Exports = make(map[string]string, 1)
			}
			ic.Meta.Exports["log-uri-schemes"] = strings.Join(supportedLogURISchemes(), ",")

			shimManagerI, err := ic.GetSingle(plugins.ShimPlugin)
			if err != nil {
				return nil, err
			}
			shimManager := shimManagerI.(*ShimManager)

			var mounts mount.Manager
			if mountsI, err := ic.GetSingle(plugins.MountManagerPlugin); err == nil {
				mounts = mountsI.(mount.Manager)
			} else if !errors.Is(err, plugin.ErrPluginNotFound) {
				return nil, err
			}
			root, state := ic.Properties[plugins.PropertyRootDir], ic.Properties[plugins.PropertyStateDir]
			for _, d := range []string{root, state} {
				// root:  the parent of this directory is created as 0o700, not 0o711.
				// state: the parent of this directory is created as 0o711 too, so as to support userns-remapped containers.
				if err := os.MkdirAll(d, 0711); err != nil {
					return nil, err
				}
			}

			if err := shimManager.LoadExistingShims(ic.Context, state, root); err != nil {
```

`init` 注册类型为 `RuntimePluginV2`、ID 为 `task` 的插件，依赖 `ShimPlugin`、`MountManagerPlugin` 与 `WarningPlugin`。初始化时解析配置中的平台列表并写入插件元数据，导出的 `log-uri-schemes` 为支持的日志 URI scheme 列表，随后获取单例 shim 管理器与可选挂载管理器，并按配置创建 root 与 state 目录（权限 0711），注释说明 root 父目录会以 0700 创建而 state 父目录用 0711 以支持用户命名空间重映射容器。该段把 task 插件、日志 scheme、目录权限与用户命名空间支持的关系写清。

## 三、shim 入口、vsock 地址与 runc init

### 14. shim parseFlags 的参数集合与运行时设置

原文件 `pkg/shim/shim.go` L124-162：
```go
func parseFlags() {
	flag.BoolVar(&debugFlag, "debug", false, "enable debug output in logs")

	// short + long form. omitting the usage (description) of the short-form
	// to group it with the long form.
	flag.BoolVar(&versionFlag, "v", false, "")
	flag.BoolVar(&versionFlag, "version", false, "show the shim version and exit")

	// "info" is not a subcommand, because old shims produce very confusing errors for unknown subcommands
	// https://github.com/containerd/containerd/pull/8509#discussion_r1210021403
	flag.BoolVar(&infoFlag, "info", false, "get the option protobuf from stdin, print the shim info protobuf to stdout, and exit")
	flag.StringVar(&namespaceFlag, "namespace", "", "namespace that owns the shim")
	flag.StringVar(&id, "id", "", "id of the task")
	flag.StringVar(&socketFlag, "socket", "", "socket path to serve")
	flag.StringVar(&debugSocketFlag, "debug-socket", "", "debug socket path to serve")
	flag.StringVar(&bundlePath, "bundle", "", "path to the bundle if not workdir") // Provided only during -delete action

	flag.StringVar(&addressFlag, "address", "", "grpc address back to main containerd")
	flag.StringVar(&containerdBinaryFlag, "publish-binary", "",
		fmt.Sprintf("path to publish binary (used for publishing events), but %s will ignore this flag, please use the %s env", os.Args[0], ttrpcAddressEnv),
	)

	flag.Parse()
	action = flag.Arg(0)
}

func setRuntime() {
	debug.SetGCPercent(40)
	go func() {
		for range time.Tick(30 * time.Second) {
			debug.FreeOSMemory()
		}
	}()
	if os.Getenv("GOMAXPROCS") == "" {
		// If GOMAXPROCS hasn't been set, we default to a value of 2 to reduce
		// the number of Go stacks present in the shim.
		runtime.GOMAXPROCS(2)
	}
}
```

`parseFlags` 定义 `debug`、`version`/`v`、`info`、`namespace`、`id`、`socket`、`debug-socket`、`bundle`、`address`、`publish-binary` 等标志，其中 `info` 特意作为标志而非子命令以兼容旧 shim 的错误提示；`action` 取第一个非标志参数。`setRuntime` 把 GC 百分比设为 40，每 30 秒调用 `debug.FreeOSMemory`，在未设置 `GOMAXPROCS` 时默认设为 2 以减少 shim 的 Go 栈数量。该段展示 shim 的命令行接口与资源运行参数，也是进程审计中识别 shim 参数的依据。

### 15. vsock 与 hybrid vsock 地址解析及 uint32 上限

原文件 `pkg/shim/util_unix.go` L245-290：
```go
func dialVsock(address string) (net.Conn, error) {
	contextIDString, portString, ok := strings.Cut(address, ":")
	if !ok {
		return nil, fmt.Errorf("invalid vsock address %s", address)
	}
	contextID, err := strconv.ParseUint(contextIDString, 10, 0)
	if err != nil {
		return nil, fmt.Errorf("failed to parse vsock context id %s, %v", contextIDString, err)
	}
	if contextID > math.MaxUint32 {
		return nil, fmt.Errorf("vsock context id %d is invalid", contextID)
	}
	port, err := strconv.ParseUint(portString, 10, 0)
	if err != nil {
		return nil, fmt.Errorf("failed to parse vsock port %s, %v", portString, err)
	}
	if port > math.MaxUint32 {
		return nil, fmt.Errorf("vsock port %d is invalid", port)
	}
	return vsock.Dial(uint32(contextID), uint32(port), &vsock.Config{})
}

func dialHybridVsock(address string, timeout time.Duration) (net.Conn, error) {
	addr, portString, ok := strings.Cut(address, ":")
	if !ok {
		return nil, fmt.Errorf("invalid hybrid vsock address %s", address)
	}
	port, err := strconv.ParseUint(portString, 10, 0)
	if err != nil {
		return nil, fmt.Errorf("failed to parse hybrid vsock port %s, %v", portString, err)
	}
	if port > math.MaxUint32 {
		return nil, fmt.Errorf("hybrid vsock port %d is invalid", port)
	}
	return hybridVsockDialer(addr, port, timeout)
}

const socketDirLink = "s"

// writeSocketDir creates a symlink in the bundle working directory pointing
// to the socket directory so the long-running server process can resolve it
// for cleanup.
func writeSocketDir(dir string) error {
	if _, err := os.Lstat(socketDirLink); err == nil {
		if err := os.Remove(socketDirLink); err != nil {
			return fmt.Errorf("remove existing socket dir link: %w", err)
```

`dialVsock` 按冒号拆分地址为上下文 ID 与端口，二者都用 `strconv.ParseUint` 解析，并检查是否超过 `math.MaxUint32`，随后调用 `vsock.Dial`；`dialHybridVsock` 类似解析地址与端口后调用 `hybridVsockDialer`。之后定义 `socketDirLink = "s"` 与 `writeSocketDir`，注释说明在 bundle 工作目录创建指向 socket 目录的符号链接以便长期运行的服务器进程清理，函数先尝试 `Lstat` 若已存在则删除。该段显示 shim 通信地址解析的整数边界与工作目录符号链接的清理逻辑。

### 16. runc Init.Create 的控制台/IO 准备与创建流程

原文件 `cmd/containerd-shim-runc-v2/process/init.go` L121-190：
```go
func (p *Init) Create(ctx context.Context, r *CreateConfig) (retError error) {
	var (
		err     error
		socket  *runc.Socket
		pio     *processIO
		pidFile = newPidFile(p.Bundle)
	)

	if r.Terminal {
		if socket, err = runc.NewTempConsoleSocket(); err != nil {
			return fmt.Errorf("failed to create OCI runtime console socket: %w", err)
		}
		defer socket.Close()
	} else {
		if pio, err = createIO(ctx, p.id, p.IoUID, p.IoGID, p.stdio); err != nil {
			return fmt.Errorf("failed to create init process I/O: %w", err)
		}
		p.io = pio
		defer func() {
			if retError != nil && p.io != nil {
				p.io.Close()
			}
		}()
	}
	if r.Checkpoint != "" {
		return p.createCheckpointedState(r, pidFile)
	}
	opts := &runc.CreateOpts{
		PidFile:      pidFile.Path(),
		NoPivot:      p.NoPivotRoot,
		NoNewKeyring: p.NoNewKeyring,
	}
	if p.io != nil {
		opts.IO = p.io.IO()
	}
	if socket != nil {
		opts.ConsoleSocket = socket
	}

	if err := p.runtime.Create(ctx, r.ID, r.Bundle, opts); err != nil {
		return p.runtimeError(err, "OCI runtime create failed")
	}
	if r.Stdin != "" {
		if err := p.openStdin(r.Stdin); err != nil {
			return err
		}
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	if socket != nil {
		console, err := socket.ReceiveMaster()
		if err != nil {
			return fmt.Errorf("failed to retrieve console master: %w", err)
		}
		console, err = p.Platform.CopyConsole(ctx, console, p.id, r.Stdin, r.Stdout, r.Stderr, &p.wg)
		if err != nil {
			return fmt.Errorf("failed to start console copy: %w", err)
		}
		p.console = console
	} else {
		if err := pio.Copy(ctx, &p.wg); err != nil {
			return fmt.Errorf("failed to start io pipe copy: %w", err)
		}
	}
	pid, err := pidFile.Read()
	if err != nil {
		return fmt.Errorf("failed to retrieve OCI runtime container pid: %w", err)
	}
	p.pid = pid
	return nil
```

`Init.Create` 若启用终端则创建临时控制台 socket，否则调用 `createIO` 准备标准 IO 并在失败时延迟关闭；若配置了 checkpoint 则转入 `createCheckpointedState`。随后构造 `runc.CreateOpts`，传入 pid 文件、`NoPivot`、`NoNewKeyring` 与 IO/控制台 socket，调用 `p.runtime.Create` 创建容器，失败用 `runtimeError` 包装为 OCI 运行时创建错误。之后处理 stdin、在 30 秒超时上下文中接收控制台主端或启动 IO 管道复制，最后读取 pid 文件得到 init 进程 PID。该段展示 runc 创建请求的参数与错误文本，是 C7 链路的核心环节。
