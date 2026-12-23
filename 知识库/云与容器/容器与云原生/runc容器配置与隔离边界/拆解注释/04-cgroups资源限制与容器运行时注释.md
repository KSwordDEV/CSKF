# 拆解注释 04：cgroups 资源限制与容器运行时

本篇围绕 runc 标签 `v1.6.1`（annotated tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交日期 2026-12-18）的cgroups 接口、v1/v2 与设备 eBPF、systemd 驱动、容器启动、进程同步、控制台与网络，节选 26 处上游原文并逐段说明。全部路径相对归档目录 `上游原文/runc-v1.6.1/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行、无 CR。全部内容为静态阅读，未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs 或任何依赖，未运行任何容器、钩子、检查点恢复或测试；本专题结论未执行、未实测。

相关页面：[拆解注释索引](README.md)、[专题主文](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)。

## 一、cgroups 接口与配置结构

### 1. cgroups `Manager` 接口方法总览

原文件 `vendor/github.com/opencontainers/cgroups/cgroups.go` L26-86：
```go
type Manager interface {
	// Apply creates a cgroup, if not yet created, and adds a process
	// with the specified pid into that cgroup.  A special value of -1
	// can be used to merely create a cgroup.
	Apply(pid int) error

	// AddPid adds a process with a given pid to an existing cgroup.
	// The subcgroup argument is either empty, or a path relative to
	// a cgroup under under the manager's cgroup.
	AddPid(subcgroup string, pid int) error

	// GetPids returns the PIDs of all processes inside the cgroup.
	GetPids() ([]int, error)

	// GetAllPids returns the PIDs of all processes inside the cgroup
	// any all its sub-cgroups.
	GetAllPids() ([]int, error)

	// GetStats returns cgroups statistics.
	GetStats() (*Stats, error)

	// Stats returns statistics for specified controllers.
	Stats(opts *StatsOptions) (*Stats, error)

	// Freeze sets the freezer cgroup to the specified state.
	Freeze(state FreezerState) error

	// Destroy removes cgroup.
	Destroy() error

	// Path returns a cgroup path to the specified controller/subsystem.
	// For cgroupv2, the argument is unused and can be empty.
	Path(string) string

	// Set sets cgroup resources parameters/limits. If the argument is nil,
	// the resources specified during Manager creation (or the previous call
	// to Set) are used.
	Set(r *Resources) error

	// GetPaths returns cgroup path(s) to save in a state file in order to
	// restore later.
	//
	// For cgroup v1, a key is cgroup subsystem name, and the value is the
	// path to the cgroup for this subsystem.
	//
	// For cgroup v2 unified hierarchy, a key is "", and the value is the
	// unified path.
	GetPaths() map[string]string

	// GetCgroups returns the cgroup data as configured.
	GetCgroups() (*Cgroup, error)

	// GetFreezerState retrieves the current FreezerState of the cgroup.
	GetFreezerState() (FreezerState, error)

	// Exists returns whether the cgroup path exists or not.
	Exists() bool

	// OOMKillCount reports OOM kill count for the cgroup.
	OOMKillCount() (uint64, error)
}
```

`Manager` 抽象出 Apply、AddPid、GetPids/GetAllPids、GetStats/Stats、Freeze、Destroy、Path、Set、GetPaths、GetCgroups、GetFreezerState、Exists 与 OOMKillCount。`Apply` 创建 cgroup 并把进程放入，传入 -1 时只创建；`AddPid` 只接受管理器 cgroup 下的相对子路径；`GetPaths` 在 v1 以子系统名为键、在 v2 统一以空字符串为键，这决定状态文件保存与恢复时的路径映射。

### 2. `Cgroup` 配置结构与 freezer 状态

原文件 `vendor/github.com/opencontainers/cgroups/config_linux.go` L17-51：
```go
type Cgroup struct {
	// Name specifies the name of the cgroup
	Name string `json:"name,omitzero"`

	// Parent specifies the name of parent of cgroup or slice
	Parent string `json:"parent,omitzero"`

	// Path specifies the path to cgroups that are created and/or joined by the container.
	// The path is assumed to be relative to the host system cgroup mountpoint.
	Path string `json:"path,omitzero"`

	// ScopePrefix describes prefix for the scope name.
	ScopePrefix string `json:"scope_prefix,omitzero"`

	// Resources contains various cgroups settings to apply.
	*Resources

	// Systemd tells if systemd should be used to manage cgroups.
	Systemd bool `json:"Systemd,omitzero"`

	// SystemdProps are any additional properties for systemd,
	// derived from org.systemd.property.xxx annotations.
	// Ignored unless systemd is used for managing cgroups.
	SystemdProps []systemdDbus.Property `json:"-"`

	// Rootless tells if rootless cgroups should be used.
	Rootless bool `json:"Rootless,omitzero"`

	// The host UID that should own the cgroup, or nil to accept
	// the default ownership.  This should only be set when the
	// cgroupfs is to be mounted read/write.
	// Only cgroup v2 managers (fs2 and systemd) support changing
	// the ownership; it is ignored for cgroup v1.
	OwnerUID *int `json:"owner_uid,omitzero"`
}
```

`Cgroup` 保存名称、父级、路径、systemd scope 前缀、资源、systemd 标记与属性、rootless 标记与 `OwnerUID`。`FreezerState` 枚举 `Undefined`、`Frozen` 与 `Thawed`，用于暂停、恢复与销毁流程；`GetFreezerState` 与 `Freeze` 通过这些值描述 cgroup 冻结状态。

### 3. 资源限制结构字段（上半部分）

原文件 `vendor/github.com/opencontainers/cgroups/config_linux.go` L53-116：
```go
type Resources struct {
	// Devices is the set of access rules for devices in the container.
	Devices []*devices.Rule `json:"devices,omitzero"`

	// Memory limit (in bytes).
	Memory int64 `json:"memory,omitzero"`

	// Memory reservation or soft_limit (in bytes).
	MemoryReservation int64 `json:"memory_reservation,omitzero"`

	// Total memory usage (memory+swap); use -1 for unlimited swap.
	MemorySwap int64 `json:"memory_swap,omitzero"`

	// CPU shares (relative weight vs. other containers).
	CpuShares uint64 `json:"cpu_shares,omitzero"`

	// CPU hardcap limit (in usecs). Allowed cpu time in a given period.
	CpuQuota int64 `json:"cpu_quota,omitzero"`

	// CPU hardcap burst limit (in usecs). Allowed accumulated cpu time additionally for burst in a given period.
	CpuBurst *uint64 `json:"cpu_burst,omitzero"`

	// CPU period to be used for hardcapping (in usecs). 0 to use system default.
	CpuPeriod uint64 `json:"cpu_period,omitzero"`

	// How many time CPU will use in realtime scheduling (in usecs).
	CpuRtRuntime int64 `json:"cpu_rt_quota,omitzero"`

	// CPU period to be used for realtime scheduling (in usecs).
	CpuRtPeriod uint64 `json:"cpu_rt_period,omitzero"`

	// Cpuset CPUs to use.
	CpusetCpus string `json:"cpuset_cpus,omitzero"`

	// Cpuset memory nodes to use.
	CpusetMems string `json:"cpuset_mems,omitzero"`

	// Cgroup's SCHED_IDLE value.
	CPUIdle *int64 `json:"cpu_idle,omitzero"`

	// Process limit; set < `0' to disable limit. `nil` means "keep current limit".
	PidsLimit *int64 `json:"pids_limit,omitzero"`

	// Specifies per cgroup weight, range is from 10 to 1000.
	BlkioWeight uint16 `json:"blkio_weight,omitzero"`

	// Tasks' weight in the given cgroup while competing with the cgroup's child cgroups, range is from 10 to 1000, cfq scheduler only.
	BlkioLeafWeight uint16 `json:"blkio_leaf_weight,omitzero"`

	// Weight per cgroup per device, can override BlkioWeight.
	BlkioWeightDevice []*WeightDevice `json:"blkio_weight_device,omitzero"`

	// IO read rate limit per cgroup per device, bytes per second.
	BlkioThrottleReadBpsDevice []*ThrottleDevice `json:"blkio_throttle_read_bps_device,omitzero"`

	// IO write rate limit per cgroup per device, bytes per second.
	BlkioThrottleWriteBpsDevice []*ThrottleDevice `json:"blkio_throttle_write_bps_device,omitzero"`

	// IO read rate limit per cgroup per device, IO per second.
	BlkioThrottleReadIOPSDevice []*ThrottleDevice `json:"blkio_throttle_read_iops_device,omitzero"`

	// IO write rate limit per cgroup per device, IO per second.
	BlkioThrottleWriteIOPSDevice []*ThrottleDevice `json:"blkio_throttle_write_iops_device,omitzero"`

```

`Resources` 集中了内存、CPU 配额与权重、pids、块 IO、设备规则、hugepage、网络分类、rdma、cpuset 等字段，并带 `SkipDevices`、`MemoryCheckBeforeUpdate` 等运行时控制项。字段设计对应 cgroup v1 与 v2 的控制器集合；不同后端在 `Set` 中只翻译自身支持的字段。

### 4. 管理器选择：systemd 检测与 v1/v2 分派

原文件 `vendor/github.com/opencontainers/cgroups/manager/new.go` L17-77：
```go
func New(config *cgroups.Cgroup) (cgroups.Manager, error) {
	return NewWithPaths(config, nil)
}

// NewWithPaths is similar to New, and can be used in case cgroup paths
// are already well known, which can save some resources.
//
// For cgroup v1, the keys are controller/subsystem name, and the values
// are absolute filesystem paths to the appropriate cgroups.
//
// For cgroup v2, the only key allowed is "" (empty string), and the value
// is the unified cgroup path.
func NewWithPaths(config *cgroups.Cgroup, paths map[string]string) (cgroups.Manager, error) {
	if config == nil {
		return nil, errors.New("cgroups/manager.New: config must not be nil")
	}
	if config.Systemd && !systemd.IsRunningSystemd() {
		return nil, errors.New("systemd not running on this host, cannot use systemd cgroups manager")
	}

	// Cgroup v2 aka unified hierarchy.
	if cgroups.IsCgroup2UnifiedMode() {
		path, err := getUnifiedPath(paths)
		if err != nil {
			return nil, fmt.Errorf("manager.NewWithPaths: inconsistent paths: %w", err)
		}
		if config.Systemd {
			return systemd.NewUnifiedManager(config, path)
		}
		return fs2.NewManager(config, path)
	}

	// Cgroup v1.
	if config.Systemd {
		return systemd.NewLegacyManager(config, paths)
	}

	return fs.NewManager(config, paths)
}

// getUnifiedPath is an implementation detail of libcontainer.
// Historically, libcontainer.Create saves cgroup paths as per-subsystem path
// map (as returned by cm.GetPaths(""), but with v2 we only have one single
// unified path (with "" as a key).
//
// This function converts from that map to string (using "" as a key),
// and also checks that the map itself is sane.
func getUnifiedPath(paths map[string]string) (string, error) {
	if len(paths) > 1 {
		return "", fmt.Errorf("expected a single path, got %+v", paths)
	}
	path := paths[""]
	// can be empty
	if path != "" {
		if filepath.Clean(path) != path || !filepath.IsAbs(path) {
			return "", fmt.Errorf("invalid path: %q", path)
		}
	}

	return path, nil
}
```

`NewWithPaths` 先校验配置非空、若要求 systemd 则确认宿主机确实运行 systemd。随后按运行内核是否为 cgroup v2 统一模式分派到 `systemd.NewUnifiedManager` 或 `fs2.NewManager`；v1 下分派到 legacy systemd 或 `fs.NewManager`。`getUnifiedPath` 只允许一个键且为空字符串，非空路径必须已清理且为绝对路径，防止路径注入或状态文件被改写。

## 二、cgroup v1、v2 与设备控制

### 5. cgroup v1 的 rootless 忽略策略与 `ErrRootless`

原文件 `vendor/github.com/opencontainers/cgroups/fs/fs.go` L98-148：
```go
func isIgnorableError(rootless bool, err error) bool {
	// We do not ignore errors if we are root.
	if !rootless {
		return false
	}
	// Is it an ordinary EPERM?
	if errors.Is(err, os.ErrPermission) {
		return true
	}
	// Handle some specific syscall errors.
	var errno unix.Errno
	if errors.As(err, &errno) {
		return errno == unix.EROFS || errno == unix.EPERM || errno == unix.EACCES
	}
	return false
}

func (m *Manager) Apply(pid int) (retErr error) {
	m.mu.Lock()
	defer m.mu.Unlock()

	c := m.cgroups

	for _, sys := range subsystems() {
		name := sys.Name()
		p, ok := m.paths[name]
		if !ok {
			continue
		}

		if err := sys.Apply(p, c.Resources, pid); err != nil {
			// In the case of rootless (including euid=0 in userns), where an
			// explicit cgroup path hasn't been set, we don't bail on error in
			// case of permission problems here, but do delete the path from
			// the m.paths map, since it is either non-existent and could not
			// be created, or the pid could not be added to it.
			//
			// Cases where limits for the subsystem have been set are handled
			// later by Set, which fails with a friendly error (see
			// if path == "" in Set).
			if isIgnorableError(c.Rootless, err) && c.Path == "" {
				retErr = cgroups.ErrRootless
				delete(m.paths, name)
				continue
			}
			return err
		}

	}
	return retErr
}
```

`isIgnorableError` 仅在 rootless 为真时把权限错误、只读文件系统、`EPERM`、`EACCES` 视为可忽略。`Apply` 对各子系统应用并把 PID 加入 cgroup；若 rootless 且未配置显式 `Path`，遇到可忽略错误会记录 `ErrRootless` 并从已建立路径表里删除该子系统，后续 `Set` 若发现没有路径且需要设限制，会给出明确错误，而不会悄悄成功。

### 6. cgroup v1 `Set`：统一配置报错、rootless 忽略设备错误

原文件 `vendor/github.com/opencontainers/cgroups/fs/fs.go` L224-255：
```go
func (m *Manager) Set(r *cgroups.Resources) error {
	if r == nil {
		return nil
	}

	if r.Unified != nil {
		return cgroups.ErrV1NoUnified
	}

	m.mu.Lock()
	defer m.mu.Unlock()
	for _, sys := range subsystems() {
		path := m.paths[sys.Name()]
		if err := sys.Set(path, r); err != nil {
			// When rootless is true, errors from the device subsystem
			// are ignored, as it is really not expected to work.
			if m.cgroups.Rootless && sys.Name() == "devices" && !errors.Is(err, cgroups.ErrDevicesUnsupported) {
				continue
			}
			// However, errors from other subsystems are not ignored.
			// see @test "runc create (rootless + limits + no cgrouppath + no permission) fails with informative error"
			if path == "" {
				// We never created a path for this cgroup, so we cannot set
				// limits for it (though we have already tried at this point).
				return fmt.Errorf("cannot set %s limit: container could not join or create cgroup", sys.Name())
			}
			return err
		}
	}

	return nil
}
```

`Set` 在资源为空时直接返回；若提供 v2 专用的 `Unified` 映射，则在 v1 管理器返回 `ErrV1NoUnified`。遍历子系统设置时，rootless 下仅忽略设备子系统的错误（除非设备控制本身不支持），其他子系统错误不忽略；若之前未创建对应路径，会返回“容器无法加入或创建 cgroup”的明确错误。

### 7. cgroup v2 `Apply` 与 `AddPid` 前缀校验

原文件 `vendor/github.com/opencontainers/cgroups/fs2/fs2.go` L66-104：
```go
func (m *Manager) Apply(pid int) error {
	if err := CreateCgroupPath(m.dirPath, m.config); err != nil {
		// Related tests:
		// - "runc create (no limits + no cgrouppath + no permission) succeeds"
		// - "runc create (rootless + no limits + cgrouppath + no permission) fails with permission error"
		// - "runc create (rootless + limits + no cgrouppath + no permission) fails with informative error"
		if m.config.Rootless {
			if m.config.Path == "" {
				if blNeed, nErr := needAnyControllers(m.config.Resources); nErr == nil && !blNeed {
					return cgroups.ErrRootless
				}
				return fmt.Errorf("rootless needs no limits + no cgrouppath when no permission is granted for cgroups: %w", err)
			}
		}
		return err
	}
	if m.config.OwnerUID != nil {
		if err := delegate.Chown(m.dirPath, *m.config.OwnerUID); err != nil {
			return err
		}
	}
	if err := cgroups.WriteCgroupProc(m.dirPath, pid); err != nil {
		return err
	}
	return nil
}

// AddPid adds a process with a given pid to an existing cgroup.
// The subcgroup argument is either empty, or a path relative to
// a cgroup under under the manager's cgroup.
func (m *Manager) AddPid(subcgroup string, pid int) error {
	path := filepath.Join(m.dirPath, subcgroup)
	// Make sure path is either m.dirPath itself or below it.
	if path != m.dirPath && !strings.HasPrefix(path, m.dirPath+"/") {
		return fmt.Errorf("bad sub cgroup path: %s", subcgroup)
	}

	return cgroups.WriteCgroupProc(path, pid)
}
```

`Apply` 先创建 cgroup 路径；失败且为 rootless 时，如果未配置显式路径且没有任何控制器限制，则返回 `ErrRootless` 让上层忽略，否则返回说明性错误。成功后按需把 cgroup 目录 chown 给 `OwnerUID` 以支持委派，再把 PID 写入 `cgroup.procs`。`AddPid` 拼接子路径后检查结果仍是管理器目录或其子目录，拒绝通过 `..` 等方式逃出该 cgroup。

### 8. cgroup v2 `Set`：逐控制器限制与设备伪控制器

原文件 `vendor/github.com/opencontainers/cgroups/fs2/fs2.go` L219-283：
```go
func (m *Manager) Set(r *cgroups.Resources) error {
	if r == nil {
		return nil
	}
	if err := m.getControllers(); err != nil {
		return err
	}
	// pids (since kernel 4.5)
	if err := setPids(m.dirPath, r); err != nil {
		return err
	}
	// memory (since kernel 4.5)
	if err := setMemory(m.dirPath, r); err != nil {
		return err
	}
	// io (since kernel 4.5)
	if err := setIo(m.dirPath, r); err != nil {
		return err
	}
	// cpu (since kernel 4.15)
	if err := setCPU(m.dirPath, r); err != nil {
		return err
	}
	// devices (since kernel 4.15, pseudo-controller)
	//
	// When rootless is true, errors from the device subsystem are ignored because it is really not expected to work.
	// However, errors from other subsystems are not ignored.
	// see @test "runc create (rootless + limits + no cgrouppath + no permission) fails with informative error"
	if err := setDevices(m.dirPath, r); err != nil {
		if !m.config.Rootless || errors.Is(err, cgroups.ErrDevicesUnsupported) {
			return err
		}
	}
	// cpuset (since kernel 5.0)
	if err := setCpuset(m.dirPath, r); err != nil {
		return err
	}
	// hugetlb (since kernel 5.6)
	if err := setHugeTlb(m.dirPath, r); err != nil {
		return err
	}
	// rdma (since kernel 4.11)
	if err := fscommon.RdmaSet(m.dirPath, r); err != nil {
		return err
	}
	// freezer (since kernel 5.2, pseudo-controller)
	if err := setFreezer(m.dirPath, r.Freezer); err != nil {
		return err
	}
	if err := m.setUnified(r.Unified); err != nil {
		return err
	}
	m.config.Resources = r
	return nil
}

func setDevices(dirPath string, r *cgroups.Resources) error {
	if cgroups.DevicesSetV2 == nil {
		if len(r.Devices) > 0 {
			return cgroups.ErrDevicesUnsupported
		}
		return nil
	}
	return cgroups.DevicesSetV2(dirPath, r)
}
```

`Set` 先加载可用控制器，再依次设置 pids、memory、io、cpu、devices、cpuset、hugetlb、rdma、freezer 与 unified。设备控制在 v2 是伪控制器：rootless 下的设备错误被忽略，但若 `DevicesSetV2` 未注册且配置了设备则返回 `ErrDevicesUnsupported`，该错误不会被 rootless 逻辑吞掉。所有步骤完成后把新资源对象保存在管理器内。

### 9. cgroup v2 `Unified` 写入：拒绝斜杠、控制器可用性提示

原文件 `vendor/github.com/opencontainers/cgroups/fs2/fs2.go` L285-308：
```go
func (m *Manager) setUnified(res map[string]string) error {
	for k, v := range res {
		if strings.Contains(k, "/") {
			return fmt.Errorf("unified resource %q must be a file name (no slashes)", k)
		}
		if err := cgroups.WriteFileByLine(m.dirPath, k, v); err != nil {
			// Check for both EPERM and ENOENT since O_CREAT is used by WriteFile.
			if errors.Is(err, os.ErrPermission) || errors.Is(err, os.ErrNotExist) {
				// Check if a controller is available,
				// to give more specific error if not.
				c, _, ok := strings.Cut(k, ".")
				if !ok {
					return fmt.Errorf("unified resource %q must be in the form CONTROLLER.PARAMETER", k)
				}
				if _, ok := m.controllers[c]; !ok && c != "cgroup" {
					return fmt.Errorf("unified resource %q can't be set: controller %q not available", k, c)
				}
			}
			return fmt.Errorf("unable to set unified resource %q: %w", k, err)
		}
	}

	return nil
}
```

`setUnified` 遍历 `Resources.Unified` 映射，键中若含 `/` 立即拒绝，防止通过任意文件名写出 cgroup 目录；写文件遇到权限或文件不存在错误时，会检查键是否形如 `CONTROLLER.PARAMETER` 并且该控制器是否在已加载集合中（`cgroup.` 前缀例外），从而区分“控制器未启用”和普通写错误。

### 10. cgroup v2 内存限制：swap 换算与 `memory.max`/`memory.low`

原文件 `vendor/github.com/opencontainers/cgroups/fs2/memory.go` L21-78：
```go
func numToStr(value int64) string {
	switch value {
	case 0:
		return ""
	case -1:
		return "max"
	}
	return strconv.FormatInt(value, 10)
}

func isMemorySet(r *cgroups.Resources) bool {
	return r.MemoryReservation != 0 || r.Memory != 0 || r.MemorySwap != 0
}

func setMemory(dirPath string, r *cgroups.Resources) error {
	if !isMemorySet(r) {
		return nil
	}

	if err := CheckMemoryUsage(dirPath, r); err != nil {
		return err
	}

	swap, err := cgroups.ConvertMemorySwapToCgroupV2Value(r.MemorySwap, r.Memory)
	if err != nil {
		return err
	}
	swapStr := numToStr(swap)
	if swapStr == "" && swap == 0 && r.MemorySwap > 0 {
		// memory and memorySwap set to the same value -- disable swap
		swapStr = "0"
	}
	// never write empty string to `memory.swap.max`, it means set to 0.
	if swapStr != "" {
		if err := cgroups.WriteFile(dirPath, "memory.swap.max", swapStr); err != nil {
			// If swap is not enabled, silently ignore setting to max or disabling it.
			if !(errors.Is(err, os.ErrNotExist) && (swapStr == "max" || swapStr == "0")) { //nolint:staticcheck // Ignore "QF1001: could apply De Morgan's law".
				return err
			}
		}
	}

	if val := numToStr(r.Memory); val != "" {
		if err := cgroups.WriteFile(dirPath, "memory.max", val); err != nil {
			return err
		}
	}

	// cgroup.Resources.KernelMemory is ignored

	if val := numToStr(r.MemoryReservation); val != "" {
		if err := cgroups.WriteFile(dirPath, "memory.low", val); err != nil {
			return err
		}
	}

	return nil
}
```

`numToStr` 把 0 转为空字符串（不写）、-1 转为 `max`。`setMemory` 先按需做内存使用检查，再用 `ConvertMemorySwapToCgroupV2Value` 换算 swap；当 memory 与 memorySwap 相等时写 `0` 禁用 swap。若宿主未启用 swap，写入 `max` 或 `0` 遇到的 `ENOENT` 被静默忽略。随后分别写 `memory.max` 与 `memory.low`，其中 `KernelMemory` 在 v2 被忽略。

### 11. 设备 eBPF 程序替换与旧过滤器清理

原文件 `vendor/github.com/opencontainers/cgroups/devices/ebpf_linux.go` L367-430：
```go
func loadAttachCgroupDeviceFilter(insts bpfInstructions, license string, dirFd int) error {
	// Increase `ulimit -l` limit to avoid BPF_PROG_LOAD error (#2167).
	// This limit is not inherited into the container.
	memlockLimit := &unix.Rlimit{
		Cur: unix.RLIM_INFINITY,
		Max: unix.RLIM_INFINITY,
	}
	_ = unix.Setrlimit(unix.RLIMIT_MEMLOCK, memlockLimit)

	// Get the list of existing programs.
	oldFds, err := findAttachedCgroupDeviceFilters(dirFd)
	if err != nil {
		return err
	}
	defer func() {
		for _, fd := range oldFds {
			unix.Close(fd)
		}
	}()

	useReplaceProg := haveBpfProgReplace() && len(oldFds) == 1

	// Generate new program.
	progFd, err := bpfProgLoad(insts, license)
	if err != nil {
		return fmt.Errorf("failed to call BPF_PROG_LOAD: %w", err)
	}
	// Once the program is attached, the kernel keeps it alive via the cgroup
	// attachment, so we no longer need our own fd; we also don't need it if the
	// attach below fails. Either way, close it on return.
	defer unix.Close(progFd)

	// If there is only one old program, we can just replace it directly.
	replaceFd := -1
	attachFlags := uint32(unix.BPF_F_ALLOW_MULTI)
	if useReplaceProg {
		replaceFd = oldFds[0]
		attachFlags |= unix.BPF_F_REPLACE
	}
	err = bpfProgAttach(dirFd, progFd, attachFlags, replaceFd)
	if err != nil {
		return fmt.Errorf("failed to call BPF_PROG_ATTACH: %w", err)
	}

	if !useReplaceProg {
		// If there was more than one old program, give a warning (since this
		// really shouldn't happen with runc-managed cgroups) and then detach
		// all the old programs.
		if len(oldFds) > 1 {
			// NOTE: Ideally this should be a warning but it turns out that
			//       systemd-managed cgroups trigger this warning (apparently
			//       systemd doesn't delete old non-systemd programs when
			//       setting properties).
			logrus.Infof("found more than one filter (%d) attached to a cgroup -- removing extra filters!", len(oldFds))
		}
		for _, oldFd := range oldFds {
			err = bpfProgDetach(dirFd, oldFd)
			if err != nil {
				return fmt.Errorf("failed to call BPF_PROG_DETACH (BPF_CGROUP_DEVICE) on old filter program: %w", err)
			}
		}
	}
	return nil
}
```

加载设备程序前先把 `RLIMIT_MEMLOCK` 设为无限制避免加载失败；查找 cgroup 上已附加的旧设备过滤器。若支持 `BPF_F_REPLACE` 且恰有一个旧程序，则带 `BPF_F_REPLACE` 直接替换；否则以 `BPF_F_ALLOW_MULTI` 附加新程序，再逐个 detach 旧程序（多于一个时记录信息日志）。这保证最终只保留新规则，同时兼容 systemd 预先附加过滤器的场景。

## 三、systemd cgroup v2 驱动

### 12. 将资源限制翻译为 systemd 单元属性

原文件 `vendor/github.com/opencontainers/cgroups/systemd/v2.go` L244-334：
```go
func genV2ResourcesProperties(dirPath string, r *cgroups.Resources, cm *dbusConnManager) ([]systemdDbus.Property, error) {
	// We need this check before setting systemd properties, otherwise
	// the container is OOM-killed and the systemd unit is removed
	// before we get to fsMgr.Set().
	if err := fs2.CheckMemoryUsage(dirPath, r); err != nil {
		return nil, err
	}

	var properties []systemdDbus.Property

	// NOTE: This is of questionable correctness because we insert our own
	//       devices eBPF program later. Two programs with identical rules
	//       aren't the end of the world, but it is a bit concerning. However
	//       it's unclear if systemd removes all eBPF programs attached when
	//       doing SetUnitProperties...
	deviceProperties, err := generateDeviceProperties(r, cm)
	if err != nil {
		return nil, err
	}
	properties = append(properties, deviceProperties...)

	if r.Memory != 0 {
		properties = append(properties,
			newProp("MemoryMax", uint64(r.Memory)))
	}
	if r.MemoryReservation != 0 {
		properties = append(properties,
			newProp("MemoryLow", uint64(r.MemoryReservation)))
	}

	swap, err := cgroups.ConvertMemorySwapToCgroupV2Value(r.MemorySwap, r.Memory)
	if err != nil {
		return nil, err
	}
	if swap != 0 || r.MemorySwap > 0 {
		// swap == 0 && r.MemorySwap > 0: memory and memorySwap
		// set to the same value -- disable swap.
		properties = append(properties,
			newProp("MemorySwapMax", uint64(swap)))
	}

	idleSet := false
	// The logic here is the same as in shouldSetCPUIdle.
	if r.CPUIdle != nil && *r.CPUIdle == 1 && systemdVersion(cm) >= cpuIdleSupportedVersion {
		properties = append(properties,
			newProp("CPUWeight", uint64(0)))
		idleSet = true
	}
	if r.CpuWeight != 0 {
		if idleSet {
			// Ignore CpuWeight if CPUIdle is already set.
			logrus.Warn("unable to apply both CPUWeight and CpuIdle to systemd, ignoring CPUWeight")
		} else {
			properties = append(properties,
				newProp("CPUWeight", r.CpuWeight))
		}
	}

	addCPUQuota(cm, &properties, &r.CpuQuota, r.CpuPeriod)

	if r.PidsLimit != nil {
		var tasksMax uint64
		if limit := *r.PidsLimit; limit < 0 {
			tasksMax = math.MaxUint64 // "infinity"
		} else if limit == 0 {
			tasksMax = 1 // systemd does not accept "0" for TasksMax
		} else {
			tasksMax = uint64(limit)
		}
		properties = append(properties,
			newProp("TasksMax", tasksMax))
	}

	err = addCpuset(cm, &properties, r.CpusetCpus, r.CpusetMems)
	if err != nil {
		return nil, err
	}

	// ignore r.KernelMemory

	// convert Resources.Unified map to systemd properties
	if r.Unified != nil {
		unifiedProps, err := unifiedResToSystemdProps(cm, r.Unified)
		if err != nil {
			return nil, err
		}
		properties = append(properties, unifiedProps...)
	}

	return properties, nil
}
```

`genV2ResourcesProperties` 在设置单元属性前先做内存使用检查，避免容器先被 OOM 杀掉导致单元消失。随后生成设备属性，并依次转换内存上限、预留、swap、CPUIdle 与 CPUWeight 冲突处理、CPU 配额、TasksMax（负值映射为 `MaxUint64`，0 映射为 1 以符合 systemd 约束）、cpuset 与 `Unified` 映射；`KernelMemory` 被忽略。统一键在转换为 systemd 属性时受支持列表约束。

### 13. systemd 单元创建：slice 默认值、代理属性与 OOM 策略

原文件 `vendor/github.com/opencontainers/cgroups/systemd/v2.go` L336-421：
```go
func (m *UnifiedManager) Apply(pid int) error {
	var (
		c          = m.cgroups
		unitName   = getUnitName(c)
		properties []systemdDbus.Property
	)

	slice := "system.slice"
	if m.cgroups.Rootless {
		slice = "user.slice"
	}
	if c.Parent != "" {
		slice = c.Parent
	}

	properties = append(properties, systemdDbus.PropDescription("libcontainer container "+c.Name))

	if strings.HasSuffix(unitName, ".slice") {
		// If we create a slice, the parent is defined via a Wants=.
		properties = append(properties, systemdDbus.PropWants(slice))
	} else {
		// Otherwise it's a scope, which we put into a Slice=.
		properties = append(properties, systemdDbus.PropSlice(slice))
		// Assume scopes always support delegation (supported since systemd v218).
		properties = append(properties, newProp("Delegate", true))
	}

	// only add pid if its valid, -1 is used w/ general slice creation.
	if pid != -1 {
		properties = append(properties, newProp("PIDs", []uint32{uint32(pid)}))
	}

	// Always enable accounting, this gets us the same behaviour as the fs implementation,
	// plus the kernel has some problems with joining the memory cgroup at a later time.
	properties = append(properties,
		newProp("MemoryAccounting", true),
		newProp("CPUAccounting", true),
		newProp("IOAccounting", true),
		newProp("TasksAccounting", true),
	)

	// Assume DefaultDependencies= will always work (the check for it was previously broken.)
	properties = append(properties,
		newProp("DefaultDependencies", false))

	properties = append(properties, c.SystemdProps...)

	// OOMPolicy must be set at unit creation time, systemd does not allow
	// changing it on a running scope for some reason despite the kernel allowing so
	// so we do this here in Apply() instead of Set()
	if c.Resources != nil {
		if v, ok := c.Resources.Unified["memory.oom.group"]; ok {
			if systemdVersion(m.dbus) >= oomPolicySupportedVersion {
				value, err := strconv.ParseUint(v, 10, 64)
				if err != nil {
					return fmt.Errorf("unified resource %q value conversion error: %w", "memory.oom.group", err)
				}

				switch value {
				case 0:
					properties = append(properties, newProp("OOMPolicy", "continue"))
				case 1:
					properties = append(properties, newProp("OOMPolicy", "kill"))
				default:
					logrus.Debugf("don't know how to convert memory.oom.group=%d; skipping (will still be applied to cgroupfs)", value)
				}
			}
		}
	}

	if err := startUnit(m.dbus, unitName, properties, pid == -1); err != nil {
		return fmt.Errorf("unable to start unit %q (properties %+v): %w", unitName, properties, err)
	}

	if err := fs2.CreateCgroupPath(m.path, m.cgroups); err != nil {
		return err
	}

	if c.OwnerUID != nil {
		if err := delegate.Chown(m.path, *c.OwnerUID); err != nil {
			return err
		}
	}

	return nil
}
```

`UnifiedManager.Apply` 默认把非 rootless 容器放入 `system.slice`，rootless 放入 `user.slice`；若配置指定 `Parent` 则以之为 slice。scope 单元设置 `Slice=` 与 `Delegate=true`，slice 单元设置 `Wants=`；有有效 PID 时加入 `PIDs`，并始终启用 CPU、IO、Memory 与 Tasks 统计，关闭默认依赖。`memory.oom.group` 在单元创建时转换为 `OOMPolicy`；`SystemdProps` 追加后启动单元，再创建 cgroup 路径并按需 chown。

## 四、容器启动、进程与同步协议

### 14. 容器 `start`：拒绝 SkipDevices、rootless 附加组，关闭未预期 fd

原文件 `libcontainer/container_linux.go` L296-386：
```go
func (c *Container) postStart() (retErr error) {
	if !c.config.HasHook(configs.Poststart) {
		return nil
	}

	defer func() {
		if retErr != nil {
			// A poststart hook failed; kill the container.
			if err := c.signal(unix.SIGKILL); err != nil && !errors.Is(err, ErrNotRunning) {
				logrus.WithError(err).Warn("kill after failed poststart")
			}
			// We're still init's parent so wait is required.
			_, _ = c.initProcess.wait()
		}
	}()

	s, err := c.currentOCIState()
	if err != nil {
		return err
	}
	return c.config.Hooks.Run(configs.Poststart, s)
}

func (c *Container) start(process *Process) (retErr error) {
	if c.config.Cgroups.Resources.SkipDevices {
		return errors.New("can't start container with SkipDevices set")
	}

	if c.config.RootlessEUID && len(process.AdditionalGroups) > 0 {
		// We cannot set any additional groups in a rootless container
		// and thus we bail if the user asked us to do so.
		return errors.New("cannot set any additional groups in a rootless container")
	}

	if process.Init {
		if c.initProcessStartTime != 0 {
			return errors.New("container already has init process")
		}
		if err := c.createExecFifo(); err != nil {
			return err
		}
		defer func() {
			if retErr != nil {
				c.deleteExecFifo()
			}
		}()
	}

	parent, err := c.newParentProcess(process)
	if err != nil {
		return fmt.Errorf("unable to create new parent process: %w", err)
	}
	// We do not need the cloned binaries once the process is spawned.
	defer process.closeClonedExes()

	// Before starting "runc init", mark all non-stdio open files as O_CLOEXEC
	// to make sure we don't leak any files into "runc init". Any files to be
	// passed to "runc init" through ExtraFiles will get dup2'd by the Go
	// runtime and thus their O_CLOEXEC flag will be cleared. This is some
	// additional protection against attacks like CVE-2024-21626, by making
	// sure we never leak files to "runc init" we didn't intend to.
	if err := utils.CloseExecFrom(3); err != nil {
		return fmt.Errorf("unable to mark non-stdio fds as cloexec: %w", err)
	}

	if logsDone := parent.forwardChildLogs(); logsDone != nil {
		defer func() {
			// Wait for log forwarder to finish. This depends on
			// runc init closing the _LIBCONTAINER_LOGPIPE log fd.
			err := <-logsDone
			if err != nil {
				// runc init errors are important; make sure retErr has them.
				err = fmt.Errorf("runc init error(s): %w", err)
				if retErr != nil {
					retErr = fmt.Errorf("%w; %w", retErr, err)
				} else {
					retErr = err
				}
			}
		}()
	}

	if err := parent.start(); err != nil {
		return fmt.Errorf("unable to start container process: %w", err)
	}

	if process.Init {
		c.fifo.Close()
	}
	return nil
}
```

`postStart` 仅在存在 poststart 钩子时运行，若钩子失败会向容器发 `SIGKILL` 并等待 init，避免容器在钩子失败后继续运行。`start` 拒绝带 `SkipDevices` 的配置以及 rootless 下的附加组，创建并清理 exec FIFO 后构造父进程；在启动 `runc init` 前把 3 号以上描述符全部标记 close-on-exec，转发子进程日志，最后调用 `parent.start()` 并关闭 FIFO 写端。

### 15. `newInitConfig`：容器配置为底、进程属性覆盖

原文件 `libcontainer/container_linux.go` L680-741：
```go
func (c *Container) newInitConfig(process *Process) *initConfig {
	// Set initial properties. For those properties that exist
	// both in the container config and the process, use the ones
	// from the container config first, and override them later.
	cfg := &initConfig{
		Config:           c.config,
		Args:             process.Args,
		Env:              process.Env,
		UID:              process.UID,
		GID:              process.GID,
		AdditionalGroups: process.AdditionalGroups,
		Cwd:              process.Cwd,
		Capabilities:     c.config.Capabilities,
		PassedFilesCount: len(process.ExtraFiles),
		ContainerID:      c.ID(),
		NoNewPrivileges:  c.config.NoNewPrivileges,
		AppArmorProfile:  c.config.AppArmorProfile,
		ProcessLabel:     c.config.ProcessLabel,
		Rlimits:          c.config.Rlimits,
		IOPriority:       c.config.IOPriority,
		Scheduler:        c.config.Scheduler,
		CPUAffinity:      c.config.ExecCPUAffinity,
		CreateConsole:    process.ConsoleSocket != nil,
		ConsoleWidth:     process.ConsoleWidth,
		ConsoleHeight:    process.ConsoleHeight,
	}

	// Overwrite config properties with ones from process.

	if process.Capabilities != nil {
		cfg.Capabilities = process.Capabilities
	}
	if process.NoNewPrivileges != nil {
		cfg.NoNewPrivileges = *process.NoNewPrivileges
	}
	if process.AppArmorProfile != "" {
		cfg.AppArmorProfile = process.AppArmorProfile
	}
	if process.Label != "" {
		cfg.ProcessLabel = process.Label
	}
	if len(process.Rlimits) > 0 {
		cfg.Rlimits = process.Rlimits
	}
	if process.IOPriority != nil {
		cfg.IOPriority = process.IOPriority
	}
	if process.Scheduler != nil {
		cfg.Scheduler = process.Scheduler
	}
	if process.CPUAffinity != nil {
		cfg.CPUAffinity = process.CPUAffinity
	}

	// Set misc properties.

	if cgroups.IsCgroup2UnifiedMode() {
		cfg.Cgroup2Path = c.cgroupManager.Path("")
	}

	return cfg
}
```

`newInitConfig` 以容器级配置为默认值，复制进程参数、环境、UID/GID、附加组、工作目录、`PassedFilesCount`、容器 ID、能力、`noNewPrivileges`、AppArmor、SELinux 标签、rlimit、IO、调度与 CPU 亲和性；随后在进程侧显式设置时覆盖这些字段。若宿主机是 cgroup v2 统一模式，还把 cgroup 管理器根路径写入 `Cgroup2Path` 供挂载 `/sys/fs/cgroup` 使用。

### 16. init 进程启动准备：cgroup 加入、失败清理与网络/console 初始化

原文件 `libcontainer/process_linux.go` L789-840：
```go
func (p *initProcess) start() (retErr error) {
	defer p.comm.closeParent()
	err := p.cmd.Start()
	p.process.ops = p
	// close the child-side of the pipes (controlled by child)
	p.comm.closeChild()
	if err != nil {
		p.process.ops = nil
		return fmt.Errorf("unable to start init: %w", err)
	}

	defer func() {
		if retErr != nil {
			// Find out if init is killed by the kernel's OOM killer.
			// Get the count before killing init as otherwise cgroup
			// might be removed by systemd.
			oom, err := p.manager.OOMKillCount()
			if err != nil {
				logrus.WithError(err).Warn("unable to get oom kill count")
			} else if oom > 0 {
				// Does not matter what the particular error was,
				// its cause is most probably OOM, so report that.
				const oomError = "container init was OOM-killed (memory limit too low?)"

				if logrus.GetLevel() >= logrus.DebugLevel {
					// Only show the original error if debug is set,
					// as it is not generally very useful.
					retErr = fmt.Errorf(oomError+": %w", retErr)
				} else {
					retErr = errors.New(oomError)
				}
			}

			// Terminate the process to ensure we can remove cgroups.
			if err := ignoreTerminateErrors(p.terminate()); err != nil {
				logrus.WithError(err).Warn("unable to terminate initProcess")
			}

			_ = p.manager.Destroy()
			if p.intelRdtManager != nil {
				_ = p.intelRdtManager.Destroy()
			}
		}
	}()

	// Do this before syncing with child so that no children can escape the
	// cgroup. We don't need to worry about not doing this and not being root
	// because we'd be using the rootless cgroup manager in that case.
	if err := p.manager.Apply(p.pid()); err != nil {
		if errors.Is(err, cgroups.ErrRootless) {
			// ErrRootless is to be ignored except when
			// the container doesn't have private pidns.
```

`initProcess.start` 设置 defer 失败清理：查询 OOM 击杀计数、终止进程、销毁 cgroup 与 Intel RDT 等。启动后尽早调用 `manager.Apply(pid)` 把 init 放入目标 cgroup，避免后续创建的子进程逃出资源限制；rootless 且无私有 PID 命名空间时该类错误只警告（该段在后续行继续说明 rootless 细节）。随后恢复最终 CPU 亲和性、设置 Intel RDT、初始化 bootstrap 并获取子 PID。

### 17. init 侧同步循环：挂载 fd 请求、seccomp fd 交接与状态落盘

原文件 `libcontainer/process_linux.go` L906-980：
```go
	// initConfig.SpecState is only needed to run hooks that are executed
	// inside a container, i.e. CreateContainer and StartContainer.
	if p.config.Config.HasHook(configs.CreateContainer, configs.StartContainer) {
		p.config.SpecState, err = p.container.currentOCIState()
		if err != nil {
			return fmt.Errorf("error getting current state: %w", err)
		}
	}

	if err := utils.WriteJSON(p.comm.initSockParent, p.config); err != nil {
		return fmt.Errorf("error sending config to init process: %w", err)
	}

	var seenProcReady bool
	ierr := parseSync(p.comm.syncSockParent, func(sync *syncT) error {
		switch sync.Type {
		case procMountPlease:
			if mountRequest == nil {
				return fmt.Errorf("cannot fulfil mount requests as a rootless user")
			}
			var m *configs.Mount
			if sync.Arg == nil {
				return fmt.Errorf("sync %q is missing an argument", sync.Type)
			}
			if err := json.Unmarshal(*sync.Arg, &m); err != nil {
				return fmt.Errorf("sync %q passed invalid mount arg: %w", sync.Type, err)
			}
			mnt, err := mountRequest(m)
			if err != nil {
				return fmt.Errorf("failed to fulfil mount request: %w", err)
			}
			defer mnt.file.Close()

			arg, err := json.Marshal(mnt)
			if err != nil {
				return fmt.Errorf("sync %q failed to marshal mountSource: %w", sync.Type, err)
			}
			argMsg := json.RawMessage(arg)
			if err := doWriteSync(p.comm.syncSockParent, syncT{
				Type: procMountFd,
				Arg:  &argMsg,
				File: mnt.file,
			}); err != nil {
				return err
			}
		case procSeccomp:
			if p.config.Config.Seccomp.ListenerPath == "" {
				return errors.New("seccomp listenerPath is not set")
			}
			var srcFd int
			if sync.Arg == nil {
				return fmt.Errorf("sync %q is missing an argument", sync.Type)
			}
			if err := json.Unmarshal(*sync.Arg, &srcFd); err != nil {
				return fmt.Errorf("sync %q passed invalid fd arg: %w", sync.Type, err)
			}
			seccompFd, err := pidGetFd(p.pid(), srcFd)
			if err != nil {
				return fmt.Errorf("sync %q get fd %d from child failed: %w", sync.Type, srcFd, err)
			}
			defer seccompFd.Close()
			// We have a copy, the child can keep working. We don't need to
			// wait for the seccomp notify listener to get the fd before we
			// permit the child to continue because the child will happily wait
			// for the listener if it hits SCMP_ACT_NOTIFY.
			if err := writeSync(p.comm.syncSockParent, procSeccompDone); err != nil {
				return err
			}

			s, err := p.container.currentOCIState()
			if err != nil {
				return err
			}

			// initProcessStartTime hasn't been set yet.
```

需要运行容器内钩子时先构造 OCI 状态并把配置 JSON 写给 init。随后进入同步循环：收到 `procMountPlease` 时（只在非 rootless 且有挂载源线程）由父进程按请求打开或克隆挂载并回传 `procMountFd` 及文件描述符；收到 `procSeccomp` 时用 `pidfd_getfd` 从子进程复制 seccomp 监听 fd，回复 `procSeccompDone`，再构造 `ContainerProcessState` 发送给监听代理。父进程通过 `SCM_RIGHTS` 传递描述符。

### 18. init 侧同步循环：`procReady` 写状态与 `procRun`、`procHooks`

原文件 `libcontainer/process_linux.go` L1020-1074：
```go
			}
			p.container.initProcessStartTime = state.InitProcessStartTime

			// Sync with child.
			if err := writeSync(p.comm.syncSockParent, procRun); err != nil {
				return err
			}
		case procHooks:
			// Setup cgroup before prestart hook, so that the prestart hook could apply cgroup permissions.
			if err := p.manager.Set(p.config.Config.Cgroups.Resources); err != nil {
				return fmt.Errorf("error setting cgroup config for procHooks process: %w", err)
			}
			if p.intelRdtManager != nil {
				if err := p.intelRdtManager.Set(p.config.Config); err != nil {
					return fmt.Errorf("error setting Intel RDT config for procHooks process: %w", err)
				}
			}
			if p.config.Config.HasHook(configs.Prestart, configs.CreateRuntime) {
				s, err := p.container.currentOCIState()
				if err != nil {
					return err
				}
				// initProcessStartTime hasn't been set yet.
				s.Pid = p.cmd.Process.Pid
				s.Status = specs.StateCreating
				hooks := p.config.Config.Hooks

				if err := hooks.Run(configs.Prestart, s); err != nil {
					return err
				}
				if err := hooks.Run(configs.CreateRuntime, s); err != nil {
					return err
				}
			}
			// Sync with child.
			if err := writeSync(p.comm.syncSockParent, procHooksDone); err != nil {
				return err
			}
		default:
			return errors.New("invalid JSON payload from child")
		}
		return nil
	})

	if err := p.comm.syncSockParent.Shutdown(unix.SHUT_WR); err != nil && ierr == nil {
		return err
	}
	if !seenProcReady && ierr == nil {
		ierr = errors.New("procReady not received")
	}
	if ierr != nil {
		return fmt.Errorf("error during container init: %w", ierr)
	}
	return nil
}
```

在 `procReady` 分支中，父进程确认 rlimit 已设置后生成 `created` 状态、调用 `updateState` 写 `state.json`，再回复 `procRun` 允许 init 继续执行。`procHooks` 分支在运行 prestart/createRuntime 钩子前先设置 cgroup 与 Intel RDT 限制，使钩子看到最终资源限制；循环结束后检查是否必须见过 `procReady`，否则视为初始化失败。

### 19. 父子同步协议的消息类型与文件描述符标志

原文件 `libcontainer/sync.go` L18-64：
```go
// Constants that are used for synchronisation between the parent and child
// during container setup. They come in pairs (with procError being a generic
// response which is followed by an &initError).
//
//	     [  child  ] <-> [   parent   ]
//
//	procMountPlease      --> [open(2) or open_tree(2) and configure mount]
//	  Arg: configs.Mount
//	                     <-- procMountFd
//	                           file: mountfd
//
//	procSeccomp         --> [forward fd to listenerPath]
//	  file: seccomp fd
//	                    --- no return synchronisation
//
//	procHooks --> [run hooks]
//	          <-- procHooksDone
//
//	procReady --> [final setup]
//	          <-- procRun
//
//	procSeccomp --> [grab seccomp fd with pidfd_getfd()]
//	            <-- procSeccompDone
const (
	procError       syncType = "procError"
	procReady       syncType = "procReady"
	procRun         syncType = "procRun"
	procHooks       syncType = "procHooks"
	procHooksDone   syncType = "procHooksDone"
	procMountPlease syncType = "procMountPlease"
	procMountFd     syncType = "procMountFd"
	procSeccomp     syncType = "procSeccomp"
	procSeccompDone syncType = "procSeccompDone"
)

type syncFlags int

const (
	syncFlagHasFd syncFlags = (1 << iota)
)

type syncT struct {
	Type  syncType         `json:"type"`
	Flags syncFlags        `json:"flags"`
	Arg   *json.RawMessage `json:"arg,omitempty"`
	File  *os.File         `json:"-"` // passed oob through SCM_RIGHTS
}
```

注释图完整画出父子间同步流程：`procMountPlease` 携带挂载配置，父进程回 `procMountFd` 并附带挂载 fd；`procSeccomp` 传递 seccomp fd（图中还保留 pidfd_getfd 路径的旧示意）；`procHooks` 等待 `procHooksDone`；`procReady` 等待 `procRun`。`syncT` 用 JSON 描述类型、标志与可选参数，文件不放入 JSON，而是通过 `syncFlagHasFd` 标记后用 `SCM_RIGHTS` 带外传递。

### 20. 同步读写实现：`SCM_RIGHTS` 发送接收与错误解码

原文件 `libcontainer/sync.go` L90-159：
```go
func doWriteSync(pipe *syncSocket, sync syncT) error {
	sync.Flags &= ^syncFlagHasFd
	if sync.File != nil {
		sync.Flags |= syncFlagHasFd
	}
	logrus.Debugf("writing sync %s", sync)
	data, err := json.Marshal(sync)
	if err != nil {
		return fmt.Errorf("marshal sync %v: %w", sync.Type, err)
	}
	if _, err := pipe.WritePacket(data); err != nil {
		return fmt.Errorf("writing sync %v: %w", sync.Type, err)
	}
	if sync.Flags&syncFlagHasFd != 0 {
		logrus.Debugf("writing sync file %s", sync)
		if err := cmsg.SendFile(pipe.File(), sync.File); err != nil {
			return fmt.Errorf("sending file after sync %q: %w", sync.Type, err)
		}
	}
	return nil
}

func writeSync(pipe *syncSocket, sync syncType) error {
	return doWriteSync(pipe, syncT{Type: sync})
}

func writeSyncArg(pipe *syncSocket, sync syncType, arg any) error {
	argJSON, err := json.Marshal(arg)
	if err != nil {
		return fmt.Errorf("writing sync %v: marshal argument failed: %w", sync, err)
	}
	argJSONMsg := json.RawMessage(argJSON)
	return doWriteSync(pipe, syncT{Type: sync, Arg: &argJSONMsg})
}

func doReadSync(pipe *syncSocket) (syncT, error) {
	var sync syncT
	logrus.Debugf("reading sync")
	packet, err := pipe.ReadPacket()
	if err != nil {
		if errors.Is(err, io.EOF) {
			logrus.Debugf("sync pipe closed")
			return sync, err
		}
		return sync, fmt.Errorf("reading sync failed: %w", err)
	}
	if err := json.Unmarshal(packet, &sync); err != nil {
		return sync, fmt.Errorf("unmarshal sync failed: %w", err)
	}
	logrus.Debugf("read sync %s", sync)
	if sync.Type == procError {
		var ierr initError
		if sync.Arg == nil {
			return sync, errors.New("procError missing error payload")
		}
		if err := json.Unmarshal(*sync.Arg, &ierr); err != nil {
			return sync, fmt.Errorf("unmarshal procError failed: %w", err)
		}
		return sync, &ierr
	}
	if sync.Flags&syncFlagHasFd != 0 {
		logrus.Debugf("reading sync file %s", sync)
		file, err := cmsg.RecvFile(pipe.File())
		if err != nil {
			return sync, fmt.Errorf("receiving fd from sync %v failed: %w", sync.Type, err)
		}
		sync.File = file
	}
	return sync, nil
}
```

`doWriteSync` 在存在文件时设置 `syncFlagHasFd`，先用 `WritePacket` 发送 JSON 数据包，再用 `cmsg.SendFile` 发送文件描述符。`doReadSync` 读取数据包并反序列化，若类型为 `procError` 则解析 `initError` 并直接作为 error 返回；若带文件标志则用 `cmsg.RecvFile` 接收 fd 挂回消息对象。协议对缺少参数、错误负载或 fd 接收失败都返回明确错误。

## 五、工厂、控制台、网络与状态

### 21. 容器工厂 `Create`：校验 ID 与配置、检查 cgroup 为空且未冻结

原文件 `libcontainer/factory_linux.go` L35-103：
```go
func Create(root, id string, config *configs.Config) (*Container, error) {
	if root == "" {
		return nil, errors.New("root not set")
	}
	if err := validateID(id); err != nil {
		return nil, err
	}
	if err := validate.Validate(config); err != nil {
		return nil, err
	}
	if err := os.MkdirAll(root, 0o700); err != nil {
		return nil, err
	}
	stateDir, err := securejoin.SecureJoin(root, id)
	if err != nil {
		return nil, err
	}
	if _, err := os.Stat(stateDir); err == nil {
		return nil, ErrExist
	} else if !errors.Is(err, os.ErrNotExist) {
		return nil, err
	}

	cm, err := manager.New(config.Cgroups)
	if err != nil {
		return nil, err
	}

	// Check that cgroup does not exist or empty (no processes).
	// Note for cgroup v1 this check is not thorough, as there are multiple
	// separate hierarchies, while both Exists() and GetAllPids() only use
	// one for "devices" controller (assuming others are the same, which is
	// probably true in almost all scenarios). Checking all the hierarchies
	// would be too expensive.
	if cm.Exists() {
		pids, err := cm.GetAllPids()
		// Reading PIDs can race with cgroups removal, so ignore ENOENT and ENODEV.
		if err != nil && !errors.Is(err, os.ErrNotExist) && !errors.Is(err, unix.ENODEV) {
			return nil, fmt.Errorf("unable to get cgroup PIDs: %w", err)
		}
		if len(pids) != 0 {
			return nil, fmt.Errorf("container's cgroup is not empty: %d process(es) found", len(pids))
		}
	}

	// Check that cgroup is not frozen. Do not use Exists() here
	// since in cgroup v1 it only checks "devices" controller.
	st, err := cm.GetFreezerState()
	if err != nil {
		return nil, fmt.Errorf("unable to get cgroup freezer state: %w", err)
	}
	if st == cgroups.Frozen {
		return nil, errors.New("container's cgroup unexpectedly frozen")
	}

	// Parent directory is already created above, so Mkdir is enough.
	if err := os.Mkdir(stateDir, 0o711); err != nil {
		return nil, err
	}
	c := &Container{
		id:              id,
		stateDir:        stateDir,
		config:          config,
		cgroupManager:   cm,
		intelRdtManager: intelrdt.NewManager(config, id, ""),
	}
	c.state = &stoppedState{c: c}
	return c, nil
}
```

`Create` 校验 root 非空、容器 ID 合法并通过 `validate.Validate`，创建权限为 `0700` 的状态根目录，再用 `SecureJoin` 得到状态目录并确认此前不存在。随后构造 cgroup 管理器；若目标 cgroup 已存在，要求其中没有 PID（读取 PID 时的 `ENOENT`/`ENODEV` 竞态被忽略）且 freezer 状态不是冻结，最后以 `0711` 创建状态目录并把容器初始状态设为 `stoppedState`。

### 22. 容器工厂 `Load` 与状态文件读取

原文件 `libcontainer/factory_linux.go` L108-172：
```go
func Load(root, id string) (*Container, error) {
	if root == "" {
		return nil, errors.New("root not set")
	}
	// when load, we need to check id is valid or not.
	if err := validateID(id); err != nil {
		return nil, err
	}
	stateDir, err := securejoin.SecureJoin(root, id)
	if err != nil {
		return nil, err
	}
	state, err := loadState(stateDir)
	if err != nil {
		return nil, err
	}
	r := &nonChildProcess{
		processPid:       state.InitProcessPid,
		processStartTime: state.InitProcessStartTime,
		fds:              state.ExternalDescriptors,
	}
	cm, err := manager.NewWithPaths(state.Config.Cgroups, state.CgroupPaths)
	if err != nil {
		return nil, err
	}
	c := &Container{
		initProcess:          r,
		initProcessStartTime: state.InitProcessStartTime,
		id:                   id,
		config:               &state.Config,
		cgroupManager:        cm,
		intelRdtManager:      intelrdt.NewManager(&state.Config, id, state.IntelRdtPath),
		stateDir:             stateDir,
		created:              state.Created,
	}
	c.state = &loadedState{c: c}
	if err := c.refreshState(); err != nil {
		return nil, err
	}
	return c, nil
}

func loadState(root string) (*State, error) {
	stateFilePath, err := securejoin.SecureJoin(root, stateFilename)
	if err != nil {
		return nil, err
	}
	f, err := os.Open(stateFilePath)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, ErrNotExist
		}
		return nil, err
	}
	defer f.Close()
	var state *State
	if err := json.NewDecoder(f).Decode(&state); err != nil {
		return nil, err
	}
	// Cgroup v1 fs manager expect Resources to never be nil.
	if state.Config.Cgroups.Resources == nil {
		state.Config.Cgroups.Resources = &cgroups.Resources{}
	}
	return state, nil
}
```

`Load` 校验 root 与 ID 后用 `SecureJoin` 定位状态目录，读取 `state.json`；它构造 `nonChildProcess` 保存 PID、启动时间与外部描述符，用保存的 cgroup 路径创建管理器，并把 Intel RDT 路径一并传入。容器初始状态为 `loadedState`，随后调用 `refreshState` 根据实际进程状态刷新。`loadState` 兼容旧状态文件，在 cgroup v1 下为空的 `Resources` 补一个空对象避免后续空指针。

### 23. 控制台：`TIOCGPTPEER` 与旧内核回退的 inode 校验

原文件 `libcontainer/console_linux.go` L51-94：
```go
func getPtyPeer(pty console.Console, unsafePeerPath string, flags int) (*os.File, error) {
	peer, err := linux.GetPtyPeer(pty.Fd(), unsafePeerPath, flags)
	if err == nil || !isPtyNoIoctlError(err) {
		return peer, err
	}

	// On pre-TIOCGPTPEER kernels (Linux < 4.13), we need to fallback to using
	// the /dev/pts/$n path generated using TIOCGPTN. We can do some validation
	// that the inode is correct because the Unix-98 pty has a consistent
	// numbering scheme for the device number of the peer.

	peerNum, err := unix.IoctlGetUint32(int(pty.Fd()), unix.TIOCGPTN)
	if err != nil {
		return nil, fmt.Errorf("get peer number of pty: %w", err)
	}
	//nolint:revive,staticcheck,nolintlint // ignore "don't use ALL_CAPS" warning // nolintlint is needed to work around the different lint configs
	const (
		UNIX98_PTY_SLAVE_MAJOR = 136 // from <linux/major.h>
	)
	wantPeerDev := unix.Mkdev(UNIX98_PTY_SLAVE_MAJOR, peerNum)

	// Use O_PATH to avoid opening a bad inode before we validate it.
	peerHandle, err := os.OpenFile(unsafePeerPath, unix.O_PATH|unix.O_CLOEXEC, 0)
	if err != nil {
		return nil, err
	}
	defer peerHandle.Close()

	if err := sys.VerifyInode(peerHandle, func(stat *unix.Stat_t, statfs *unix.Statfs_t) error {
		if statfs.Type != unix.DEVPTS_SUPER_MAGIC {
			return fmt.Errorf("pty peer handle is not on a real devpts mount: super magic is %#x", statfs.Type)
		}
		rdev := uint64(stat.Rdev) //nolint:unconvert // Rdev is uint32 on MIPS.
		if stat.Mode&unix.S_IFMT != unix.S_IFCHR || rdev != wantPeerDev {
			return fmt.Errorf("pty peer handle is not the real char device for pty %d: ftype %#x %d:%d",
				peerNum, stat.Mode&unix.S_IFMT, unix.Major(rdev), unix.Minor(rdev))
		}
		return nil
	}); err != nil {
		return nil, err
	}

	return pathrs.Reopen(peerHandle, flags)
}
```

`getPtyPeer` 优先调用 `linux.GetPtyPeer` 通过 `TIOCGPTPEER` 取得对端；若内核不支持该 ioctl，则退回到用 `TIOCGPTN` 获取从端编号，并计算 Unix98 pty 的预期设备号（主设备号 136）。回退路径先用 `O_PATH` 打开路径，再用 `VerifyInode` 检查其确实位于 `devpts` 文件系统且是字符设备、设备号匹配，然后才重开为请求的读写句柄，从而避免跟随被替换的符号链接。

### 24. 控制台：绑定挂载 `/dev/console` 与复制标准 IO

原文件 `libcontainer/console_linux.go` L140-166：
```go
func mountConsole(peerPty *os.File) error {
	console, err := os.OpenFile("/dev/console", unix.O_NOFOLLOW|unix.O_CREAT|unix.O_CLOEXEC, 0o666)
	if err != nil {
		return fmt.Errorf("create /dev/console mount target: %w", err)
	}
	defer console.Close()

	dstFd, closer := utils.ProcThreadSelfFd(console.Fd())
	defer closer()

	mntSrc := &mountSource{
		Type: mountSourcePlain,
		file: peerPty,
	}
	return mountViaFds(peerPty.Name(), mntSrc, "/dev/console", dstFd, "bind", unix.MS_BIND, "")
}

