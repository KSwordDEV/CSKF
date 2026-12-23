# 拆解注释 03：capabilities、LSM 与 seccomp 边界

本篇围绕 runc 标签 `v1.6.1`（annotated tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交日期 2026-12-18）的能力集加载与应用、AppArmor、SELinux、seccomp 规则与补丁、init 收尾流程，节选 26 处上游原文并逐段说明。全部路径相对归档目录 `上游原文/runc-v1.6.1/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行、无 CR。全部内容为静态阅读，未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs 或任何依赖，未运行任何容器、钩子、检查点恢复或测试；本专题结论未执行、未实测。

相关页面：[拆解注释索引](README.md)、[专题主文](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)。

## 一、capabilities 构造与内核能力集

### 1. 构造能力集时对未知或不可用能力仅告警

原文件 `libcontainer/capabilities/capabilities.go` L50-75：
```go
func New(capConfig *configs.Capabilities) (*Caps, error) {
	var c Caps
	if capConfig == nil {
		return &c, nil
	}

	_, err := capMap()
	if err != nil {
		return nil, err
	}
	unknownCaps := make(map[string]struct{})
	c.caps = map[capability.CapType][]capability.Cap{
		capability.BOUNDING:    capSlice(capConfig.Bounding, unknownCaps),
		capability.EFFECTIVE:   capSlice(capConfig.Effective, unknownCaps),
		capability.INHERITABLE: capSlice(capConfig.Inheritable, unknownCaps),
		capability.PERMITTED:   capSlice(capConfig.Permitted, unknownCaps),
		capability.AMBIENT:     capSlice(capConfig.Ambient, unknownCaps),
	}
	if c.pid, err = capability.NewPid2(0); err != nil {
		return nil, err
	}
	if len(unknownCaps) > 0 {
		logrus.Warn("ignoring unknown or unavailable capabilities: ", slices.Sorted(maps.Keys(unknownCaps)))
	}
	return &c, nil
}
```

`New` 把配置中的能力名称映射到内核编号并记录到对应组。若名称无法识别、内核不支持某能力，或当前用户没有权限设置某些能力，代码不会立即失败，而是记录警告并在后续应用阶段按能力分组处理。这种宽松策略保持对不同内核能力版本的兼容，但也意味着配置中的部分能力可能被静默忽略。

### 2. 用 `PR_CAPBSET_READ` 判断能力是否有效

原文件 `vendor/github.com/moby/sys/capability/capability_linux.go` L28-34：
```go
func capValid(c Cap) (bool, error) {
	err := prctl(syscall.PR_CAPBSET_READ, uintptr(c), 0)
	if errors.Is(err, syscall.EINVAL) {
		return false, nil
	}
	return err == nil, err
}
```

`capValid` 对给定能力编号调用 `prctl(PR_CAPBSET_READ)`：内核返回 `EINVAL` 表示该能力编号不受支持，函数返回 false 且无错误；其他错误向上返回；成功则有效。后续查找内核最高能力编号以及能力包校验都依赖这一探测方式，而无需硬编码某个版本的最后一个能力。

### 3. 查找内核支持的最高能力编号

原文件 `vendor/github.com/moby/sys/capability/capability_linux.go` L45-95：
```go
func findLastCap() (Cap, error) {
	// Based on the fact Go 1.24+ supports Linux >= 3.2, and
	//   - CAP_WAKE_ALARM (35) was added in 3.0;
	//   - CAP_CHECKPOINT_RESTORE (40) was added in 5.9, and it is
	//     the last added capability as of October 2026 (Linux 7.3);
	//
	// the last capability is at least minLastCap, and most probably
	// lastKnownCap (but newer kernels may have more).
	//
	// maxLastCap is the highest capability which can be represented
	// by the kernel capability ABI v3 (two 32-bit words per set).
	const (
		minLastCap   = CAP_WAKE_ALARM
		lastKnownCap = CAP_CHECKPOINT_RESTORE
		maxLastCap   = Cap(63)
	)

	// Start from lastKnownCap, and go up if it's valid, or down if it's
	// not. For most kernels, this takes two syscalls.
	c := lastKnownCap
	ok, err := capValid(c)
	if err != nil {
		return 0, err
	}
	if ok {
		// Go up while the next one is valid.
		for c < maxLastCap {
			ok, err := capValid(c + 1)
			if err != nil {
				return 0, err
			}
			if !ok {
				break
			}
			c++
		}
		return c, nil
	}
	// Go down until a valid one is found.
	for c > minLastCap {
		c--
		ok, err := capValid(c)
		if err != nil {
			return 0, err
		}
		if ok {
			return c, nil
		}
	}
	return 0, fmt.Errorf("PR_CAPBSET_READ returned EINVAL for %s", minLastCap)
}
```

`findLastCap` 已知当前内核最低至少包含 `CAP_WAKE_ALARM`，已知最新能力为 `CAP_CHECKPOINT_RESTORE`，而 v3 ABI 用两个 32 位字表示集合，最高编号为 63。代码从已知值出发用 `capValid` 往上探测或往下回退，最多若干次系统调用即可得到实际最高能力；若连最低能力都返回 `EINVAL` 则报错。

### 4. 能力集应用：bounding 需 `CAP_SETPCAP`，ambient 逐项提升

原文件 `vendor/github.com/moby/sys/capability/capability_linux.go` L385-439：
```go
func (c *capsV3) Apply(kind CapType) error {
	if c.hdr.pid != 0 {
		return errors.New("unable to modify capabilities of another process")
	}
	last, err := LastCap()
	if err != nil {
		return err
	}
	if kind&BOUNDS == BOUNDS {
		var data [2]capData
		err = capget(&c.hdr, &data[0])
		if err != nil {
			return err
		}
		if (1<<uint(CAP_SETPCAP))&data[0].effective != 0 {
			for i := Cap(0); i <= last; i++ {
				if c.Get(BOUNDING, i) {
					continue
				}
				// Ignore EINVAL since the capability may not be supported in this system.
				err = ignoreEINVAL(dropBound(i))
				if err != nil {
					return err
				}
			}
		}
	}

	if kind&CAPS == CAPS {
		err = capset(&c.hdr, &c.data[0])
		if err != nil {
			return err
		}
	}

	if kind&AMBS == AMBS {
		// Ignore EINVAL as not supported on kernels before 4.3
		err = ignoreEINVAL(resetAmbient())
		if err != nil {
			return err
		}
		for i := Cap(0); i <= last; i++ {
			if !c.Get(AMBIENT, i) {
				continue
			}
			// Ignore EINVAL as not supported on kernels before 4.3
			err = ignoreEINVAL(setAmbient(true, i))
			if err != nil {
				return err
			}
		}
	}

	return nil
}
```

`capsV3.Apply` 只允许修改当前进程（`hdr.pid != 0` 直接报错）。处理 bounding 集前先读取当前 effective 集，只有持有 `CAP_SETPCAP` 才会对缺少的能力逐项尝试删除，且忽略不受支持能力的 `EINVAL`；随后 `capset` 写入普通能力集；处理 ambient 时先重置再逐项开启，旧内核的 `EINVAL` 同样被忽略。

## 二、AppArmor 与 SELinux

### 5. AppArmor 启用检测与写 `attr/exec` 切换 profile

原文件 `libcontainer/apparmor/apparmor_linux.go` L15-61：
```go
var isEnabled = sync.OnceValue(func() bool {
	if _, err := os.Stat("/sys/kernel/security/apparmor"); err != nil {
		return false
	}
	buf, err := os.ReadFile("/sys/module/apparmor/parameters/enabled")
	return err == nil && len(buf) > 0 && buf[0] == 'Y'
})

