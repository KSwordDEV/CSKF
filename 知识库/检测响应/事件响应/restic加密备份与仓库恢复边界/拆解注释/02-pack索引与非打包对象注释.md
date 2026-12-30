# restic pack、索引与非打包对象注释

本篇围绕 restic 标签 `v0.20.0` 固定提交中的 pack 写入与加密头部、条目类型与硬上限、非打包对象的加解密与压缩协议、写入回读校验、仓库初始化防重入以及索引内存模型、落盘阈值、JSON 格式与状态机，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 restic、Go 工具链、zstd 或任何依赖，未创建或修改任何仓库、pack 或索引；全部机制判断未执行、未实测。行号均相对 `上游原文/restic-v0.20.0/`。本篇节选 15 处。

## 一、pack 写入、头部与硬上限

### 1. Packer.Add 写入 blob 并记录偏移与未压缩长度

原文件 `internal/repository/pack/pack.go` L41-69：
```go
func (p *Packer) Add(t restic.BlobType, id restic.ID, data []byte, uncompressedLength int) (int, error) {
	p.m.Lock()
	defer p.m.Unlock()

	if p.err != nil {
		return 0, errors.Join(ErrBroken, p.err)
	}

	n, err := p.wr.Write(data)
	if err != nil {
		p.err = errors.Wrap(err, "Write")
		return n, p.err
	}
	if n != len(data) {
		p.err = errors.New("short write")
		return n, p.err
	}

	c := Blob{
		BlobHandle:         restic.BlobHandle{Type: t, ID: id},
		Length:             uint(n),
		Offset:             p.bytes,
		UncompressedLength: uint(uncompressedLength),
	}
	p.bytes += uint(n)
	p.blobs = append(p.blobs, c)

	return n + CalculateEntrySize(c.IsCompressed()), nil
}
```

`Add` 加锁后检查 `p.err`，若已出错返回 `ErrBroken` 包装错误；随后把已加密的 `data` 写入底层 writer，短写视为错误，并记录 `Blob` 条目：类型与 ID、`Length`、`Offset`（当前已写字节数）、`UncompressedLength`，随后累加 `p.bytes` 并把条目追加到 `p.blobs`。返回值为数据长度加上按是否压缩计算的头部条目大小。该段决定 pack 内各 blob 的偏移布局，偏移与长度受后续 uint32 限制约束。

### 2. Packer.Finalize 生成加密头部、追加长度并回读校验

原文件 `internal/repository/pack/pack.go` L92-130：
```go
func (p *Packer) Finalize() error {
	p.m.Lock()
	defer p.m.Unlock()

	if p.err != nil {
		return errors.Join(ErrBroken, p.err)
	}

	header, err := makeHeader(p.blobs)
	if err != nil {
		return err
	}

	encryptedHeader := make([]byte, 0, crypto.CiphertextLength(len(header)))
	nonce := crypto.NewRandomNonce()
	encryptedHeader = append(encryptedHeader, nonce...)
	encryptedHeader = p.k.Seal(encryptedHeader, nonce, header, nil)
	encryptedHeader = binary.LittleEndian.AppendUint32(encryptedHeader, uint32(len(encryptedHeader)))

	if err := verifyHeader(p.k, encryptedHeader, p.blobs); err != nil {
		//nolint:revive,staticcheck // ignore linter warnings about error message spelling
		return fmt.Errorf("Detected data corruption while writing pack-file header: %w\nCorrupted data is either caused by hardware issues or software bugs. Please open an issue at https://github.com/restic/restic/issues/new/choose for further troubleshooting.", err)
	}

	// append the header
	n, err := p.wr.Write(encryptedHeader)
	if err != nil {
		p.err = errors.Wrap(err, "Write")
		return p.err
	}

	if n != len(encryptedHeader) {
		p.err = errors.New("wrong number of bytes written")
		return p.err
	}
	p.bytes += uint(len(encryptedHeader))

	return nil
}
```

`Finalize` 在锁内先通过 `makeHeader` 构造明文头部，生成随机 nonce 并把头部用密钥 `Seal` 加密，然后在末尾以小端 uint32 追加加密头部长度（含自身）。写入前调用 `verifyHeader` 解密回读比对条目，不一致时返回 `Detected data corruption while writing pack-file header` 并附带介质或内存问题的长提示；随后把加密头部写入 writer，检查写入字节数是否完全一致。由此 pack 尾部顺序为加密头部加四字节长度，且写入前先自检。

