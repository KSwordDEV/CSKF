# containerd tar 落地、快照器与只读层注释

本篇围绕 containerd 标签 `v2.4.4` 固定提交中的 tar 落地与白化、设备节点与扩展属性校验、压缩格式探测、快照器接口与元数据、overlay/native 快照器、walking 差异生成以及 blockfile 与 EROFS 只读层，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 containerd、tar 解包工具、overlayfs/EROFS/blockfile 工具、loop 设备工具或任何依赖，未创建或挂载任何快照、镜像层或文件系统；全部机制判断未执行、未实测。行号均相对 `上游原文/containerd-v2.4.4/`。本篇节选 16 处。

## 一、tar 落地、白化与压缩探测

### 1. applyNaive 的默认白化处理与已解包路径跟踪

原文件 `pkg/archive/tar.go` L163-235：
```go
func applyNaive(ctx context.Context, root string, r io.Reader, options ApplyOptions) (size int64, err error) {
	var (
		dirs []*tar.Header

		tr = tar.NewReader(r)

		// Used for handling opaque directory markers which
		// may occur out of order
		unpackedPaths = make(map[string]struct{})
		// Used for tracking directories that have already processed an
		// opaque directory marker to avoid redundant directory walks
		opaqueDirs = make(map[string]struct{})

		convertWhiteout = options.ConvertWhiteout
	)

	if convertWhiteout == nil {
		// handle whiteouts by removing the target files
		convertWhiteout = func(hdr *tar.Header, path string) (bool, error) {
			base := filepath.Base(path)
			dir := filepath.Dir(path)
			if base == whiteoutOpaqueDir {
				if _, ok := opaqueDirs[dir]; ok {
					return false, nil
				}
				opaqueDirs[dir] = struct{}{}

				_, err := os.Lstat(dir)
				if err != nil {
					return false, err
				}
				err = filepath.Walk(dir, func(path string, info os.FileInfo, err error) error {
					if err != nil {
						if os.IsNotExist(err) {
							err = nil // parent was deleted
						}
						return err
					}
					if path == dir {
						return nil
					}
					if _, exists := unpackedPaths[path]; !exists {
						err := os.RemoveAll(path)
						if err != nil {
							return err
						}
						if info.IsDir() {
							return filepath.SkipDir
						}
					}
					return nil
				})
				return false, err
			}

			if strings.HasPrefix(base, whiteoutPrefix) {
				originalBase := base[len(whiteoutPrefix):]
				originalPath := filepath.Join(dir, originalBase)

				return false, os.RemoveAll(originalPath)
			}

			return true, nil
		}
	}

	// Iterate through the files in the archive.
	for {
		select {
		case <-ctx.Done():
			return 0, ctx.Err()
		default:
		}
```

`applyNaive` 用 `tar.NewReader` 逐条读取头部，并维护 `unpackedPaths` 与 `opaqueDirs` 两个映射处理可能乱序出现的 opaque 目录标记。未提供 `ConvertWhiteout` 时使用默认实现：遇到 opaque 标记会遍历目录并删除尚未解包的条目，遇到 `.wh.` 前缀的普通白化文件会删除目标同名路径；其它条目交给后续正常创建。该段展示白化语义如何直接映射为 `os.RemoveAll` 与目录遍历，检测时可通过目标目录删除与遍历模式识别，但这些删除本身也是正常层应用的组成。

### 2. createTarFile 按 tar 类型分派文件创建

原文件 `pkg/archive/tar.go` L343-400：
```go
func createTarFile(ctx context.Context, path, extractDir string, hdr *tar.Header, reader io.Reader, noSameOwner bool) error {
	// hdr.Mode is in linux format, which we can use for syscalls,
	// but for os.Foo() calls we need the mode converted to os.FileMode,
	// so use hdrInfo.Mode() (they differ for e.g. setuid bits)
	hdrInfo := hdr.FileInfo()

	switch hdr.Typeflag {
	case tar.TypeDir:
		// Create directory unless it exists as a directory already.
		// In that case we just want to merge the two
		if fi, err := os.Lstat(path); err != nil || !fi.IsDir() {
			if err := mkdir(path, hdrInfo.Mode()); err != nil {
				return err
			}
		}

	//nolint:staticcheck // TypeRegA is deprecated but we may still receive an external tar with TypeRegA
	case tar.TypeReg, tar.TypeRegA:
		file, err := openFile(path, os.O_WRONLY|os.O_CREATE|os.O_TRUNC, hdrInfo.Mode())
		if err != nil {
			return err
		}

		_, err = copyBuffered(ctx, file, reader)
		if err1 := file.Close(); err == nil {
			err = err1
		}
		if err != nil {
			return err
		}

	case tar.TypeBlock, tar.TypeChar:
		// Handle this is an OS-specific way
		if err := handleTarTypeBlockCharFifo(hdr, path); err != nil {
			return err
		}

	case tar.TypeFifo:
		// Handle this is an OS-specific way
		if err := handleTarTypeBlockCharFifo(hdr, path); err != nil {
			return err
		}

	case tar.TypeLink:
		targetPath, err := hardlinkRootPath(extractDir, hdr.Linkname)
		if err != nil {
			return err
		}

		if err := link(targetPath, path); err != nil {
			return err
		}

	case tar.TypeSymlink:
		if err := os.Symlink(hdr.Linkname, path); err != nil {
			return err
		}

```