// dupStdio replaces stdio with the given peerPty.
func dupStdio(peerPty *os.File) error {
	for _, i := range []int{0, 1, 2} {
		if err := linux.Dup3(int(peerPty.Fd()), i, 0); err != nil {
			return err
		}
	}
	runtime.KeepAlive(peerPty)
	return nil
}
```

`mountConsole` 在容器 `/dev/console` 位置以 `O_CREAT|O_NOFOLLOW` 创建或打开文件，把伪终端对端绑定挂载到该路径上；`dupStdio` 使用 `dup3` 把标准输入、输出、错误依次复制到 0、1、2 号描述符，并带上 `O_CLOEXEC` 标志防止重复继承。两者用于把容器 init 的 stdio 连接到控制台对端。

### 25. 把宿主网络设备移入容器网络命名空间

原文件 `libcontainer/network_linux.go` L63-140：
```go
func devChangeNetNamespace(name, nsPath string, device configs.LinuxNetDevice) error {
	logrus.Debugf("attaching network device %s with attrs %+v to network namespace %s", name, device, nsPath)
	link, err := netlink.LinkByName(name)
	// recover same behavior on vishvananda/netlink@1.2.1 and do not fail when the kernel returns NLM_F_DUMP_INTR.
	if err != nil && !errors.Is(err, netlink.ErrDumpInterrupted) {
		return fmt.Errorf("link not found for interface %s on runtime namespace: %w", name, err)
	}

	// Set the interface link state to DOWN before modifying attributes like namespace or name.
	// This prevents potential conflicts or disruptions on the host network during the transition,
	// particularly if other host components depend on this specific interface or its properties.
	err = netlink.LinkSetDown(link)
	if err != nil {
		return fmt.Errorf("fail to set link down: %w", err)
	}

	// Get the existing IP addresses on the interface.
	addresses, err := netlink.AddrList(link, netlink.FAMILY_ALL)
	// recover same behavior on vishvananda/netlink@1.2.1 and do not fail when the kernel returns NLM_F_DUMP_INTR.
	if err != nil && !errors.Is(err, netlink.ErrDumpInterrupted) {
		return fmt.Errorf("fail to get ip addresses: %w", err)
	}

	// Do interface rename and namespace change in the same operation to avoid
	// possible conflicts with the interface name.
	// NLM_F_REQUEST: "It must be set on all request messages."
	// NLM_F_ACK: "Request for an acknowledgment on success."
	// netlink(7) man page: https://man7.org/linux/man-pages/man7/netlink.7.html
	flags := unix.NLM_F_REQUEST | unix.NLM_F_ACK
	req := nl.NewNetlinkRequest(unix.RTM_NEWLINK, flags)

	// Get a netlink socket in current namespace
	nlSock, err := nl.GetNetlinkSocketAt(netns.None(), netns.None(), unix.NETLINK_ROUTE)
	if err != nil {
		return fmt.Errorf("could not get network namespace handle: %w", err)
	}
	defer nlSock.Close()

	req.Sockets = map[int]*nl.SocketHandle{
		unix.NETLINK_ROUTE: {Socket: nlSock},
	}

	// Set the interface index.
	msg := nl.NewIfInfomsg(unix.AF_UNSPEC)
	msg.Index = int32(link.Attrs().Index)
	req.AddData(msg)

	// Set the interface name, also rename if requested.
	newName := name
	if device.Name != "" {
		newName = device.Name
	}
	nameData := nl.NewRtAttr(unix.IFLA_IFNAME, nl.ZeroTerminated(newName))
	req.AddData(nameData)

	// Get the new network namespace.
	ns, err := netns.GetFromPath(nsPath)
	if err != nil {
		return fmt.Errorf("could not get network namespace from path %s for network device %s : %w", nsPath, name, err)
	}
	defer ns.Close()

	val := nl.Uint32Attr(uint32(ns))
	attr := nl.NewRtAttr(unix.IFLA_NET_NS_FD, val)
	req.AddData(attr)

	_, err = req.Execute(unix.NETLINK_ROUTE, 0)
	// recover same behavior on vishvananda/netlink@1.2.1 and do not fail when the kernel returns NLM_F_DUMP_INTR.
	if err != nil && !errors.Is(err, netlink.ErrDumpInterrupted) {
		return fmt.Errorf("fail to move network device %s to network namespace %s: %w", name, nsPath, err)
	}

	// To avoid us the husle with goroutines when joining a netns,
	// we let the library create the socket in the namespace for us.
	nhNs, err := netlink.NewHandleAt(ns)
	if err != nil {
		return err
	}
```

`devChangeNetNamespace` 按名称找到宿主链接后先 `LinkSetDown` 并记录现有地址；随后构造单个 `RTM_NEWLINK` netlink 请求，同时写入新的 `IFLA_IFNAME` 与目标命名空间的 `IFLA_NET_NS_FD`，避免先改名再迁移产生名称冲突。请求通过当前命名空间的路由 netlink socket 发送，并容忍 `NLM_F_DUMP_INTR` 的旧内核行为；迁移后在新命名空间中重新添加原地址并启用接口。

### 26. 容器销毁：共享 PID 命名空间清理、cgroup 销毁与 poststop 钩子

原文件 `libcontainer/state_linux.go` L39-82：
```go
func destroy(c *Container) error {
	// Usually, when a container init is gone, all other processes in its
	// cgroup are killed by the kernel. This is not the case for a shared
	// PID namespace container, which may have some processes left after
	// its init is killed or exited.
	//
	// As the container without init process running is considered stopped,
	// and destroy is supposed to remove all the container resources, we need
	// to kill those processes here.
	if !c.config.Namespaces.IsPrivate(configs.NEWPID) {
		// Likely to fail when c.config.RootlessCgroups is true
		_ = signalAllProcesses(c.cgroupManager, unix.SIGKILL)
	}
	if err := c.cgroupManager.Destroy(); err != nil {
		return fmt.Errorf("unable to remove container's cgroup: %w", err)
	}
	if c.intelRdtManager != nil {
		if err := c.intelRdtManager.Destroy(); err != nil {
			return fmt.Errorf("unable to remove container's IntelRDT group: %w", err)
		}
	}
	if err := os.RemoveAll(c.stateDir); err != nil {
		return fmt.Errorf("unable to remove container state dir: %w", err)
	}
	c.initProcess = nil
	err := runPoststopHooks(c)
	c.state = &stoppedState{c: c}
	return err
}

func runPoststopHooks(c *Container) error {
	hooks := c.config.Hooks
	if hooks == nil {
		return nil
	}

	s, err := c.currentOCIState()
	if err != nil {
		return err
	}
	s.Status = specs.StateStopped

	return hooks.Run(configs.Poststop, s)
}
```

`destroy` 处理 init 已退出但容器内仍有残留进程的情形：若 PID 命名空间不是私有的（共享宿主或其它 PID 命名空间），先向 cgroup 中所有进程发送 `SIGKILL`；随后销毁 cgroup 与 Intel RDT、删除状态目录并清空 init 进程引用。最后运行 `poststop` 钩子并把状态置为 `stoppedState`；钩子错误会在资源清理之后返回。