### 3. makeHeader 的四种条目类型与长度字段

原文件 `internal/repository/pack/pack.go` L160-188：
```go
func makeHeader(blobs []Blob) ([]byte, error) {
	buf := make([]byte, 0, len(blobs)*int(entrySize))

	for _, b := range blobs {
		switch {
		case b.Type == restic.DataBlob && b.UncompressedLength == 0:
			buf = append(buf, 0)
		case b.Type == restic.TreeBlob && b.UncompressedLength == 0:
			buf = append(buf, 1)
		case b.Type == restic.DataBlob && b.UncompressedLength != 0:
			buf = append(buf, 2)
		case b.Type == restic.TreeBlob && b.UncompressedLength != 0:
			buf = append(buf, 3)
		default:
			return nil, errors.Errorf("invalid blob type %v", b.Type)
		}

		var lenLE [4]byte
		binary.LittleEndian.PutUint32(lenLE[:], uint32(b.Length))
		buf = append(buf, lenLE[:]...)
		if b.UncompressedLength != 0 {
			binary.LittleEndian.PutUint32(lenLE[:], uint32(b.UncompressedLength))
			buf = append(buf, lenLE[:]...)
		}
		buf = append(buf, b.ID[:]...)
	}

	return buf, nil
}
```

`makeHeader` 遍历每个 blob，按类型与 `UncompressedLength` 是否为零写出首字节：未压缩数据为 0、未压缩 tree 为 1、压缩数据为 2、压缩 tree 为 3，其它组合返回 `invalid blob type %v`。随后以小端 uint32 写入密文长度，压缩条目再写入未压缩长度，最后追加 32 字节 blob ID。该编码是头部解析与版本 2 压缩语义的基础，类型字节错误会直接导致 pack 无法解析。

### 4. pack 头部长度、最大尺寸与预取条目数常量

原文件 `internal/repository/pack/pack.go` L246-266：
```go
var (
	// we require at least one entry in the header, and one blob for a pack file
	minFileSize = plainEntrySize + crypto.Extension + uint(headerLengthSize)
)

const (
	// size of the header-length field at the end of the file; it is a uint32
	headerLengthSize = 4
	// headerSize is the header's constant overhead (independent of #entries)
	headerSize = headerLengthSize + crypto.Extension

	// MaxHeaderSize is the max size of header including header-length field
	MaxHeaderSize = 16*1024*1024 + headerLengthSize
	// number of header entries to download as part of header-length request
	eagerEntries = 15
)

var (
	// MaxHeaderEntries is the number of entries a pack file can contain at most
	MaxHeaderEntries = (MaxHeaderSize - headerSize) / entrySize
)
```

常量区定义 `minFileSize`（至少一个条目加头部开销）、`headerLengthSize = 4`、`headerSize = headerLengthSize + crypto.Extension`、`MaxHeaderSize = 16*1024*1024 + headerLengthSize` 与 `eagerEntries = 15`；`MaxHeaderEntries` 由最大头部大小减固定头部开销再除以条目大小得到。该组上限约束单个 pack 头部与条目数量，也是解析阶段拒绝超大或过短头部的依据。

## 二、非打包对象、写入回读与仓库初始化

### 5. LoadUnpacked 的配置 ID 归零、长度检查与解密分支

原文件 `internal/repository/repository.go` L189-215：
```go
func (r *Repository) LoadUnpacked(ctx context.Context, t restic.FileType, id restic.ID) ([]byte, error) {
	debug.Log("load %v with id %v", t, id)

	if t == restic.ConfigFile {
		id = restic.ID{}
	}

	buf, err := r.LoadRaw(ctx, t, id)
	if err != nil {
		return nil, err
	}

	if len(buf) < crypto.CiphertextLength(0) {
		return nil, fmt.Errorf("invalid data in %v file, too short", t)
	}

	nonce, ciphertext := buf[:r.key.NonceSize()], buf[r.key.NonceSize():]
	plaintext, err := r.key.Open(ciphertext[:0], nonce, ciphertext, nil)
	if err != nil {
		return nil, err
	}
	if t != restic.ConfigFile {
		return r.decompressUnpacked(plaintext)
	}

	return plaintext, nil
}
```