`createTarFile` 先将 tar 模式转换为 `os.FileMode`，然后按 `hdr.Typeflag` 分派：目录在不存在或不是目录时创建；普通文件（含已弃用的 `TypeRegA`）以 `O_WRONLY|O_CREATE|O_TRUNC` 打开后缓冲复制；块设备与字符设备、FIFO 交给平台相关的 `handleTarTypeBlockCharFifo`；硬链接先解析目标路径再做 `link`；符号链接直接 `os.Symlink` 写入头中的 `Linkname`。这段是 tar 落地行为的核心分支表，链接目标与设备节点处理是安全审计的重点，但代码本身只按头字段执行，并不判断 `Linkname` 是否安全。

### 3. ApplyOpt 选项：过滤器、白化转换、属主与父目录

原文件 `pkg/archive/tar_opts.go` L51-86：
```go
func WithFilter(f Filter) ApplyOpt {
	return func(options *ApplyOptions) error {
		options.Filter = f
		return nil
	}
}

// WithConvertWhiteout uses the convert function to convert the whiteout files.
func WithConvertWhiteout(c ConvertWhiteout) ApplyOpt {
	return func(options *ApplyOptions) error {
		options.ConvertWhiteout = c
		return nil
	}
}

// WithNoSameOwner is same as '--no-same-owner` in 'tar' command.
// It'll skip attempt to preserve the owner specified in the tar archive.
func WithNoSameOwner() ApplyOpt {
	return func(options *ApplyOptions) error {
		options.NoSameOwner = true
		return nil
	}
}

// WithParents provides parent directories for resolving inherited attributes
// directory from the filesystem.
// Inherited attributes are searched from first to last, making the first
// element in the list the most immediate parent directory.
// NOTE: When applying to a filesystem which supports CoW, file attributes
// should be inherited by the filesystem.
func WithParents(p []string) ApplyOpt {
	return func(options *ApplyOptions) error {
		options.Parents = p
		return nil
	}
}
```

该段定义四个应用选项：`WithFilter` 设置条目过滤器，`WithConvertWhiteout` 替换白化转换函数，`WithNoSameOwner` 跳过按归档头保留属主（等价于 tar 的 `--no-same-owner`），`WithParents` 提供继承属性的父目录列表，注释说明继承属性从列表首个元素开始查找，且在使用写时复制文件系统时属性应由文件系统继承。选项让调用方在不改 tar 字节的情况下改变落点行为与属主/属性处理，是解释不同调用路径差异的入口。

### 4. 设备号范围校验与 trusted 扩展属性拒绝

原文件 `pkg/archive/tar_unix.go` L114-151：
```go
func handleTarTypeBlockCharFifo(hdr *tar.Header, path string) error {
	mode := uint32(hdr.Mode & 07777)
	switch hdr.Typeflag {
	case tar.TypeBlock:
		mode |= unix.S_IFBLK
	case tar.TypeChar:
		mode |= unix.S_IFCHR
	case tar.TypeFifo:
		mode |= unix.S_IFIFO
	}

	// Devmajor and Devminor come straight from the (untrusted) tar header as
	// int64, but Mkdev only takes uint32. Casting a value that does not fit
	// silently truncates it, so the node created on disk would carry a
	// different major/minor than the header declares. Reject those instead of
	// creating a mismatched device.
	if hdr.Devmajor < 0 || hdr.Devmajor > math.MaxUint32 ||
		hdr.Devminor < 0 || hdr.Devminor > math.MaxUint32 {
		return fmt.Errorf("device number %d:%d for %q out of range: %w", hdr.Devmajor, hdr.Devminor, hdr.Name, errInvalidArchive)
	}

	return mknod(path, mode, unix.Mkdev(uint32(hdr.Devmajor), uint32(hdr.Devminor)))
}

func getxattr(path, attr string) ([]byte, error) {
	b, err := sysx.LGetxattr(path, attr)
	if err == unix.ENOTSUP || err == sysx.ENODATA {
		return nil, nil
	}
	return b, err
}