// changeOnExec reimplements aa_change_onexec from libapparmor in Go.
func changeOnExec(name string) error {
	attrSubPath := "attr/apparmor/exec"
	if _, err := os.Stat("/proc/self/" + attrSubPath); errors.Is(err, os.ErrNotExist) {
		// fall back to the old convention
		attrSubPath = "attr/exec"
	}

	// Under AppArmor you can only change your own attr, so there's no reason
	// to not use /proc/thread-self/ (instead of /proc/<tid>/, like libapparmor
	// does).
	f, closer, err := pathrs.ProcThreadSelfOpen(attrSubPath, unix.O_WRONLY|unix.O_CLOEXEC)
	if err != nil {
		return err
	}
	defer closer()
	defer f.Close()

	_, err = f.WriteString("exec " + name)
	if errors.Is(err, unix.ENOENT) {
		// ENOENT from write here is AppArmor telling the profile is unknown.
		err = errors.New("profile not loaded")
	}
	return err
}

// applyProfile will apply the profile with the specified name to the process
// after the next exec.
func applyProfile(name string) error {
	if name == "" {
		return nil
	}

	err := changeOnExec(name)
	if err != nil {
		return fmt.Errorf("unable to apply apparmor profile %q: %w", name, err)
	}
	return nil
}
```

`isEnabled` 缓存检测结果：要求 `/sys/kernel/security/apparmor` 存在且 `/sys/module/apparmor/parameters/enabled` 首字节为 `Y`。`changeOnExec` 优先写 `/proc/thread-self/attr/apparmor/exec`，旧内核没有该路径时回退到 `attr/exec`，写入 `exec <名称>`；若写入返回 `ENOENT`，转换为 profile 未加载错误。`applyProfile` 仅在名称非空时调用。

### 6. SELinux `InitLabels` 与卷挂载标签选项

原文件 `vendor/github.com/opencontainers/selinux/go-selinux/label/label_linux.go` L33-93：
```go
func InitLabels(options []string) (plabel string, mlabel string, retErr error) {
	if !selinux.GetEnabled() {
		return "", "", nil
	}
	if len(options) > 0 && options[0] == "disable" {
		return "", selinux.PrivContainerMountLabel(), nil
	}
	processLabel, mountLabel := selinux.ContainerLabels() //nolint:staticcheck // ContainerLabels will be moved to an internal package.
	if processLabel == "" || len(options) == 0 {
		// 1. processLabel is required; if empty, do nothing.
		// 2. If there are no options to process, we're done.
		return processLabel, mountLabel, nil
	}
	defer func() {
		if retErr != nil {
			selinux.ReleaseLabel(mountLabel)
		}
	}()
	pcon, err := selinux.NewContext(processLabel)
	if err != nil {
		return "", "", err
	}
	mcsLevel := pcon["level"]
	mcon, err := selinux.NewContext(mountLabel)
	if err != nil {
		return "", "", err
	}
	for _, opt := range options {
		// For backward compatibility, process "disable"
		// even if it's not the only option.
		if opt == "disable" {
			selinux.ReleaseLabel(mountLabel)
			return "", selinux.PrivContainerMountLabel(), nil
		}
		k, v, ok := strings.Cut(opt, ":")
		if !ok || !validOptions[k] {
			return "", "", fmt.Errorf("bad label option %q, valid options 'disable' or \n'user, role, level, type, filetype' followed by ':' and a value", opt)
		}
		if k == "filetype" {
			mcon["type"] = v
			continue
		}
		pcon[k] = v
		if k == "level" || k == "user" {
			mcon[k] = v
		}
	}
	if p := pcon.Get(); p != processLabel {
		if pcon["level"] != mcsLevel {
			selinux.ReleaseLabel(processLabel)
			// Ignore ErrMCSAlreadyExists as label is user-specified and might be
			// already reserved (e.g. when containers in a pod use the same label).
			if err := selinux.ReserveLabelV2(p); err != nil && !errors.Is(err, selinux.ErrMCSAlreadyExists) {
				return "", "", err
			}
		}
		processLabel = p
	}
	mountLabel = mcon.Get()
	return processLabel, mountLabel, nil
}
```

`InitLabels` 支持 `disable`、`type`、`filetype`、`user`、`role`、`level` 等选项，同时拒绝 `z` 与 `Z` 并存。启用 SELinux 时基于配置生成进程标签与文件标签；未指定 level 时用 `uniqMcs` 生成随机 MCS 范围并分别写入进程标签与文件标签；`filetype` 仅改文件标签；禁用模式下同时允许设置 mount label。若调用方提供显式标签，则结合 MCS 保留逻辑和 `ReserveLabelV2` 处理重复键。

### 7. 共享重标记与标签选项校验

原文件 `vendor/github.com/opencontainers/selinux/go-selinux/label/label_linux.go` L116-149：
```go
func Relabel(path string, fileLabel string, shared bool) error {
	if !selinux.GetEnabled() || fileLabel == "" {
		return nil
	}

	if shared {
		c, err := selinux.NewContext(fileLabel)
		if err != nil {
			return err
		}

		c["level"] = "s0"
		fileLabel = c.Get()
	}
	return selinux.Chcon(path, fileLabel, true)
}

// Validate checks that the label does not include unexpected options
func Validate(label string) error {
	if strings.Contains(label, "z") && strings.Contains(label, "Z") {
		return ErrIncompatibleLabel
	}
	return nil
}

// RelabelNeeded checks whether the user requested a relabel
func RelabelNeeded(label string) bool {
	return strings.Contains(label, "z") || strings.Contains(label, "Z")
}

// IsShared checks that the label includes a "shared" mark
func IsShared(label string) bool {
	return strings.Contains(label, "z")
}
```

`Relabel` 在启用 SELinux 且标签非空时，若 `shared` 为真则把文件标签的 `level` 改为 `s0`，让多个容器可共享内容，然后递归执行 `chcon`；`Validate` 拒绝同时包含 `z` 与 `Z` 的标签；`RelabelNeeded` 与 `IsShared` 仅通过字符串是否包含 `z` 或 `Z` 判定。这些函数把挂载选项中的重标记需求转为具体 SELinux 操作。

### 8. 自动容器标签与随机 MCS 分配

原文件 `vendor/github.com/opencontainers/selinux/go-selinux/selinux_linux.go` L1046-1088：
```go
func containerLabels() (processLabel string, fileLabel string) {
	if !getEnabled() {
		return "", ""
	}

	processLabel = label("process")
	fileLabel = label("file")
	readOnlyFileLabel = label("ro_file")

	if processLabel == "" || fileLabel == "" {
		return "", fileLabel
	}

	if readOnlyFileLabel == "" {
		readOnlyFileLabel = fileLabel
	}

	return addMcs(processLabel, fileLabel)
}

func addMcsProc(processLabel string) (string, string, error) {
	var mcs string
	scon, err := NewContext(processLabel)
	if err != nil {
		return "", "", err
	}
	if scon["level"] != "" {
		mcs = uniqMcs(CategoryRange)
		scon["level"] = mcs
		processLabel = scon.Get()
	}
	return processLabel, mcs, nil
}