`LoadUnpacked` 对配置文件把 ID 归零，再调用 `LoadRaw` 读取原始字节；长度不足 `CiphertextLength(0)` 时返回 `invalid data in %v file, too short`；随后切分 nonce 与密文并调用密钥 `Open`，失败直接返回错误。除配置文件外，明文还要经过 `decompressUnpacked`。该流程说明配置对象无 ID 且不压缩，其余非打包对象按密文存储且版本 2 可能带压缩头。

### 6. saveAndEncrypt 的版本 2 压缩决策、加密与回读

原文件 `internal/repository/repository.go` L384-427：
```go
func (r *Repository) saveAndEncrypt(ctx context.Context, t restic.BlobType, data []byte, id restic.ID) (size int, err error) {
	debug.Log("save id %v (%v, %d bytes)", id, t, len(data))

	uncompressedLength := 0
	if r.cfg.Version > 1 {
		// we have a repo v2, so compression is available. if the user opts to
		// not compress, we won't compress any data, but everything else is
		// compressed.
		// uncompressedLength != 0 is used to indicate compressed data. Thus, a zero-sized blob
		// cannot be compressed. This special case is only relevant for tests, normal operation does not
		// generate zero-sized blobs.
		if len(data) > 0 && (r.opts.Compression != CompressionOff || t != restic.DataBlob) {
			uncompressedLength = len(data)
			data = r.getZstdEncoder().EncodeAll(data, nil)
		}
	}

	nonce := crypto.NewRandomNonce()

	ciphertext := make([]byte, 0, crypto.CiphertextLength(len(data)))
	ciphertext = append(ciphertext, nonce...)

	// encrypt blob
	ciphertext = r.key.Seal(ciphertext, nonce, data, nil)

	if err := r.verifyCiphertext(ciphertext, uncompressedLength, id); err != nil {
		//nolint:revive,staticcheck // ignore linter warnings about error message spelling
		return 0, fmt.Errorf("Detected data corruption while saving blob %v: %w\nCorrupted blobs are either caused by hardware issues or software bugs. Please open an issue at https://github.com/restic/restic/issues/new/choose for further troubleshooting.", id, err)
	}

	// find suitable packer and add blob
	var pm *packerManager

	switch t {
	case restic.TreeBlob:
		pm = r.treePM
	case restic.DataBlob:
		pm = r.dataPM
	default:
		panic(fmt.Sprintf("invalid type: %v", t))
	}

	return pm.SaveBlob(ctx, t, id, ciphertext, uncompressedLength)
}
```

`saveAndEncrypt` 在仓库版本大于 1 且数据非空时，按压缩选项决定是否 zstd 压缩：数据 blob 仅在 `Compression != Off` 时压缩，tree blob 总是压缩，压缩时把原始长度记入 `uncompressedLength` 作为标记；零长度 blob 不压缩。随后生成随机 nonce、追加并调用 `Seal` 加密，接着 `verifyCiphertext` 解密回读校验，失败返回 `Detected data corruption while saving blob`；校验通过后按类型选择 `treePM` 或 `dataPM` 调用 `SaveBlob`。这说明版本 2 中 tree 与 data 分 pack 写入，且每次写入都默认回读。

### 7. verifyCiphertext 的解密、解压与哈希比对

原文件 `internal/repository/repository.go` L429-452：
```go
func (r *Repository) verifyCiphertext(buf []byte, uncompressedLength int, id restic.ID) error {
	if r.opts.NoExtraVerify {
		return nil
	}

	nonce, ciphertext := buf[:r.key.NonceSize()], buf[r.key.NonceSize():]
	plaintext, err := r.key.Open(nil, nonce, ciphertext, nil)
	if err != nil {
		return fmt.Errorf("decryption failed: %w", err)
	}
	if uncompressedLength != 0 {
		// DecodeAll will allocate a slice if it is not large enough since it
		// knows the decompressed size (because we're using EncodeAll)
		plaintext, err = r.getZstdDecoder().DecodeAll(plaintext, nil)
		if err != nil {
			return fmt.Errorf("decompression failed: %w", err)
		}
	}
	if !restic.Hash(plaintext).Equal(id) {
		return errors.New("hash mismatch")
	}

	return nil
}
```