func setxattr(path, key, value string) error {
	// Do not set trusted attributes
	if strings.HasPrefix(key, "trusted.") {
		return fmt.Errorf("admin attributes from archive not supported: %w", unix.ENOTSUP)
	}
	return unix.Lsetxattr(path, key, []byte(value), 0)
```

`handleTarTypeBlockCharFifo` 依据块设备、字符设备或 FIFO 头类型拼接 `S_IFBLK`/`S_IFCHR`/`S_IFIFO` 模式位。注释明确指出 `Devmajor`/`Devminor` 直接来自不可信的 tar 头且为 int64，而 `Mkdev` 只接受 uint32，越界转换会静默截断导致设备号不一致，因此代码对负值和超过 uint32 的值返回错误。随后 `setxattr` 拒绝任何以 `trusted.` 开头的扩展属性并返回 `ENOTSUP`。这两处是对不可信 tar 头字段的显式边界检查，不代表其它字段或路径穿越也受到同等限制。

### 5. gzip 与 zstd 魔数匹配器及可跳过帧

原文件 `pkg/archive/compression/compression.go` L135-172：
```go
const (
	zstdMagicSkippableStart = 0x184D2A50
	zstdMagicSkippableMask  = 0xFFFFFFF0
)

var (
	gzipMagic = []byte{0x1F, 0x8B, 0x08}
	zstdMagic = []byte{0x28, 0xb5, 0x2f, 0xfd}
)

type matcher = func([]byte) bool

func magicNumberMatcher(m []byte) matcher {
	return func(source []byte) bool {
		return bytes.HasPrefix(source, m)
	}
}

// zstdMatcher detects zstd compression algorithm.
// There are two frame formats defined by Zstandard: Zstandard frames and Skippable frames.
// See https://datatracker.ietf.org/doc/html/rfc8878#section-3 for more details.
func zstdMatcher() matcher {
	return func(source []byte) bool {
		if bytes.HasPrefix(source, zstdMagic) {
			// Zstandard frame
			return true
		}
		// skippable frame
		if len(source) < 8 {
			return false
		}
		// magic number from 0x184D2A50 to 0x184D2A5F.
		if binary.LittleEndian.Uint32(source[:4])&zstdMagicSkippableMask == zstdMagicSkippableStart {
			return true
		}
		return false
	}
}
```

代码定义 gzip 魔数 `1F 8B 08` 与 zstd 魔数 `28 B5 2F FD`，`magicNumberMatcher` 通过前缀比较构造匹配器；`zstdMatcher` 除标准帧外还识别可跳过帧：源长度至少 8 字节，且小端读取前 4 字节并与 `0xFFFFFFF0` 掩码后等于 `0x184D2A50`。该探测只看文件头魔数而不解析完整流，后续解压器仍需处理损坏或截断数据；魔数识别与解压错误可用于判断输入格式，但本身不是安全过滤。

## 二、快照器接口、元数据与 overlay/native

### 6. 快照标签常量与快照类型

原文件 `core/snapshots/snapshotter.go` L37-77：
```go
	// LabelSnapshotRef is set by the unpacker on the extraction Prepare to
	// the target chainID. A snapshotter that already has the layer commits a
	// snapshot named after this value and returns ErrAlreadyExists, which
	// makes the unpacker skip fetching and applying the layer (the remote
	// snapshot protocol). It is inherited by FilterInheritedLabels.
	LabelSnapshotRef = "containerd.io/snapshot.ref"

	// LabelSnapshotDiffID is set by the unpacker on the extraction Prepare to
	// the uncompressed digest (diffID) of the layer being unpacked.
	LabelSnapshotDiffID = "containerd.io/snapshot/diff-id"

	// LabelSnapshotUIDMapping is the label used for UID mappings
	LabelSnapshotUIDMapping = "containerd.io/snapshot/uidmapping"
	// LabelSnapshotGIDMapping is the label used for GID mappings
	LabelSnapshotGIDMapping = "containerd.io/snapshot/gidmapping"

	// LabelSnapshotMaxSize is a hint to the snapshotter that the active
	// snapshot's filesystem should be limited to the given size, in bytes
	// (decimal int64 as a string). Snapshotters that back an active
	// snapshot with a block image or support filesystem quotas should
	// honor this value; those that cannot enforce a size may ignore it.
	// Ignoring is not a failure — callers that require enforcement must
	// pick a snapshotter that supports it.
	LabelSnapshotMaxSize = "containerd.io/snapshot/max-size"

	// RebaseCap is a snapshotter capability (advertised via the plugin's metadata)
	// indicating that an active snapshot may be committed with a parent supplied at
	// Commit time (via WithParent). It lets the unpacker prepare and apply layers in
	// parallel and rebase the chain into place at commit.
	RebaseCap = "rebase"
)

// Kind identifies the kind of snapshot.
type Kind uint8