func addMcs(processLabel, fileLabel string) (string, string) {
	processLabel, mcs, _ := addMcsProc(processLabel)
	if mcs != "" {
		scon, _ := NewContext(fileLabel)
		scon["level"] = mcs
		fileLabel = scon.Get()
	}
	return processLabel, fileLabel
}
```

`containerLabels` 读取 `process`、`file` 与 `ro_file` 三种默认标签；若进程标签或文件标签为空则只返回文件标签；只读文件标签为空时复用文件标签。`addMcs` 在进程标签带 level 时通过 `uniqMcs(CategoryRange)` 随机选取一个类别范围并写入进程标签，再把同一 MCS 应用到文件标签，使进程与卷共享相同的类别隔离。

### 9. `chcon` 的宿主敏感路径排除表

原文件 `vendor/github.com/opencontainers/selinux/go-selinux/selinux_linux.go` L1124-1198：
```go
func chcon(fpath string, label string, recurse bool) error {
	if fpath == "" {
		return ErrEmptyPath
	}
	if label == "" {
		return nil
	}

	excludePaths := map[string]bool{
		"/":           true,
		"/bin":        true,
		"/boot":       true,
		"/dev":        true,
		"/etc":        true,
		"/etc/passwd": true,
		"/etc/pki":    true,
		"/etc/shadow": true,
		"/home":       true,
		"/lib":        true,
		"/lib64":      true,
		"/media":      true,
		"/opt":        true,
		"/proc":       true,
		"/root":       true,
		"/run":        true,
		"/sbin":       true,
		"/srv":        true,
		"/sys":        true,
		"/tmp":        true,
		"/usr":        true,
		"/var":        true,
		"/var/lib":    true,
		"/var/log":    true,
	}

	if home := os.Getenv("HOME"); home != "" {
		excludePaths[home] = true
	}

	if sudoUser := os.Getenv("SUDO_USER"); sudoUser != "" {
		if usr, err := user.Lookup(sudoUser); err == nil {
			excludePaths[usr.HomeDir] = true
		}
	}

	if fpath != "/" {
		fpath = strings.TrimSuffix(fpath, "/")
	}
	if excludePaths[fpath] {
		return fmt.Errorf("SELinux relabeling of %s is not allowed", fpath)
	}

	if !recurse {
		err := lSetFileLabel(fpath, label)
		if err != nil {
			// Check if file doesn't exist, must have been removed
			if errors.Is(err, os.ErrNotExist) {
				return nil
			}
			// Check if current label is correct on disk
			flabel, nerr := lFileLabel(fpath)
			if nerr == nil && flabel == label {
				return nil
			}
			// Check if file doesn't exist, must have been removed
			if errors.Is(nerr, os.ErrNotExist) {
				return nil
			}
			return err
		}
		return nil
	}

	return rchcon(fpath, label)
}
```

`chcon` 在空路径与空标签时直接返回；它内置排除表禁止重标记根、`/bin`、`/boot`、`/dev`、`/etc`、`/etc/passwd`、`/etc/pki`、`/etc/shadow`、`/home`、`/lib`、`/lib64`、`/media`、`/opt`、`/proc`、`/root`、`/run`、`/sbin`、`/srv`、`/sys`、`/tmp`、`/usr`、`/var`、`/var/lib`、`/var/log` 以及 `HOME` 与 `SUDO_USER` 家目录。非递归路径不存在或已有正确标签视为成功，递归则交给 `rchcon`。

### 10. 设置 session keyring 的 SELinux 键标签

原文件 `vendor/github.com/opencontainers/selinux/go-selinux/selinux_linux.go` L762-776：
```go
func setKeyLabel(label string) error {
	// Rather than using /proc/thread-self, we want to use /proc/self to
	// operate on the thread-group leader.
	err := writeConSelf("attr/keycreate", label)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if label == "" && errors.Is(err, os.ErrPermission) {
		return nil
	}
	if errors.Is(err, unix.EACCES) && unix.Getpid() != unix.Gettid() {
		return ErrNotTGLeader
	}
	return err
}
```

`setKeyLabel` 通过 `openProcThreadSelf` 打开 `/proc/self/attr/keycreate` 并写入进程标签，使之后创建的键继承该标签。与执行标签不同，这里按代码注释使用 `/proc/self` 而不是线程级路径；写入长度不一致时会返回短写错误。如果容器要求新建 session keyring，init 会在进入命名空间前后调用该函数设置键标签。

## 三、seccomp 配置、规则与补丁

### 11. seccomp 动作与架构枚举

原文件 `libcontainer/seccomp/config.go` L14-42：
```go
const flagTsync = "SECCOMP_FILTER_FLAG_TSYNC"

var operators = map[string]configs.Operator{
	"SCMP_CMP_NE":        configs.NotEqualTo,
	"SCMP_CMP_LT":        configs.LessThan,
	"SCMP_CMP_LE":        configs.LessThanOrEqualTo,
	"SCMP_CMP_EQ":        configs.EqualTo,
	"SCMP_CMP_GE":        configs.GreaterThanOrEqualTo,
	"SCMP_CMP_GT":        configs.GreaterThan,
	"SCMP_CMP_MASKED_EQ": configs.MaskEqualTo,
}

// KnownOperators returns the list of the known operations.
// Used by `runc features`.
func KnownOperators() []string {
	return slices.Sorted(maps.Keys(operators))
}

var actions = map[string]configs.Action{
	"SCMP_ACT_KILL":         configs.Kill,
	"SCMP_ACT_ERRNO":        configs.Errno,
	"SCMP_ACT_TRAP":         configs.Trap,
	"SCMP_ACT_ALLOW":        configs.Allow,
	"SCMP_ACT_TRACE":        configs.Trace,
	"SCMP_ACT_LOG":          configs.Log,
	"SCMP_ACT_NOTIFY":       configs.Notify,
	"SCMP_ACT_KILL_THREAD":  configs.KillThread,
	"SCMP_ACT_KILL_PROCESS": configs.KillProcess,
}
```

该段列出运行时支持的 seccomp 动作映射：从 OCI 字符串到 libseccomp 动作，包括 `SCMP_ACT_KILL`、`KILL_PROCESS`、`TRAP`、`ERRNO`、`TRACE`、`ALLOW`、`LOG` 与 `NOTIFY`；并列出架构字符串到 `ScmpArch` 的映射。未识别的字符串返回错误，避免拼写错误被当作默认动作放行。

### 12. 标志转换、操作符转换与支持性检查

原文件 `libcontainer/seccomp/config.go` L81-113：
```go
func ConvertStringToOperator(in string) (configs.Operator, error) {
	if op, ok := operators[in]; ok {
		return op, nil
	}
	return 0, fmt.Errorf("string %s is not a valid operator for seccomp", in)
}

// ConvertStringToAction converts a string into a Seccomp rule match action.
// Actions use the names they are assigned in Libseccomp's header.
// Attempting to convert a string that is not a valid action results in an
// error.
func ConvertStringToAction(in string) (configs.Action, error) {
	if act, ok := actions[in]; ok {
		return act, nil
	}
	return 0, fmt.Errorf("string %s is not a valid action for seccomp", in)
}

// ConvertStringToArch converts a string into a Seccomp comparison arch.
func ConvertStringToArch(in string) (string, error) {
	if arch, ok := archs[in]; ok {
		return arch, nil
	}
	return "", fmt.Errorf("string %s is not a valid arch for seccomp", in)
}