`verifyCiphertext` 在 `NoExtraVerify` 为真时直接返回 nil；否则切分 nonce 与密文、调用 `Open` 解密，失败包装为 `decryption failed`；若 `uncompressedLength` 非零则调用 zstd 解码器解压，失败包装为 `decompression failed`；最后计算明文哈希并与期望 ID 比较，不相等返回 `hash mismatch`。该函数是 `--no-extra-verify` 开关的作用点，也是哈希不符错误的直接来源。

### 8. compressUnpacked 与 decompressUnpacked 的版本字节协议

原文件 `internal/repository/repository.go` L454-486：
```go
func (r *Repository) compressUnpacked(p []byte) ([]byte, error) {
	// compression is only available starting from version 2
	if r.cfg.Version < 2 {
		return p, nil
	}

	// version byte
	out := []byte{2}
	out = r.getZstdEncoder().EncodeAll(p, out)
	return out, nil
}

func (r *Repository) decompressUnpacked(p []byte) ([]byte, error) {
	// compression is only available starting from version 2
	if r.cfg.Version < 2 {
		return p, nil
	}

	if len(p) == 0 {
		// too short for version header
		return p, nil
	}
	if p[0] == '[' || p[0] == '{' {
		// probably raw JSON
		return p, nil
	}
	// version
	if p[0] != 2 {
		return nil, errors.New("not supported encoding format")
	}

	return r.getZstdDecoder().DecodeAll(p[1:], nil)
}
```

仓库版本小于 2 时两个函数直接原样返回；`compressUnpacked` 在版本 2 下输出首字节 `2` 再接 zstd 压缩数据。`decompressUnpacked` 对空输入原样返回；若首字节为 `[` 或 `{` 则视为未压缩 JSON 原样返回；首字节不是 2 时返回 `not supported encoding format`；否则对剩余字节做 zstd 解码。该协议说明版本 2 的非打包对象明文可能以编码版本字节开头，同时兼容旧式未压缩 JSON。

### 9. saveUnpacked 的压缩、加密、回读与存储 ID 规则

原文件 `internal/repository/repository.go` L498-557：
```go
func (r *Repository) saveUnpacked(ctx context.Context, t restic.FileType, buf []byte) (id restic.ID, err error) {
	p := buf
	if t != restic.ConfigFile {
		p, err = r.compressUnpacked(p)
		if err != nil {
			return restic.ID{}, err
		}
	}

	ciphertext := crypto.NewBlobBuffer(len(p))
	ciphertext = ciphertext[:0]
	nonce := crypto.NewRandomNonce()
	ciphertext = append(ciphertext, nonce...)

	ciphertext = r.key.Seal(ciphertext, nonce, p, nil)

	if err := r.verifyUnpacked(ciphertext, t, buf); err != nil {
		//nolint:revive,staticcheck // ignore linter warnings about error message spelling
		return restic.ID{}, fmt.Errorf("Detected data corruption while saving file of type %v: %w\nCorrupted data is either caused by hardware issues or software bugs. Please open an issue at https://github.com/restic/restic/issues/new/choose for further troubleshooting.", t, err)
	}

	if t == restic.ConfigFile {
		id = restic.ID{}
	} else {
		id = restic.Hash(ciphertext)
	}
	h := backend.Handle{Type: backend.FileType(t), Name: id.String()}

	err = r.be.Save(ctx, h, backend.NewByteReader(ciphertext, r.be.Hasher()))
	if err != nil {
		debug.Log("error saving blob %v: %v", h, err)
		return restic.ID{}, err
	}

	debug.Log("blob %v saved", h)
	return id, nil
}

func (r *Repository) verifyUnpacked(buf []byte, t restic.FileType, expected []byte) error {
	if r.opts.NoExtraVerify {
		return nil
	}

	nonce, ciphertext := buf[:r.key.NonceSize()], buf[r.key.NonceSize():]
	plaintext, err := r.key.Open(nil, nonce, ciphertext, nil)
	if err != nil {
		return fmt.Errorf("decryption failed: %w", err)
	}
	if t != restic.ConfigFile {
		plaintext, err = r.decompressUnpacked(plaintext)
		if err != nil {
			return fmt.Errorf("decompression failed: %w", err)
		}
	}

	if !bytes.Equal(plaintext, expected) {
		return errors.New("data mismatch")
	}
	return nil
}
```