// definitions of snapshot kinds
const (
	KindUnknown Kind = iota
	KindView
	KindActive
	KindCommitted
```

该段定义快照器使用的标签与能力：`containerd.io/snapshot.ref` 由解包器在提取 Prepare 时设置为目标链 ID，已有该层的快照器可提交同名快照并返回 `ErrAlreadyExists` 让解包器跳过获取与应用；`containerd.io/snapshot/diff-id` 记录未压缩摘要；`uidmapping` 与 `gidmapping` 记录 ID 映射；`containerd.io/snapshot/max-size` 是活动快照大小提示，不能强制限制的快照器可忽略；`RebaseCap` 表示活动快照可在提交时接受父快照以支持并行解包。随后定义 `KindUnknown`、`KindView`、`KindActive`、`KindCommitted`。这组常量是理解解包幂等、并行与配额提示的文本基础。

### 7. 快照元数据事务接口与 MetaStore 结构

原文件 `core/snapshots/storage/metastore.go` L36-99：
```go
type Transactor interface {
	// Commit commits any changes made during the transaction. On error a
	// caller is expected to clean up any resources which would have relied
	// on data mutated as part of this transaction. Only writable
	// transactions can commit, non-writable must call Rollback.
	Commit() error

	// Rollback rolls back any changes made during the transaction. This
	// must be called on all non-writable transactions and aborted writable
	// transaction.
	Rollback() error
}

// Snapshot hold the metadata for an active or view snapshot transaction. The
// ParentIDs hold the snapshot identifiers for the committed snapshots this
// active or view is based on. The ParentIDs are ordered from the highest to the
// lowest base, meaning they should be applied in order from the last index to
// the first index. The first index should always be considered the active
// snapshot's immediate parent.
type Snapshot struct {
	Kind      snapshots.Kind
	ID        string
	ParentIDs []string
}

// Opt allows to customize BoltDB options. Use with care.
type Opt func(*bolt.Options) error

// MetaStore is used to store metadata related to a snapshot driver. The
// MetaStore is intended to store metadata related to name, state and
// parentage. Using the MetaStore is not required to implement a snapshot
// driver but can be used to handle the persistence and transactional
// complexities of a driver implementation.
type MetaStore struct {
	dbfile string

	dbL  sync.Mutex
	db   *bolt.DB
	opts bolt.Options
}

// NewMetaStore returns a snapshot MetaStore for storage of metadata related to
// a snapshot driver backed by a bolt file database. This implementation is
// strongly consistent and does all metadata changes in a transaction to prevent
// against process crashes causing inconsistent metadata state.
func NewMetaStore(dbfile string, opts ...Opt) (*MetaStore, error) {
	store := &MetaStore{
		dbfile: dbfile,
		opts:   *bolt.DefaultOptions,
	}

	// Disable stat usage since we never consume the data.
	// This can reduce unnecessary contention during transactions.
	// https://github.com/etcd-io/bbolt/pull/977
	store.opts.NoStatistics = true

	for _, f := range opts {
		if err := f(&store.opts); err != nil {
			return nil, err
		}
	}

	return store, nil
}
```

`Transactor` 要求可写事务调用 `Commit`、非可写或中止事务调用 `Rollback`；`Snapshot` 结构保存快照类型、ID 与按从高到低排列的 `ParentIDs`，注释说明应用顺序应从末索引到首索引，首索引始终是当前活动快照的直接父层。`MetaStore` 包装 bbolt 数据库与互斥锁，`NewMetaStore` 默认设置 `NoStatistics = true` 以减少无用统计竞争。该结构说明快照父子关系与事务原子性由元数据库维护，而具体层目录/块文件由快照器实现管理。

### 8. overlay 快照器初始化与 d_type、userxattr、index=off

原文件 `plugins/snapshots/overlay/overlay.go` L121-176：
```go
func NewSnapshotter(root string, opts ...Opt) (snapshots.Snapshotter, error) {
	var config SnapshotterConfig
	for _, opt := range opts {
		if err := opt(&config); err != nil {
			return nil, err
		}
	}

	if err := os.MkdirAll(root, 0700); err != nil {
		return nil, err
	}
	supportsDType, err := fs.SupportsDType(root)
	if err != nil {
		return nil, err
	}
	if !supportsDType {
		return nil, fmt.Errorf("%s does not support d_type. If the backing filesystem is xfs, please reformat with ftype=1 to enable d_type support", root)
	}
	if config.ms == nil {
		config.ms, err = storage.NewMetaStore(filepath.Join(root, "metadata.db"))
		if err != nil {
			return nil, err
		}
	}

	if err := os.Mkdir(filepath.Join(root, "snapshots"), 0700); err != nil && !os.IsExist(err) {
		return nil, err
	}

	if !hasOption(config.mountOptions, "userxattr") {
		// figure out whether "userxattr" option is recognized by the kernel && needed
		userxattr, err := overlayutils.NeedsUserXAttr(root)
		if err != nil {
			log.L.WithError(err).Warnf("cannot detect whether \"userxattr\" option needs to be used, assuming to be %v", userxattr)
		}
		if userxattr {
			config.mountOptions = append(config.mountOptions, "userxattr")
		}
	}

	// Mount options are last-wins in the kernel, so appending "index=off"
	// after a configured "index=on" would silently override it.
	if !hasOption(config.mountOptions, "index") && supportsIndex() {
		config.mountOptions = append(config.mountOptions, "index=off")
	}

	return &snapshotter{
		root:          root,
		ms:            config.ms,
		asyncRemove:   config.asyncRemove,
		upperdirLabel: config.upperdirLabel,
		options:       config.mountOptions,
		remapIDs:      config.remapIDs,
		slowChown:     config.slowChown,
	}, nil
}
```

`NewSnapshotter` 先创建根目录并检查底层文件系统是否支持 `d_type`，不支持时返回错误并提示 xfs 需重排（reformat）；未注入元数据库时在根目录创建 `metadata.db`，并在根下创建 `snapshots` 目录。随后若未显式配置 `userxattr`，调用 `overlayutils.NeedsUserXAttr` 探测并在需要时追加该选项；若未配置 `index` 且内核支持，则追加 `index=off`，注释说明挂载选项在内核中后值优先，避免覆盖管理员已设的 `index=on`。返回的快照器保存根目录、元数据库、异步删除、upperdir 标签、选项、ID 重映射与慢 chown 标志。

### 9. NeedsUserXAttr 的用户命名空间与内核版本判断

原文件 `plugins/snapshots/overlay/overlayutils/check.go` L178-230：
```go
// NeedsUserXAttr returns whether overlayfs should be mounted with the "userxattr" mount option.
//
// The "userxattr" option is needed for mounting overlayfs inside a user namespace with kernel >= 5.11.
//
// The "userxattr" option is NOT needed for the initial user namespace (aka "the host").
//
// Also, Ubuntu (since circa 2015) and Debian (since 10) with kernel < 5.11 can mount
// the overlayfs in a user namespace without the "userxattr" option.
//
// The corresponding kernel commit: https://github.com/torvalds/linux/commit/2d2f2d7322ff43e0fe92bf8cccdc0b09449bf2e1
// > ovl: user xattr
// >
// > Optionally allow using "user.overlay." namespace instead of "trusted.overlay."
// > ...
// > Disable redirect_dir and metacopy options, because these would allow privilege escalation through direct manipulation of the
// > "user.overlay.redirect" or "user.overlay.metacopy" xattrs.
// > ...
//
// The "userxattr" support is not exposed in "/sys/module/overlay/parameters".
func NeedsUserXAttr(d string) (bool, error) {
	if !usernsRunningInUserNS() {
		// we are the real root (i.e., the root in the initial user NS),
		// so we do never need "userxattr" opt.
		return false, nil
	}

	// tmpfs supports "user.*" xattrs only since Linux 6.6, and overlayfs mounted with
	// "userxattr" fails on a backing filesystem that rejects them.
	// Probe instead of comparing the kernel version, as the support may be backported
	// or disabled (CONFIG_TMPFS_XATTR).
	if isPathOnTmpfs(d) {
		supported, err := supportsUserXattr(d)
		if err != nil || !supported {
			return false, err
		}
	}

	// Fast path on kernels >= 5.11
	//
	// Keep in mind that distro vendors might be going to backport the patch to older kernels
	// so we can't completely remove the "slow path".
	fiveDotEleven := kernel.KernelVersion{Kernel: 5, Major: 11}
	if ok, err := kernelGreaterEqualThan(fiveDotEleven); err == nil && ok {
		return true, nil
	}

	tdRoot := filepath.Join(d, "userxattr-check")
	if err := os.RemoveAll(tdRoot); err != nil {
		log.L.WithError(err).Warnf("Failed to remove check directory %v", tdRoot)
	}

	if err := os.MkdirAll(tdRoot, 0700); err != nil {
		return false, err
```

注释说明在用户命名空间内且内核不低于 5.11 时通常需要 `userxattr`，而宿主初始用户命名空间不需要；Ubuntu/Debian 在较旧内核上有发行版补丁另说。函数在非用户命名空间直接返回 false；若备份目录在 tmpfs 上且内核 6.6 之前不支持 `user.*` 扩展属性，则探测其是否支持，不支持则不启用；内核不低于 5.11 时走快路径返回 true；旧内核走慢路径，创建临时检查目录实际尝试。该探测体现 overlayfs 选项高度依赖运行环境，检测时必须以实际挂载选项为准。

### 10. native 快照器的临时目录、父快照复制与重命名

原文件 `plugins/snapshots/native/native.go` L214-280：
```go
func (o *snapshotter) createSnapshot(ctx context.Context, kind snapshots.Kind, key, parent string, opts []snapshots.Opt) (_ []mount.Mount, err error) {
	var (
		path, td string
		s        storage.Snapshot
	)

	if kind == snapshots.KindActive || parent == "" {
		td, err = os.MkdirTemp(filepath.Join(o.root, "snapshots"), "new-")
		if err != nil {
			return nil, fmt.Errorf("failed to create temp dir: %w", err)
		}
		if err := os.Chmod(td, 0755); err != nil {
			return nil, fmt.Errorf("failed to chmod %s to 0755: %w", td, err)
		}
		defer func() {
			if err != nil {
				if td != "" {
					if err1 := os.RemoveAll(td); err1 != nil {
						err = fmt.Errorf("remove failed: %v: %w", err1, err)
					}
				}
				if path != "" {
					if err1 := os.RemoveAll(path); err1 != nil {
						err = fmt.Errorf("failed to remove path: %v: %w", err1, err)
					}
				}
			}
		}()
	}

	err = o.ms.WithTransaction(ctx, true, func(ctx context.Context) error {
		s, err = storage.CreateSnapshot(ctx, kind, key, parent, opts...)
		if err != nil {
			return fmt.Errorf("failed to create snapshot: %w", err)
		}

		if td != "" {
			if len(s.ParentIDs) > 0 {
				parent := o.getSnapshotDir(s.ParentIDs[0])
				xattrErrorHandler := func(dst, src, xattrKey string, copyErr error) error {
					// security.* xattr cannot be copied in most cases (moby/buildkit#1189)
					log.G(ctx).WithError(copyErr).Debugf("failed to copy xattr %q", xattrKey)
					return nil
				}
				copyDirOpts := []fs.CopyDirOpt{
					fs.WithXAttrErrorHandler(xattrErrorHandler),
				}
				if err = fs.CopyDir(td, parent, copyDirOpts...); err != nil {
					return fmt.Errorf("copying of parent failed: %w", err)
				}
			}

			path = o.getSnapshotDir(s.ID)
			if err = os.Rename(td, path); err != nil {
				return fmt.Errorf("failed to rename: %w", err)
			}
			td = ""
		}

		return nil
	})
	if err != nil {
		return nil, err
	}

	return o.mounts(s), nil
}
```

`createSnapshot` 对活动快照或无父快照的请求先在 `snapshots` 下创建临时目录并设为 0755，失败时延迟删除临时目录与目标路径；随后在元数据事务中调用 `storage.CreateSnapshot` 创建记录。若存在父快照，会把父快照目录内容复制到临时目录，复制选项带 `WithXAttrErrorHandler` 并只记录 `security.*` 等扩展属性复制失败的调试日志而不报错；最后把临时目录重命名为快照目录。该实现以整目录复制获得写时复制语义，没有内核 CoW 支持，且扩展属性复制失败可被忽略。

### 11. walking differ 的 Compare、压缩类型选择与内容写入

原文件 `plugins/diff/walking/differ.go` L60-125：
```go
// Compare creates a diff between the given mounts and uploads the result
// to the content store.
func (s *walkingDiff) Compare(ctx context.Context, lower, upper []mount.Mount, opts ...diff.Opt) (d ocispec.Descriptor, err error) {
	var config diff.Config
	for _, opt := range opts {
		if err := opt(&config); err != nil {
			return emptyDesc, err
		}
	}
	if tm := epoch.FromContext(ctx); tm != nil && config.SourceDateEpoch == nil {
		config.SourceDateEpoch = tm
	}

	var writeDiffOpts []archive.WriteDiffOpt
	if config.SourceDateEpoch != nil {
		writeDiffOpts = append(writeDiffOpts, archive.WithSourceDateEpoch(config.SourceDateEpoch))
	}

	compressionType := compression.Uncompressed
	if config.Compressor != nil {
		if config.MediaType == "" {
			return emptyDesc, errors.New("media type must be explicitly specified when using custom compressor")
		}
		compressionType = compression.Unknown
	} else {
		if config.MediaType == "" {
			config.MediaType = ocispec.MediaTypeImageLayerGzip
		}

		switch config.MediaType {
		case ocispec.MediaTypeImageLayer:
		case ocispec.MediaTypeImageLayerGzip:
			compressionType = compression.Gzip
		case ocispec.MediaTypeImageLayerZstd:
			compressionType = compression.Zstd
		default:
			return emptyDesc, fmt.Errorf("unsupported diff media type: %v: %w", config.MediaType, errdefs.ErrNotImplemented)
		}
	}

	var ocidesc ocispec.Descriptor
	if err := mount.WithTempMount(ctx, lower, func(lowerRoot string) error {
		return mount.WithReadonlyTempMount(ctx, upper, func(upperRoot string) error {
			var newReference bool
			if config.Reference == "" {
				newReference = true
				config.Reference = uniqueRef()
			}

			cw, err := s.store.Writer(ctx,
				content.WithRef(config.Reference),
				content.WithDescriptor(ocispec.Descriptor{
					MediaType: config.MediaType, // most contentstore implementations just ignore this
				}))
			if err != nil {
				return fmt.Errorf("failed to open writer: %w", err)
			}

			// errOpen is set when an error occurs while the content writer has not been
			// committed or closed yet to force a cleanup
			var errOpen error
			defer func() {
				if errOpen != nil {
					cw.Close()
					if newReference {
						if abortErr := s.store.Abort(ctx, config.Reference); abortErr != nil {
```

`Compare` 先应用差异选项并继承上下文中的 `SourceDateEpoch`；若提供自定义压缩器则要求显式媒体类型，否则默认媒体类型为 `application/vnd.oci.image.layer.v1.tar+gzip`，并按媒体类型选择未压缩、gzip 或 zstd，遇到不支持的类型返回未实现错误。随后在临时挂载的 lower 与 upper 目录上打开 content store writer，引用为空时生成唯一引用；错误路径会关闭 writer 并在新引用时中止 ingest。该段说明了从快照差异生成层 blob 时的默认格式、时间戳继承与写入清理。

## 三、blockfile、EROFS 与只读 blob 源

### 12. blockfile 快照器的 scratch、文件系统与 loop 选项

原文件 `plugins/snapshots/blockfile/blockfile.go` L137-165：
```go
	scratch := filepath.Join(root, "scratch")
	createScratch := config.recreateScratch
	if !createScratch {
		if _, err := os.Stat(scratch); err != nil {
			if !os.IsNotExist(err) {
				return nil, fmt.Errorf("unable to stat scratch file: %w", err)
			}
			createScratch = true
		}
	}
	if createScratch {
		if config.scratchGenerator == nil {
			return nil, fmt.Errorf("no scratch file generator: %w", plugin.ErrSkipPlugin)
		}
		if err := config.scratchGenerator(scratch); err != nil {
			return nil, fmt.Errorf("failed to generate scratch file: %w", err)
		}
	}

	if config.fsType == "" {
		config.fsType = "ext4"
	}

	if config.mountOptions == nil {
		config.mountOptions = []string{"loop"}
	}

	if !slices.Contains(config.mountOptions, "loop") {
		config.mountOptions = append(config.mountOptions, "loop")
```

初始化时定位 `root/scratch`：配置未要求重建时若文件不存在则创建，需要创建但没有 `scratchGenerator` 时返回跳过插件错误，生成失败则报错。随后默认 `fsType` 为 `ext4`，挂载选项默认 `loop`，若配置中没有 `loop` 会追加。该段说明 blockfile 快照器依赖可执行 scratch 生成器与 loop 挂载先决条件，默认值也决定了它在容器环境中的可用性；这些步骤本专题未执行。

### 13. blockfile 用量计算与父快照差值

原文件 `plugins/snapshots/blockfile/blockfile.go` L245-269：
```go
			st, err := os.Stat(o.getBlockFile(id))
			if err != nil {
				return err
			}
			usage.Size = st.Size()
			usage.Inodes = 1
		}

		if info.Parent != "" {
			// GetInfo returns total number of bytes used by a snapshot (including parent).
			// So subtract parent usage in order to get delta consumed by layer itself.
			_, _, parentUsage, err := storage.GetInfo(ctx, info.Parent)
			if err != nil {
				return err
			}

			usage.Size -= parentUsage.Size
		}

		return err
	})
	if err != nil {
		return snapshots.Usage{}, err
	}

```

该段在统计快照用量时 `Stat` 块文件取得 `Size` 并把 inode 数固定为 1；若快照有父层，则调用 `storage.GetInfo` 读取父快照累计用量并从本快照用量中减去，得到本层增量。注释说明 `GetInfo` 返回的是包含父层的总用量。该计算是快照器配额与层大小统计的依据，但只读取文件大小而非块文件内部实际占用，观测时应结合文件系统级统计。

### 14. EROFS 快照器初始化：dm-verity、缓存与路径限制

原文件 `plugins/snapshots/erofs/erofs.go` L165-215：
```go
	}

	if config.dmverityMode != "auto" && config.dmverityMode != "on" && config.dmverityMode != "off" {
		return nil, fmt.Errorf("invalid dmverity_mode %q: must be \"auto\", \"on\", or \"off\"", config.dmverityMode)
	}

	if config.dmverityMode == "on" {
		supported, err := dmverity.IsSupported()
		if err != nil {
			return nil, fmt.Errorf("failed to check dm-verity support: %w", err)
		}
		if !supported {
			return nil, fmt.Errorf("dmverity_mode is 'on' but dm-verity is not supported on this system")
		}
	}

	if err := os.MkdirAll(root, 0700); err != nil {
		return nil, err
	}

	if config.defaultSize == 0 {
		// If not block mode, check root compatibility
		if err := checkCompatibility(root); err != nil {
			return nil, err
		}
	}

	// A cache hit is served straight from a shared, operator-owned blob, so
	// enabling fsverity or IMMUTABLE_FL would mutate a blob other snapshots are
	// using. Both are rejected here; dm-verity is the cache's integrity
	// mechanism.
	if len(config.layerContentCaches) > 0 {
		if config.enableFsverity {
			return nil, fmt.Errorf("enable_fsverity is incompatible with layer_content_caches; use dm-verity for cache integrity")
		}
		if config.setImmutable {
			return nil, fmt.Errorf("set_immutable is incompatible with layer_content_caches")
		}

		// A cache dir is recorded in a snapshot and mounted later. A relative
		// path would resolve against the working directory of whichever
		// process performs the mount. The check is only lexical:
		// dirs are not required to exist, as a missing one just yields a cache
		// miss and may well be provisioned after startup.
		for _, dir := range config.layerContentCaches {
			if !filepath.IsAbs(dir) {
				return nil, fmt.Errorf("layer_content_caches %q must be an absolute path", dir)
			}
		}

		log.L.WithField("dirs", config.layerContentCaches).Info("erofs layer content cache enabled")
```

初始化校验 `dmverityMode` 只能是 `auto`、`on` 或 `off`；为 `on` 时调用 `dmverity.IsSupported`，不支持则报错。随后创建根目录；非块模式时执行 `checkCompatibility(root)`。若配置了层内容缓存，注释说明缓存命中会直接从共享的运维方 blob 提供，因此同时启用 `enableFsverity` 或 `setImmutable` 会修改其它快照共享的 blob，代码直接拒绝这两个选项并提示使用 dm-verity 作为缓存完整性机制；缓存目录还要求必须是绝对路径（仅做词法检查，不要求目录已存在）。这些是 EROFS 层缓存与完整性模式的静态约束。

### 15. EROFS blob 源类型、标签与共享所有权

原文件 `plugins/snapshots/erofs/blobsource.go` L37-100：
```go
// clear these labels either. They stay readable: Stat and Walk report the
// backend's labels alongside the metadata store's.
const labelPrefix = "io.containerd.erofs.v1/"

const (
	// blobSourceKindLabel records where a snapshot's layer blob comes from.
	blobSourceKindLabel = labelPrefix + "blob.source"
	// blobSourceRefLabel records which blob, in the form the kind defines. A
	// cache ref is an absolute path.
	blobSourceRefLabel = labelPrefix + "blob.ref"
)

// blobSourceKind identifies where a snapshot's layer blob comes from, which
// determines what may be done with it. How a layer is composed into a mount does
// not depend on its kind.
type blobSourceKind string

const (
	// blobSourceLocal is a blob stored in the snapshot directory itself,
	// written there by a differ. A snapshot that records no source has one.
	blobSourceLocal blobSourceKind = ""

	// blobSourceCache is a blob in an operator-owned layer content cache,
	// shared with every other snapshot of that layer. It is pre-converted, so
	// it is complete before anything is applied. It must never be written to.
	blobSourceCache blobSourceKind = "cache"
)

// blobSource records where a snapshot's layer blob comes from. Ref is
// kind-specific and empty for a local blob; for a cached one it is the absolute
// path of the cache entry, which is mounted directly.
type blobSource struct {
	Kind blobSourceKind
	Ref  string
}

// populated reports whether the blob is already complete when the snapshot is
// prepared. Nothing is fetched or applied into such a snapshot. Committing it
// does not convert anything.
func (b blobSource) populated() bool {
	return b.Kind != blobSourceLocal
}

// owned reports whether the blob belongs to this snapshot alone. Such a blob may
// be written, have its attributes changed, and be removed with the snapshot. A
// blob from any other source is shared and must be left untouched.
func (b blobSource) owned() bool {
	return b.Kind == blobSourceLocal
}

// labels returns the labels recording this source. A local blob does not record
// one. It returns nil for such a blob.
func (b blobSource) labels() map[string]string {
	if !b.populated() {
		return nil
	}
	return map[string]string{
		blobSourceKindLabel: string(b.Kind),
		blobSourceRefLabel:  b.Ref,
	}
}

// blobSourceFromInfo returns the blob source recorded on a snapshot, or a local
// one if the snapshot does not record a source.
```

该文件定义标签前缀 `io.containerd.erofs.v1/` 以及 blob 源种类与引用标签：本地 blob 不记录来源，缓存 blob 记录 `cache` 与缓存条目的绝对路径。`populated` 在种类不是本地时返回真，表示快照准备时 blob 已完成、不再获取或应用；`owned` 只在本地种类时为真，表示可写入、改属性并随快照删除，共享缓存 blob 必须保持只读。`labels` 把非本地来源的种类型与路径写入标签。该段把“共享缓存不可写”的语义映射为静态判断函数与标签，是只读层保护的关键边界。

### 16. EROFS differ 的只读快照拒绝与媒体类型判定

原文件 `plugins/diff/erofs/differ.go` L105-160：
```go
func (s erofsDiff) Apply(ctx context.Context, desc ocispec.Descriptor, mounts []mount.Mount, opts ...diff.ApplyOpt) (d ocispec.Descriptor, err error) {
	ctx, span := tracing.StartSpan(ctx, tracing.Name(spanPrefix, "Apply"))
	span.SetAttributes(
		tracing.Attribute("layer.media.type", desc.MediaType),
		tracing.Attribute("layer.media.size", desc.Size),
		tracing.Attribute("layer.media.digest", desc.Digest.String()),
	)

	t1 := time.Now()
	var mode string
	defer func() {
		span.SetStatus(err)
		span.End()

		if err == nil {
			log.G(ctx).WithFields(log.Fields{
				"d":      time.Since(t1),
				"digest": desc.Digest,
				"size":   desc.Size,
				"media":  desc.MediaType,
				"mode":   mode,
			}).Debugf("diff applied")
		}
	}()

	// Read-only mounts belong to a snapshot the snapshotter populated itself,
	// for example from a layer content cache. The layer is already there and is
	// shared with every other snapshot of it. Applying would write to content
	// this differ does not own. The unpacker reads the same mounts and skips
	// such a layer before it reaches here.
	//
	// The error is ErrFailedPrecondition. The diff service falls through to the
	// next differ only on ErrNotImplemented. Another differ would fail on this
	// layer for the same reason.
	if len(mounts) > 0 && mounts[len(mounts)-1].ReadOnly() {
		return emptyDesc, fmt.Errorf("cannot apply to a read-only snapshot, its content is already populated: %w", errdefs.ErrFailedPrecondition)
	}

	var (
		erofsLayerType string
		fastcopy       bool
	)
	diffLayerType := desc.MediaType
	native := erofsutils.IsErofsMediaType(diffLayerType)
	if native {
		base, ext, hasExt := strings.Cut(diffLayerType, "+")
		// Mimic the OCI layer for EROFS blobs for diff.NewProcessorChain(), so
		// there is no need to bother with too much unrelated logic for now.
		diffLayerType = ocispec.MediaTypeImageLayer
		if hasExt {
			// `+zstd` indicates that the original EROFS blob is additionally
			// compressed with standard zstd streams.
			// Only `+zstd` is considered since it is more performant than gzip
			// and has useful features like skippable frames.
			if ext != "zstd" {
				return emptyDesc, fmt.Errorf("unsupported erofs layer suffix: %s", ext)
```

`Apply` 记录耗时并在成功时输出带 digest、大小、媒体类型与 mode 的调试日志；若挂载列表最后一个挂载为只读，直接返回包装 `ErrFailedPrecondition` 的错误，注释说明只读挂载属于快照器自行填充的快照（例如来自层内容缓存），内容已存在且被其它快照共享，再应用会写入此 differ 不拥有的内容，且解包器会在到达这里前跳过此类层。随后判断媒体类型是否为 EROFS 原生类型并解析可能的 `+` 扩展名。该错误类型选择是有意的，因为差异服务只在 `ErrNotImplemented` 时回退到下一个 differ。