// List of flags known to this version of runc.
var flags = []string{
	flagTsync,
	string(specs.LinuxSeccompFlagSpecAllow),
	string(specs.LinuxSeccompFlagLog),
	string(specs.LinuxSeccompFlagWaitKillableRecv),
}
```

`ConvertStringToAction` 查表转换默认动作，`ConvertStringToArch` 转换架构，`ConvertStringToOperator` 映射比较操作符（`SCMP_CMP_NE`、`LT`、`LE`、`EQ`、`GE`、`GT`、`MASKED_EQ`）。`FlagSupported` 检查给定标志是否被当前 libseccomp 与运行环境支持，`SupportedFlags` 汇总可用标志；这决定 specconv 是否默认启用 `specAllow` 以及显式标志是否被接受。

### 13. `InitSeccomp`：Notify 的 API 门槛与 `write` 死锁防护

原文件 `libcontainer/seccomp/seccomp_linux.go` L32-71：
```go
func InitSeccomp(config *configs.Seccomp) (int, error) {
	if config == nil {
		return -1, errors.New("cannot initialize Seccomp - nil config passed")
	}

	defaultAction, err := getAction(config.DefaultAction, config.DefaultErrnoRet)
	if err != nil {
		return -1, errors.New("error initializing seccomp - invalid default action")
	}

	// Ignore the error since pre-2.4 libseccomp is treated as API level 0.
	apiLevel, _ := libseccomp.GetAPI()
	for _, call := range config.Syscalls {
		if call.Action == configs.Notify {
			if apiLevel < 6 {
				return -1, fmt.Errorf("seccomp notify unsupported: API level: got %d, want at least 6. Please try with libseccomp >= 2.5.0 and Linux >= 5.7", apiLevel)
			}

			// We can't allow the write syscall to notify to the seccomp agent.
			// After InitSeccomp() is called, we need to syncParentSeccomp() to write the seccomp fd plain
			// number, so the parent sends it to the seccomp agent. If we use SCMP_ACT_NOTIFY on write, we
			// never can write the seccomp fd to the parent and therefore the seccomp agent never receives
			// the seccomp fd and runc is hang during initialization.
			//
			// Note that read()/close(), that are also used in syncParentSeccomp(), _can_ use SCMP_ACT_NOTIFY.
			// Because we write the seccomp fd on the pipe to the parent, the parent is able to proceed and
			// send the seccomp fd to the agent (it is another process and not subject to the seccomp
			// filter). We will be blocked on read()/close() inside syncParentSeccomp() but if the seccomp
			// agent allows those syscalls to proceed, initialization works just fine and the agent can
			// handle future read()/close() syscalls as it wanted.
			if call.Name == "write" {
				return -1, errors.New("SCMP_ACT_NOTIFY cannot be used for the write syscall")
			}
		}
	}

	// See comment on why write is not allowed. The same reason applies, as this can mean handling write too.
	if defaultAction == libseccomp.ActNotify {
		return -1, errors.New("SCMP_ACT_NOTIFY cannot be used as default action")
	}
```

`InitSeccomp` 先校验配置、默认动作与 libseccomp API 级别。任何 `SCMP_ACT_NOTIFY` 规则要求 API 级别至少为 6；同时禁止把 `write` 配置为通知，因为子进程需要用 `write` 把 seccomp 监听描述符发给父进程，若被通知拦截就永远等不到代理处理而卡死。默认动作为 Notify 同样被拒绝，原因相同。

### 14. 过滤器构建：架构、标志、优化、`no_new_privs` 与规则加载

原文件 `libcontainer/seccomp/seccomp_linux.go` L72-132：
```go

	filter, err := libseccomp.NewFilter(defaultAction)
	if err != nil {
		return -1, fmt.Errorf("error creating filter: %w", err)
	}

	// Add extra architectures
	for _, arch := range config.Architectures {
		scmpArch, err := libseccomp.GetArchFromString(arch)
		if err != nil {
			return -1, fmt.Errorf("error validating Seccomp architecture: %w", err)
		}
		if err := filter.AddArch(scmpArch); err != nil {
			return -1, fmt.Errorf("error adding architecture to seccomp filter: %w", err)
		}
	}

	// Add extra flags.
	for _, flag := range config.Flags {
		if err := setFlag(filter, flag); err != nil {
			return -1, err
		}
	}

	// Enable libseccomp binary tree optimization for longer rulesets.
	//
	// The number below chosen semi-arbitrarily, considering the following:
	// 1. libseccomp <= 2.5.4 misbehaves when binary tree optimization
	// is enabled and there are 0 rules.
	// 2. All known libseccomp versions (2.5.0 to 2.5.4) generate a binary
	// tree with 4 syscalls per node.
	if len(config.Syscalls) > 32 {
		if err := filter.SetOptimize(2); err != nil {
			// The error is not fatal and is probably means we have older libseccomp.
			logrus.Debugf("seccomp binary tree optimization not available: %v", err)
		}
	}

	// Unset no new privs bit
	if err := filter.SetNoNewPrivsBit(false); err != nil {
		return -1, fmt.Errorf("error setting no new privileges: %w", err)
	}

	// Add a rule for each syscall
	for _, call := range config.Syscalls {
		if call == nil {
			return -1, errors.New("encountered nil syscall while initializing Seccomp")
		}

		if err := matchCall(filter, call, defaultAction); err != nil {
			return -1, err
		}
	}

	seccompFd, err := patchbpf.PatchAndLoad(config, filter)
	if err != nil {
		return -1, fmt.Errorf("error loading seccomp filter into kernel: %w", err)
	}

	return seccompFd, nil
}
```

创建默认动作的过滤器后，代码逐项添加附加架构、转换并应用标志；当规则数量超过 32 条时尝试启用 libseccomp 的二叉优化树，低版本失败只记录调试日志。随后显式设置过滤器的 `no_new_privs` 位为 false，原因是 runc 自己在正确时机用 `prctl` 设置该位，不希望库在加载时改动；逐条添加规则后调用 `patchbpf.PatchAndLoad`，返回监听器描述符。

### 15. 标志映射：TSYNC、Log、SSB 与 WaitKill

原文件 `libcontainer/seccomp/seccomp_linux.go` L142-168：
```go
func setFlag(filter *libseccomp.ScmpFilter, flag specs.LinuxSeccompFlag) error {
	switch flag {
	case flagTsync:
		// libseccomp-golang always use filterAttrTsync when
		// possible so all goroutines will receive the same
		// rules, so there is nothing to do. It does not make
		// sense to apply the seccomp filter on only one
		// thread; other threads will be terminated after exec
		// anyway.
		return nil
	case specs.LinuxSeccompFlagLog:
		if err := filter.SetLogBit(true); err != nil {
			return fmt.Errorf("error adding log flag to seccomp filter: %w", err)
		}
		return nil
	case specs.LinuxSeccompFlagSpecAllow:
		if err := filter.SetSSB(true); err != nil {
			return fmt.Errorf("error adding SSB flag to seccomp filter: %w", err)
		}
		return nil
	case specs.LinuxSeccompFlagWaitKillableRecv:
		if err := filter.SetWaitKill(true); err != nil {
			return fmt.Errorf("error adding WaitKill flag to seccomp filter: %w", err)
		}
		return nil
	}
	// NOTE when adding more flags above, do not forget to also:
```

`setFlag` 对 `tsync` 不做动作，因为 libseccomp-golang 在可能时始终用 filter attr 的 TSYNC 语义让所有线程共享同一过滤器；`log` 调用 `SetLogBit(true)`；`specAllow` 调用 `SetSSB(true)` 设置推测执行缓解标志；`waitKillableRecv` 调用 `SetWaitKill(true)` 启用可被信号杀死的阻塞接收语义。未知标志的返回逻辑在后续代码继续处理。

### 16. 生成 `ENOSYS` 前置桩的条件与反汇编补丁

原文件 `libcontainer/seccomp/patchbpf/enosys_linux.go` L604-650：
```go
func generatePatch(config *configs.Seccomp) ([]bpf.Instruction, error) {
	// Patch the generated cBPF only when there is not a defaultErrnoRet set
	// and it is different from ENOSYS
	if config.DefaultErrnoRet != nil && *config.DefaultErrnoRet == uint(retErrnoEnosys) {
		return nil, nil
	}
	// We only add the stub if the default action is not permissive.
	if isAllowAction(config.DefaultAction) {
		logrus.Debugf("seccomp: skipping -ENOSYS stub filter generation")
		return nil, nil
	}

	lastSyscalls, err := findLastSyscalls(config)
	if err != nil {
		return nil, fmt.Errorf("error finding last syscalls for -ENOSYS stub: %w", err)
	}
	stubProgram, err := generateEnosysStub(lastSyscalls)
	if err != nil {
		return nil, fmt.Errorf("error generating -ENOSYS stub: %w", err)
	}
	return stubProgram, nil
}

func enosysPatchFilter(config *configs.Seccomp, filter *libseccomp.ScmpFilter) ([]unix.SockFilter, error) {
	program, err := disassembleFilter(filter)
	if err != nil {
		return nil, fmt.Errorf("error disassembling original filter: %w", err)
	}

	patch, err := generatePatch(config)
	if err != nil {
		return nil, fmt.Errorf("error generating patch for filter: %w", err)
	}
	fullProgram := append(patch, program...)

	logrus.Debugf("seccomp: prepending -ENOSYS stub filter to user filter...")
	for idx, insn := range patch {
		logrus.Debugf("  [%4.1d] %s", idx, insn)
	}
	logrus.Debugf("  [....] --- original filter ---")

	fprog, err := assemble(fullProgram)
	if err != nil {
		return nil, fmt.Errorf("error assembling modified filter: %w", err)
	}
	return fprog, nil
}
```

`generatePatch` 在默认错误码已被显式设为 `ENOSYS` 时跳过；默认动作本身是允许类动作时也跳过，因为此时未知系统调用本来就不会被拒绝。否则查找最高系统调用编号并生成针对未知调用返回 `ENOSYS` 的 cBPF 桩。`enosysPatchFilter` 反汇编 libseccomp 生成的过滤器，把桩程序前置后重新组装；这样可避免 libseccomp 默认返回其它错误码导致用户态程序不兼容。

### 17. 补丁过滤器的最终加载与 `no_new_privs` 警告

原文件 `libcontainer/seccomp/patchbpf/enosys_linux.go` L729-758：
```go
func PatchAndLoad(config *configs.Seccomp, filter *libseccomp.ScmpFilter) (int, error) {
	// Generate a patched filter.
	fprog, err := enosysPatchFilter(config, filter)
	if err != nil {
		return -1, fmt.Errorf("error patching filter: %w", err)
	}

	// Get the set of libseccomp flags set.
	seccompFlags, noNewPrivs, err := filterFlags(config, filter)
	if err != nil {
		return -1, fmt.Errorf("unable to fetch seccomp filter flags: %w", err)
	}

	// Set no_new_privs if it was requested, though in runc we handle
	// no_new_privs separately so warn if we hit this path.
	if noNewPrivs {
		logrus.Warnf("potentially misconfigured filter -- setting no_new_privs in seccomp path")
		if err := unix.Prctl(unix.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0); err != nil {
			return -1, fmt.Errorf("error enabling no_new_privs bit: %w", err)
		}
	}

	// Finally, load the filter.
	fd, err := sysSeccompSetFilter(seccompFlags, fprog)
	if err != nil {
		return -1, fmt.Errorf("error loading seccomp filter: %w", err)
	}

	return fd, nil
}
```

`PatchAndLoad` 先生成补丁后的 BPF 程序，再通过 `filterFlags` 从 libseccomp 读取适用的 seccomp 标志与 `no_new_privs` 状态。如果库要求设置 `no_new_privs`，代码记录警告并直接调用 `prctl` 置位，因为 runc 通常单独管理这一位；最后通过 `seccomp(SECCOMP_SET_MODE_FILTER)` 封装加载程序并返回新 fd（供通知机制使用）。

### 18. libseccomp 过滤属性：`no_new_privs`、日志位与 SSB

原文件 `vendor/github.com/seccomp/libseccomp-golang/seccomp.go` L1029-1079：
```go
func (f *ScmpFilter) SetNoNewPrivsBit(state bool) error {
	var toSet C.uint32_t = 0x0

	if state {
		toSet = 0x1
	}

	return f.setFilterAttr(filterAttrNNP, toSet)
}

// SetLogBit sets the state of the Log bit, which will be applied on filter
// load, or an error if an issue was encountered setting the value.
// The Log bit is only usable when libseccomp API level 3 or higher is
// supported.
func (f *ScmpFilter) SetLogBit(state bool) error {
	var toSet C.uint32_t = 0x0

	if state {
		toSet = 0x1
	}

	err := f.setFilterAttr(filterAttrLog, toSet)
	if err != nil {
		if e := checkAPI("SetLogBit", 3, 2, 4, 0); e != nil {
			err = e
		}
	}

	return err
}

// SetSSB sets the state of the SSB bit, which will be applied on filter
// load, or an error if an issue was encountered setting the value.
// The SSB bit is only usable when libseccomp API level 4 or higher is
// supported.
func (f *ScmpFilter) SetSSB(state bool) error {
	var toSet C.uint32_t = 0x0

	if state {
		toSet = 0x1
	}

	err := f.setFilterAttr(filterAttrSSB, toSet)
	if err != nil {
		if e := checkAPI("SetSSB", 4, 2, 5, 0); e != nil {
			err = e
		}
	}

	return err
}
```

`SetNoNewPrivsBit` 直接设置过滤属性 `filterAttrNNP`；`SetLogBit` 设置日志位，失败时通过 `checkAPI` 生成 API 级别不足（要求 2.4.0）的统一错误；`SetSSB` 设置推测执行边界缓解位，要求 API 2.5.0。三者都只在 `ScmpFilter` 上记录属性，实际在加载过滤器时生效。

### 19. libseccomp 过滤属性：优化级别、原始返回码与 WaitKill

原文件 `vendor/github.com/seccomp/libseccomp-golang/seccomp.go` L1093-1142：
```go
func (f *ScmpFilter) SetOptimize(level int) error {
	cLevel := C.uint32_t(level)

	err := f.setFilterAttr(filterAttrOptimize, cLevel)
	if err != nil {
		if e := checkAPI("SetOptimize", 4, 2, 5, 0); e != nil {
			err = e
		}
	}

	return err
}

// SetRawRC sets whether libseccomp should pass system error codes back to the
// caller, instead of the default ECANCELED. Defaults to false.
func (f *ScmpFilter) SetRawRC(state bool) error {
	var toSet C.uint32_t = 0x0

	if state {
		toSet = 0x1
	}

	err := f.setFilterAttr(filterAttrRawRC, toSet)
	if err != nil {
		if e := checkAPI("SetRawRC", 4, 2, 5, 0); e != nil {
			err = e
		}
	}

	return err
}

// SetWaitKill sets whether libseccomp should request wait killable semantics
// when possible. Defaults to false.
func (f *ScmpFilter) SetWaitKill(state bool) error {
	var toSet C.uint32_t = 0x0

	if state {
		toSet = 0x1
	}

	err := f.setFilterAttr(filterAttrWaitKill, toSet)
	if err != nil {
		if e := checkAPI("SetWaitKill", 7, 2, 6, 0); e != nil {
			err = e
		}
	}

	return err
}
```

`SetOptimize` 设置优化级别并在失败时检查 API 2.5.0；`SetRawRC` 控制是否回传原始系统错误码；`SetWaitKill` 设置等待可杀死语义，要求 API 2.6.0。三者都先写属性再在失败时用 `checkAPI` 改写为版本错误，帮助调用方区分版本不支持与参数问题。

### 20. libseccomp API 级别获取与上限裁剪

原文件 `vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go` L194-242：
```go
func ensureSupportedVersion() error {
	return checkVersion("seccomp", 2, 3, 1)
}

// Get the API level, capped to the compile-time supported maximum (see
// getMinVersion for why this cap is needed).
func getAPI() (uint, error) {
	// The API level operations were added in libseccomp v2.4.0 and, like
	// any other functionality, have to be available at both compile and
	// run time. This is the one place that can not use checkAPI, the API
	// level being the very thing the latter checks.
	//
	// Note that while the minimally required libseccomp v2.3.1 does support
	// API level 2, the kernel may not support the API level 2 constructs
	// (the seccomp() system call and the TSYNC filter flag), so no API
	// level is assumed here.
	if checkVersion("API level operations", 2, 4, 0) != nil {
		return 0, errAPIUnsupported
	}

	api := uint(C.compat_api_get())
	if api == 0 {
		return 0, errAPIUnsupported
	}
	if maxAPI := uint(C.SCMP_COMPAT_MAX_API_LEVEL); api > maxAPI {
		api = maxAPI
	}

	return api, nil
}

// Set the API level
func setAPI(api uint) error {
	// See the comment in getAPI.
	if checkVersion("API level operations", 2, 4, 0) != nil {
		return errAPIUnsupported
	}

	if retCode := C.compat_api_set(C.uint(api)); retCode != 0 {
		e := errRc(retCode)
		if e == syscall.EOPNOTSUPP {
			return errAPIUnsupported
		}

		return fmt.Errorf("could not set API level: %w", e)
	}

	return nil
}
```

`ensureSupportedVersion` 要求运行库至少 2.3.1；`getAPI` 需要 2.4.0 以上才支持 API 级别接口，读取兼容 API 后若为 0 返回不支持，并把高于编译期 `SCMP_COMPAT_MAX_API_LEVEL` 的值裁剪到编译期上限，以避免头文件与运行库不匹配时使用未定义属性。`setAPI` 同样先检查版本，再将 `EOPNOTSUPP` 映射为 API 不支持错误。

## 四、init 中的身份、命名空间与 exec 收尾

### 21. `finalizeNamespace`：关闭多余 fd、两次 chdir、降权与能力应用

原文件 `libcontainer/init_linux.go` L300-368：
```go
func finalizeNamespace(config *initConfig) error {
	// Ensure that all unwanted fds we may have accidentally
	// inherited are marked close-on-exec so they stay out of the
	// container
	if err := utils.CloseExecFrom(config.PassedFilesCount + 3); err != nil {
		return fmt.Errorf("error closing exec fds: %w", err)
	}

	// we only do chdir if it's specified
	doChdir := config.Cwd != ""
	if doChdir {
		// First, attempt the chdir before setting up the user.
		// This could allow us to access a directory that the user running runc can access
		// but the container user cannot.
		err := unix.Chdir(config.Cwd)
		switch {
		case err == nil:
			doChdir = false
		case errors.Is(err, os.ErrPermission):
			// If we hit an EPERM, we should attempt again after setting up user.
			// This will allow us to successfully chdir if the container user has access
			// to the directory, but the user running runc does not.
			// This is useful in cases where the cwd is also a volume that's been chowned to the container user.
		default:
			return fmt.Errorf("chdir to cwd (%q) set in config.json failed: %w", config.Cwd, err)
		}
	}

	// We should set envs after we are in the jail of the container.
	// Please see https://github.com/opencontainers/runc/issues/4688
	env, err := prepareEnv(config.Env, config.UID)
	if err != nil {
		return err
	}
	config.Env = env

	w, err := capabilities.New(config.Capabilities)
	if err != nil {
		return err
	}
	// drop capabilities in bounding set before changing user
	if err := w.ApplyBoundingSet(); err != nil {
		return fmt.Errorf("unable to apply bounding set: %w", err)
	}
	// preserve existing capabilities while we change users
	if err := system.SetKeepCaps(); err != nil {
		return fmt.Errorf("unable to set keep caps: %w", err)
	}
	if err := setupUser(config); err != nil {
		return fmt.Errorf("unable to setup user: %w", err)
	}
	// Change working directory AFTER the user has been set up, if we haven't done it yet.
	if doChdir {
		if err := unix.Chdir(config.Cwd); err != nil {
			return fmt.Errorf("chdir to cwd (%q) set in config.json failed: %w", config.Cwd, err)
		}
	}
	// Make sure our final working directory is inside the container.
	if err := verifyCwd(); err != nil {
		return err
	}
	if err := system.ClearKeepCaps(); err != nil {
		return fmt.Errorf("unable to clear keep caps: %w", err)
	}
	if err := w.ApplyCaps(); err != nil {
		return fmt.Errorf("unable to apply caps: %w", err)
	}
	return nil
}
```

进入收尾阶段后先把所有大于 `PassedFilesCount+3` 的描述符标为 close-on-exec。若配置了工作目录，先在当前用户下尝试 `chdir`，仅在 `EPERM` 时保留到切换用户后重试；然后准备环境、创建能力包装器并在切用户前先收窄 bounding 集、打开 keep-caps，接着执行 `setupUser`、按需再次 `chdir`、调用 `verifyCwd` 确认工作目录在容器内，最后清除 keep-caps 并应用完整能力集。

### 22. `setupUser`：setgroups 策略、setgid/setuid 与未映射 ID 报错

原文件 `libcontainer/init_linux.go` L468-513：
```go
func setupUser(config *initConfig) error {
	// Before we change to the container's user make sure that the processes
	// STDIO is correctly owned by the user that we are switching to.
	if err := fixStdioPermissions(config.UID); err != nil {
		return err
	}

	// We don't need to use /proc/thread-self here because setgroups is a
	// per-userns file and thus is global to all threads in a thread-group.
	// This lets us avoid having to do runtime.LockOSThread.
	var setgroups []byte
	setgroupsFile, err := pathrs.ProcSelfOpen("setgroups", unix.O_RDONLY)
	if err == nil {
		setgroups, err = io.ReadAll(setgroupsFile)
		_ = setgroupsFile.Close()
	}
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}

	// This isn't allowed in an unprivileged user namespace since Linux 3.19.
	// There's nothing we can do about /etc/group entries, so we silently
	// ignore setting groups here (since the user didn't explicitly ask us to
	// set the group).
	allowSupGroups := !config.Config.RootlessEUID && string(bytes.TrimSpace(setgroups)) != "deny"

	if allowSupGroups {
		if err := unix.Setgroups(config.AdditionalGroups); err != nil {
			return &os.SyscallError{Syscall: "setgroups", Err: err}
		}
	}

	if err := unix.Setgid(config.GID); err != nil {
		if err == unix.EINVAL {
			return fmt.Errorf("cannot setgid to unmapped gid %d in user namespace", config.GID)
		}
		return err
	}
	if err := unix.Setuid(config.UID); err != nil {
		if err == unix.EINVAL {
			return fmt.Errorf("cannot setuid to unmapped uid %d in user namespace", config.UID)
		}
		return err
	}
	return nil
}
```

`setupUser` 先修正 stdio 权限，再读取 `/proc/self/setgroups`。只有非 rootless 且内核未写 `deny` 时才调用 `setgroups` 设置附加组；随后依次 `setgid` 与 `setuid`，若返回 `EINVAL` 会被解释为目标 ID 在当前用户命名空间中未被映射并上抛明确错误。该处对应 rootless 容器无法设置附加组的限制。

### 23. 标准 init 前半：keyring、网络、rootfs、控制台与 umask

原文件 `libcontainer/standard_init_linux.go` L51-127：
```go
func (l *linuxStandardInit) Init() error {
	if !l.config.Config.NoNewKeyring {
		if l.config.ProcessLabel != "" {
			if err := selinux.SetKeyLabel(l.config.ProcessLabel); err != nil {
				return err
			}
		}
		ringname, keepperms, newperms := l.getSessionRingParams()

		// Do not inherit the parent's session keyring.
		if sessKeyId, err := keys.JoinSessionKeyring(ringname); err != nil {
			logrus.Warnf("KeyctlJoinSessionKeyring: %v", err)
			// If keyrings aren't supported then it is likely we are on an
			// older kernel (or inside an LXC container). While we could bail,
			// the security feature we are using here is best-effort (it only
			// really provides marginal protection since VFS credentials are
			// the only significant protection of keyrings).
			if !errors.Is(err, unix.ENOSYS) {
				return fmt.Errorf("unable to join session keyring: %w", err)
			}
		} else {
			// Make session keyring searchable. If we've gotten this far we
			// bail on any error -- we don't want to have a keyring with bad
			// permissions.
			if err := keys.ModKeyringPerm(sessKeyId, keepperms, newperms); err != nil {
				return fmt.Errorf("unable to mod keyring permissions: %w", err)
			}
		}
	}

	if err := setupNetwork(l.config); err != nil {
		return err
	}
	if err := setupRoute(l.config.Config); err != nil {
		return err
	}

	// initialises the labeling system
	selinux.GetEnabled()

	roMounts, err := prepareRootfs(l.pipe, l.config)
	if err != nil {
		return err
	}

	// Set up the console. This has to be done *before* we finalize the rootfs,
	// but *after* we've given the user the chance to set up all of the mounts
	// they wanted.
	if l.config.CreateConsole {
		if err := setupConsole(l.consoleSocket, l.config, true); err != nil {
			return err
		}
		if err := system.Setctty(); err != nil {
			return &os.SyscallError{Syscall: "ioctl(setctty)", Err: err}
		}
	}

	if l.pidfdSocket != nil {
		if err := setupPidfd(l.pidfdSocket, "standard"); err != nil {
			return fmt.Errorf("failed to setup pidfd: %w", err)
		}
	}

	// Finish the rootfs setup.
	if l.config.Config.Namespaces.Contains(configs.NEWNS) {
		if err := finalizeRootfs(l.config.Config, roMounts); err != nil {
			return err
		}
	}

	// Set the umask. This is not related to the rootfs setup, so it has to be
	// done even when the container does not have its own mount namespace.
	if l.config.Config.Umask != nil {
		unix.Umask(int(*l.config.Config.Umask))
	} else {
		unix.Umask(0o022)
	}
```

`Init` 首先按需处理 session keyring：如有进程标签先设置键标签，再创建或加入新 session keyring 并调整权限，遇到 `ENOSYS` 仅警告。随后配置网络与路由、初始化 SELinux 检测、准备 rootfs 并在切换根前配置控制台和 `setctty`、可选 pidfd 套接字、完成 rootfs 收尾。最后设置 umask：配置指定时用其值，未指定则统一设为 `0022`，这是规范偏差之一。

### 24. 标准 init 中段：LSM、sysctl、掩码只读、`no_new_privs` 与 seccomp 时机

原文件 `libcontainer/standard_init_linux.go` L139-208：
```go
	if err := apparmor.ApplyProfile(l.config.AppArmorProfile); err != nil {
		return err
	}

	if err := sys.WriteSysctls(l.config.Config.Sysctl); err != nil {
		return err
	}
	for _, path := range l.config.Config.ReadonlyPaths {
		if err := readonlyPath(path); err != nil {
			return fmt.Errorf("can't make %q read-only: %w", path, err)
		}
	}

	if err := maskPaths("/", l.config.Config.MaskPaths, l.config.Config.MountLabel); err != nil {
		return err
	}

	pdeath, err := system.GetParentDeathSignal()
	if err != nil {
		return fmt.Errorf("can't get pdeath signal: %w", err)
	}
	if l.config.NoNewPrivileges {
		if err := unix.Prctl(unix.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0); err != nil {
			return &os.SyscallError{Syscall: "prctl(SET_NO_NEW_PRIVS)", Err: err}
		}
	}

	if err := setupScheduler(l.config); err != nil {
		return err
	}

	if err := setupIOPriority(l.config); err != nil {
		return err
	}

	// Set personality if specified.
	if l.config.Config.Personality != nil {
		if err := setupPersonality(l.config.Config); err != nil {
			return err
		}
	}

	if err := setupMemoryPolicy(l.config.Config); err != nil {
		return err
	}

	// Tell our parent that we're ready to exec. This must be done before the
	// Seccomp rules have been applied, because we need to be able to read and
	// write to a socket.
	if err := syncParentReady(l.pipe); err != nil {
		return fmt.Errorf("sync ready: %w", err)
	}
	if l.config.ProcessLabel != "" {
		if err := selinux.SetExecLabel(l.config.ProcessLabel); err != nil {
			return fmt.Errorf("can't set process label: %w", err)
		}
	}
	// Without NoNewPrivileges seccomp is a privileged operation, so we need to
	// do this before dropping capabilities; otherwise do it as late as possible
	// just before execve so as few syscalls take place after it as possible.
	if l.config.Config.Seccomp != nil && !l.config.NoNewPrivileges {
		seccompFd, err := seccomp.InitSeccomp(l.config.Config.Seccomp)
		if err != nil {
			return err
		}

		if err := syncParentSeccomp(l.pipe, seccompFd); err != nil {
			return err
		}
	}
```

代码依次应用 AppArmor profile、写 sysctl、逐个将只读路径 remount 只读、掩码敏感路径、读取父进程死亡信号，并在需要时通过 `prctl(PR_SET_NO_NEW_PRIVS, 1)` 置位。之后设置调度器、IO 优先级、personality 与 NUMA 内存策略；先同步父进程表示已准备好执行，再设置 SELinux 执行标签。若未启用 `noNewPrivileges`，seccomp 属于特权操作，必须在丢弃能力前先加载并把监听 fd 同步给父进程。

### 25. 标准 init 收尾：父进程校验、LookPath、FIFO 握手与关闭多余 fd

原文件 `libcontainer/standard_init_linux.go` L232-311：
```go
	if unix.Getppid() != l.parentPid {
		return unix.Kill(unix.Getpid(), unix.SIGKILL)
	}
	// Check for the arg before waiting to make sure it exists and it is
	// returned as a create time error.
	name, err := exec.LookPath(l.config.Args[0])
	if err != nil {
		return err
	}

	// Set seccomp as close to execve as possible, so as few syscalls take
	// place afterward (reducing the amount of syscalls that users need to
	// enable in their seccomp profiles). However, this needs to be done
	// before closing the pipe since we need it to pass the seccompFd to
	// the parent.
	if l.config.Config.Seccomp != nil && l.config.NoNewPrivileges {
		seccompFd, err := seccomp.InitSeccomp(l.config.Config.Seccomp)
		if err != nil {
			return fmt.Errorf("unable to init seccomp: %w", err)
		}

		if err := syncParentSeccomp(l.pipe, seccompFd); err != nil {
			return err
		}
	}

	// Close the pipe to signal that we have completed our init.
	logrus.Debugf("init: closing the pipe to signal completion")
	_ = l.pipe.Close()

	// Close the log pipe fd so the parent's ForwardLogs can exit.
	logrus.Debugf("init: about to wait on exec fifo")
	if err := l.logPipe.Close(); err != nil {
		return fmt.Errorf("close log pipe: %w", err)
	}

	// Wait for the FIFO to be opened on the other side before exec-ing the
	// user process. We open it through /proc/self/fd/$fd, because the fd that
	// was given to us was an O_PATH fd to the fifo itself. Linux allows us to
	// re-open an O_PATH fd through /proc.
	fifoFile, err := pathrs.Reopen(l.fifoFile, unix.O_WRONLY|unix.O_CLOEXEC)
	if err != nil {
		return fmt.Errorf("reopen exec fifo: %w", err)
	}
	defer fifoFile.Close()
	if _, err := fifoFile.Write([]byte("0")); err != nil {
		return &os.PathError{Op: "write exec fifo", Path: fifoFile.Name(), Err: err}
	}

	// Close the O_PATH fifofd fd before exec because the kernel resets
	// dumpable in the wrong order. This has been fixed in newer kernels, but
	// we keep this to ensure CVE-2016-9962 doesn't re-emerge on older kernels.
	// N.B. the core issue itself (passing dirfds to the host filesystem) has
	// since been resolved.
	// https://github.com/torvalds/linux/blob/v4.9/fs/exec.c#L1290-L1318
	_ = fifoFile.Close()
	_ = l.fifoFile.Close()

	if s := l.config.SpecState; s != nil {
		s.Pid = unix.Getpid()
		s.Status = specs.StateCreated
		if err := l.config.Config.Hooks.Run(configs.StartContainer, s); err != nil {
			return err
		}
	}

	// Close all file descriptors we are not passing to the container. This is
	// necessary because the execve target could use internal runc fds as the
	// execve path, potentially giving access to binary files from the host
	// (which can then be opened by container processes, leading to container
	// escapes). Note that because this operation will close any open file
	// descriptors that are referenced by (*os.File) handles from underneath
	// the Go runtime, we must not do any file operations after this point
	// (otherwise the (*os.File) finaliser could close the wrong file). See
	// CVE-2024-21626 for more information as to why this protection is
	// necessary.
	if err := utils.UnsafeCloseFrom(l.config.PassedFilesCount + 3); err != nil {
		return err
	}
	return linux.Exec(name, l.config.Args, l.config.Env)
```

在真正 exec 前先确认父进程 PID 未变化，否则立即自杀；用 `exec.LookPath` 解析目标程序以便把缺失错误作为创建时错误返回。启用 `noNewPrivileges` 时把 seccomp 尽量推迟到此时加载并同步监听 fd；关闭 init 管道与日志管道，重新打开 exec FIFO 写入 `0` 与父进程完成握手，然后关闭 FIFO 句柄以避免旧内核上 dumpable 顺序问题。运行 `startContainer` 钩子后，用 `UnsafeCloseFrom` 关闭未计划传递的描述符，最后 `linux.Exec` 执行目标程序。

### 26. `runc exec` 路径的 init：保留 umask 与两阶段 seccomp

原文件 `libcontainer/setns_init_linux.go` L66-139：
```go
	if l.config.NoNewPrivileges {
		if err := unix.Prctl(unix.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0); err != nil {
			return err
		}
	}
	if l.config.Config.Umask != nil {
		unix.Umask(int(*l.config.Config.Umask))
	}

	if err := setupScheduler(l.config); err != nil {
		return err
	}

	if err := setupIOPriority(l.config); err != nil {
		return err
	}

	// Set personality if specified.
	if l.config.Config.Personality != nil {
		if err := setupPersonality(l.config.Config); err != nil {
			return err
		}
	}

	if err := setupMemoryPolicy(l.config.Config); err != nil {
		return err
	}

	// Tell our parent that we're ready to exec. This must be done before the
	// Seccomp rules have been applied, because we need to be able to read and
	// write to a socket.
	if err := syncParentReady(l.pipe); err != nil {
		return fmt.Errorf("sync ready: %w", err)
	}
	if l.config.ProcessLabel != "" {
		if err := selinux.SetExecLabel(l.config.ProcessLabel); err != nil {
			return err
		}
	}
	// Without NoNewPrivileges seccomp is a privileged operation, so we need to
	// do this before dropping capabilities; otherwise do it as late as possible
	// just before execve so as few syscalls take place after it as possible.
	if l.config.Config.Seccomp != nil && !l.config.NoNewPrivileges {
		seccompFd, err := seccomp.InitSeccomp(l.config.Config.Seccomp)
		if err != nil {
			return err
		}
		if err := syncParentSeccomp(l.pipe, seccompFd); err != nil {
			return err
		}
	}
	if err := finalizeNamespace(l.config); err != nil {
		return err
	}
	if err := apparmor.ApplyProfile(l.config.AppArmorProfile); err != nil {
		return err
	}
	// Check for the arg early to make sure it exists.
	name, err := exec.LookPath(l.config.Args[0])
	if err != nil {
		return err
	}
	// Set seccomp as close to execve as possible, so as few syscalls take
	// place afterward (reducing the amount of syscalls that users need to
	// enable in their seccomp profiles).
	if l.config.Config.Seccomp != nil && l.config.NoNewPrivileges {
		seccompFd, err := seccomp.InitSeccomp(l.config.Config.Seccomp)
		if err != nil {
			return fmt.Errorf("unable to init seccomp: %w", err)
		}
		if err := syncParentSeccomp(l.pipe, seccompFd); err != nil {
			return err
		}
	}
```

setns 路径在 `noNewPrivileges` 置位后，仅在配置显式给出 umask 时设置，否则保留调用方当前 umask；随后处理调度器、IO 优先级、personality 与内存策略并同步父进程就绪状态。若配置了执行标签则设置 SELinux 标签；seccomp 根据 `noNewPrivileges` 决定在降权前或 exec 前加载，并在 `finalizeNamespace` 前后分别应用 AppArmor profile、解析可执行路径，最后关闭多余描述符并执行目标程序。