`saveUnpacked` 对非配置对象先调用 `compressUnpacked`；随后生成随机 nonce 并加密，调用 `verifyUnpacked` 回读解密、解压并与原始字节逐字节比较，失败返回 `Detected data corruption while saving file of type %v`；配置文件 ID 设为空，其余对象 ID 取密文 SHA-256，再以对应 `backend.FileType` 构造句柄并保存。`verifyUnpacked` 同样受 `NoExtraVerify` 控制，失败分别返回 `decryption failed`、`decompression failed` 或 `data mismatch`。该段把非打包对象的命名与校验规则写清。

### 10. Repository.Init 的版本检查、配置/密钥/快照防重入

原文件 `internal/repository/repository.go` L893-935：
```go
// Init creates a new master key with the supplied password, initializes and
// saves the repository config.
func (r *Repository) Init(ctx context.Context, version uint, password string, chunkerPolynomial *chunker.Pol) error {
	if version > restic.MaxRepoVersion {
		return fmt.Errorf("repository version %v too high", version)
	}

	if version < restic.MinRepoVersion {
		return fmt.Errorf("repository version %v too low", version)
	}

	_, err := r.be.Stat(ctx, backend.Handle{Type: backend.ConfigFile})
	if err != nil && !r.be.IsNotExist(err) {
		return err
	}
	if err == nil {
		return errors.New("repository master key and config already initialized")
	}
	// double check to make sure that a repository is not accidentally reinitialized
	// if the backend somehow fails to stat the config file. An initialized repository
	// must always contain at least one key file.
	if err := r.List(ctx, restic.KeyFile, func(_ restic.ID, _ int64) error {
		return errors.New("repository already contains keys")
	}); err != nil {
		return err
	}
	// Also check for snapshots to detect repositories with a misconfigured retention
	// policy that deletes files older than x days. For such repositories usually the
	// config and key files are removed first and therefore the check would not detect
	// the old repository.
	if err := r.List(ctx, restic.SnapshotFile, func(_ restic.ID, _ int64) error {
		return errors.New("repository already contains snapshots")
	}); err != nil {
		return err
	}

	cfg, err := restic.CreateConfig(version, chunkerPolynomial)
	if err != nil {
		return err
	}

	return r.init(ctx, password, cfg)
}
```

`Init` 先检查版本不高于 `MaxRepoVersion`、不低于 `MinRepoVersion`，错误文本分别为 `repository version %v too high` 与 `too low`；随后 `Stat` 配置文件，已存在返回 `repository master key and config already initialized`；为防后端 stat 失败导致误判，又列举密钥文件，存在则返回 `repository already contains keys`；再列举快照，存在则返回 `repository already contains snapshots`（注释解释用于检测保留策略误删配置与密钥的旧仓库）。最后创建配置并调用 `init` 生成主密钥与密钥文件。该防重入序列说明初始化失败与已有仓库的判据。

## 三、索引内存模型、落盘阈值与状态机

### 11. 索引条目 56 字节与每 blob 约 62 字节的内存模型

原文件 `internal/repository/index/index.go` L24-52：
```go
// In large repositories, millions of blobs are stored in the repository
// and restic needs to store an index entry for each blob in memory for
// most operations.
// Hence the index data structure defined here is one of the main contributions
// to the total memory requirements of restic.
//
// We store the index entries in indexMaps. In these maps, entries take 56
// bytes each, plus 8/4 = 2 bytes of unused pointers on average, not counting
// malloc and header struct overhead and ignoring duplicates (those are only
// present in edge cases and are also removed by prune runs).
// (The 56-byte entry is: id 32 + next 8 + packIndex 4 + offset 4 + length 4 +
// uncompressedLength 4. The `next` word also carries a bloom filter in its
// upper bits, see indexmap.go.)
//
// In the index entries, we need to reference the packID. As one pack may
// contain many blobs the packIDs are saved in a separate array and only the index
// within this array is saved in the indexEntry
//
// We assume on average a minimum of 8 blobs per pack; BP=8.
// (Note that for large files there should be 3 blobs per pack as the average chunk
// size is 1.5 MB and the minimum pack size is 4 MB)
//
// We have the following sizes:
// indexEntry:  56 bytes  (on amd64)
// each packID: 32 bytes
//
// To save N index entries, we therefore need:
// N * (56 + 2) bytes + N * 32 bytes / BP = N * 62 bytes,
// i.e., fewer than 64 bytes per blob in an index.
```

注释说明大型仓库中索引是内存占用的主要来源：`indexEntry` 在 amd64 上占 56 字节（ID 32、`next` 8、`packIndex` 4、`offset` 4、`length` 4、`uncompressedLength` 4），`next` 高 bits 还承载布隆过滤器；packID 单独存数组，每个 32 字节，按平均 8 个 blob 共享一个 pack 计算约 62 字节每 blob，少于 64 字节。注释还提到大文件平均块大小 1.5 MB 与最小 pack 4 MB 的关系（与文档 1 MiB 的差异只登记）。该段是估算索引内存与加载压力的文本依据。

### 12. Full 与 Oversized 的 5 万 blob 与 10 分钟阈值

原文件 `internal/repository/index/index.go` L103-144：
```go
const (
	indexMaxBlobs = 50000
	indexMaxAge   = 10 * time.Minute
)

// Full returns true iff the index is "full enough" to be saved as a preliminary index.
var Full = func(idx *Index) bool {
	idx.m.RLock()
	defer idx.m.RUnlock()

	debug.Log("checking whether index %p is full", idx)

	var blobs uint
	for typ := range idx.byType {
		blobs += idx.byType[typ].len()
	}
	age := time.Since(idx.created)

	switch {
	case age >= indexMaxAge:
		debug.Log("index %p is old enough", idx, age)
		return true
	case blobs >= indexMaxBlobs:
		debug.Log("index %p has %d blobs", idx, blobs)
		return true
	}

	debug.Log("index %p only has %d blobs and is too young (%v)", idx, blobs, age)
	return false
}

var Oversized = func(idx *Index) bool {
	idx.m.RLock()
	defer idx.m.RUnlock()

	var blobs uint
	for typ := range idx.byType {
		blobs += idx.byType[typ].len()
	}

	return blobs >= indexMaxBlobs+pack.MaxHeaderEntries
}
```

常量定义 `indexMaxBlobs = 50000` 与 `indexMaxAge = 10 * time.Minute`；`Full` 在索引存在时间达到 10 分钟或 blob 总数达到 5 万时返回 true，并输出调试日志；`Oversized` 在 blob 数达到 `indexMaxBlobs + pack.MaxHeaderEntries` 时返回 true。这两个判断决定索引何时应作为预备索引落盘，在写入压力与索引文件数量之间取舍；`indexMaxBlobs` 与 `MaxHeaderEntries` 的组合也构成索引大小上限。

### 13. 索引 JSON 结构与已移除的 supersedes 字段

原文件 `internal/repository/index/index.go` L313-364：
```go
type packJSON struct {
	ID    restic.ID  `json:"id"`
	Blobs []blobJSON `json:"blobs"`
}

type blobJSON struct {
	ID                 restic.ID       `json:"id"`
	Type               restic.BlobType `json:"type"`
	Offset             uint            `json:"offset"`
	Length             uint            `json:"length"`
	UncompressedLength uint            `json:"uncompressed_length,omitempty"`
}

// generatePackList returns a list of packs.
func (idx *Index) generatePackList() ([]packJSON, error) {
	list := make([]packJSON, 0, len(idx.packs))
	packs := make(map[restic.ID]int, len(list)) // Maps to index in list.

	for typ := range idx.byType {
		m := &idx.byType[typ]
		for e := range m.values() {
			packID := idx.packs[e.packIndex]
			if packID.IsNull() {
				panic("null pack id")
			}

			i, ok := packs[packID]
			if !ok {
				i = len(list)
				list = append(list, packJSON{ID: packID})
				packs[packID] = i
			}
			p := &list[i]

			// add blob
			p.Blobs = append(p.Blobs, blobJSON{
				ID:                 e.id,
				Type:               restic.BlobType(typ),
				Offset:             uint(e.offset),
				Length:             uint(e.length),
				UncompressedLength: uint(e.uncompressedLength),
			})
		}
	}

	return list, nil
}

type jsonIndex struct {
	// removed: Supersedes restic.IDs `json:"supersedes,omitempty"`
	Packs []packJSON `json:"packs"`
}
```

`packJSON` 只有 `id` 与 `blobs`，`blobJSON` 含 `id`、`type`、`offset`、`length` 与可选的 `uncompressed_length`；`generatePackList` 按条目内 `packIndex` 把 blob 分组到 pack，空 pack ID 直接 panic `null pack id`。`jsonIndex` 只剩 `Packs` 字段，原 `Supersedes` 字段被注释掉并标注 `removed`。这确认文档中描述索引含 `supersedes` 与源码不符，归档中索引序列化不写出该字段；该差异只登记，不裁定兼容含义。

### 14. Finalize、IDs 与 SetID 的状态约束

原文件 `internal/repository/index/index.go` L403-442：
```go
func (idx *Index) Finalize() {
	debug.Log("finalizing index")
	idx.m.Lock()
	defer idx.m.Unlock()

	idx.final = true
}

// IDs returns the IDs of the index, if available. If the index is not yet
// finalized, an error is returned.
func (idx *Index) IDs() (restic.IDs, error) {
	idx.m.RLock()
	defer idx.m.RUnlock()

	if !idx.final {
		return nil, errors.New("index not finalized")
	}

	return idx.ids, nil
}

// SetID sets the ID the index has been written to. This requires that
// Finalize() has been called before, otherwise an error is returned.
func (idx *Index) SetID(id restic.ID) error {
	idx.m.Lock()
	defer idx.m.Unlock()

	if !idx.final {
		return errors.New("index is not final")
	}

	if len(idx.ids) > 0 {
		return errors.New("ID already set")
	}

	debug.Log("ID set to %v", id)
	idx.ids = append(idx.ids, id)

	return nil
}
```

`Finalize` 在锁内把 `final` 置真；`IDs` 在未 final 时返回 `index not finalized`，否则返回已记录的 ID 列表；`SetID` 要求索引已 final，否则返回 `index is not final`，若已有 ID 则返回 `ID already set`，否则追加 ID。该状态机把“内存中可变索引”和“已写入并带 ID 的索引”分开，未 final 的索引不能作为已有索引参与加载或合并。

### 15. merge 的 final 检查、pack 数量上限与重复条目剔除

原文件 `internal/repository/index/index.go` L474-524：
```go
// merge() merges indexes, i.e. idx.merge(idx2) merges the contents of idx2 into idx.
// During merging exact duplicates are removed;  idx2 is not changed by this method.
func (idx *Index) merge(idx2 *Index) error {
	idx.m.Lock()
	defer idx.m.Unlock()
	idx2.m.Lock()
	defer idx2.m.Unlock()

	if !idx2.final {
		return errors.New("index to merge is not final")
	}

	packlen := len(idx.packs)
	// first append packs as they might be accessed when looking for duplicates below
	idx.packs = append(idx.packs, idx2.packs...)
	// packIndex is stored as a uint32 in each indexEntry; make sure the
	// merged packs list stays within that limit.
	if uint64(len(idx.packs)) > math.MaxUint32 {
		return errors.New("index merge: too many packs")
	}

	// copy all index entries of idx2 to idx
	for typ := range idx2.byType {
		m2 := &idx2.byType[typ]
		m := &idx.byType[typ]

		// helper func to test if identical entry is contained in idx
		hasIdenticalEntry := func(e2 *indexEntry) (found bool) {
			for e := range m.valuesWithID(e2.id) {
				b := idx.toPackedBlob(e, restic.BlobType(typ))
				b2 := idx2.toPackedBlob(e2, restic.BlobType(typ))
				if *b == *b2 {
					found = true
					break
				}
			}
			return found
		}

		for e2 := range m2.values() {
			if !hasIdenticalEntry(e2) {
				// packIndex needs to be changed as idx2.pack was appended to idx.pack, see above
				m.add(e2.id, e2.packIndex+uint32(packlen), e2.offset, e2.length, e2.uncompressedLength)
			}
		}
	}

	idx.ids = append(idx.ids, idx2.ids...)

	return nil
}
```

`merge` 先同时锁住两个索引，要求被合并的 `idx2` 已 final，否则返回 `index to merge is not final`；随后把 `idx2.packs` 追加到当前 pack 列表，并检查总 pack 数不超过 `math.MaxUint32`，超出返回 `index merge: too many packs`；接着对每类 blob 遍历 `idx2` 条目，若当前索引没有完全相同的条目则按偏移后的 `packIndex` 加入，最后合并 ID 列表。该逻辑保证合并后的 pack 引用偏移正确并剔除完全重复项。
