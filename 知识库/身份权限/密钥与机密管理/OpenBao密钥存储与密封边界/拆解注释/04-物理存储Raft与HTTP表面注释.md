# 拆解注释 04：物理存储、Raft、HTTP 表面、认证与令牌

本篇围绕 OpenBao 标签 `v2.7.4`（lightweight commit tag，解引用提交 `d4c90227aed1b223f313500d5aaccef7c39fdc3f`，提交日期 2026-12-17）的 `sdk/physical` 物理后端接口与缓存、`sdk/physical/inmem` 内存后端、`internal/physical/raft` 的 Raft 后端与 FSM、`internal/http` 的处理器路由与四个系统端点、`internal/vault/token_store.go` 令牌存储、`internal/vault/auth.go` 凭据挂载、approle 与 userpass 两个认证方法的登录路径、`internal/vault/logical_cubbyhole.go` 以及令牌、存储、集成存储与两个系统 API 文档，节选 26 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/openbao-v2.7.4/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 OpenBao、Go 工具链、任何依赖或测试，未运行任何存储读写、Raft 集群、HTTP 请求或登录操作，结论未执行、未实测。

## 一、物理后端接口、扩展与前缀视图

### 1. physical.go：并发常量、操作类型、错误文本与 Backend 接口的“完全不可信”声明

原文件 `sdk/physical/physical.go` L13-62：
```go
const (
	DefaultParallelOperations   = 128
	DefaultParallelTransactions = 64
)

// The operation type
type Operation string

const (
	DeleteOperation Operation = "delete"
	GetOperation    Operation = "get"
	ListOperation   Operation = "list"
	PutOperation    Operation = "put"
)

const (
	ErrValueTooLarge     = "put failed due to value being too large"
	ErrKeyTooLarge       = "put failed due to key being too large"
	ErrFencedWriteFailed = "lock has changed ownership before attempting write"
)

// Backend is the interface required for a physical
// backend. A physical backend is used to durably store
// data outside of Vault. As such, it is completely untrusted,
// and is only accessed via a security barrier. The backends
// must represent keys in a hierarchical manner. All methods
// are expected to be thread safe.
type Backend interface {
	// Put is used to insert or update an entry
	Put(ctx context.Context, entry *Entry) error

	// Get is used to fetch an entry
	Get(ctx context.Context, key string) (*Entry, error)

	// Delete is used to permanently delete an entry
	Delete(ctx context.Context, key string) error

	// List is used to list all the keys under a given
	// prefix, up to the next prefix.
	List(ctx context.Context, prefix string) ([]string, error)

	// ListPage is used to list all the keys under a given prefix,
	// in sorted order. When after is present, the next result
	// after the key prefix + after is the first entry in the
	// list, with at most limit entries (negative for unlimited).
	// Note that this is not necessarily a consistent view: entries
	// may be created or deleted between calls to ListPage(...) and
	// thus may be omitted.
	ListPage(ctx context.Context, prefix string, after string, limit int) ([]string, error)
}
```

两个并发常量 `DefaultParallelOperations = 128` 与 `DefaultParallelTransactions = 64` 是后端默认并行度；操作类型只有 delete/get/list/put 四种字符串；三条错误文本 `put failed due to value being too large`、`put failed due to key being too large`、`lock has changed ownership before attempting write` 是后端层可被上层识别的失败原因。`Backend` 接口注释是本专题信任模型的基础陈述：物理后端用于在 Vault 之外持久化数据，**因此完全不可信，只能通过安全 barrier 访问**；后端必须以层次化方式表示键，且所有方法必须线程安全。`ListPage` 的注释还指出它不保证一致性视图——两次调用之间条目可能被创建或删除而遗漏。

### 2. physical.go：缓存失效、复制索引、HA 与 Fencing 四个扩展接口

原文件 `sdk/physical/physical.go` L64-163：
```go
// CacheInvalidationBackend is an extension to the standard physical
// backend to support cache invalidation. OpenBao can serve read requests
// from standby nodes, but only if the storage backend can inform standby
// nodes when writes happen on the leader (to ensure caches are flushed)
type CacheInvalidationBackend interface {
	HookInvalidate(hook InvalidateFunc)
}

type InvalidateFunc func(index string, key ...string)

// ReplicationIndexBackend is an extension to the standard physical backend
// to support checking the current applied replication index. In the case of
// a backend utilizing a WAL, such as Raft or PostgreSQL, this would be the
// last applied WAL index. Note that references are opaque strings and may not
// make any sense to the end-consumer.
type ReplicationIndexBackend interface {
	// AppliedReplicationIndex returns the last applied replication index as
	// an opaque identifier.
	AppliedReplicationIndex(ctx context.Context) (string, error)

	// GreaterEqualReplicationIndex returns whether the left index is greater
	// than or equal to the right index. Context is passed so that online
	// comparisons which require a round-trip to the remote can be performed.
	GreaterEqualReplicationIndex(ctx context.Context, left string, right string) (bool, error)
}

// HABackend is an extensions to the standard physical
// backend to support high-availability. Vault only expects to
// use mutual exclusion to allow multiple instances to act as a
// hot standby for a leader that services all requests.
type HABackend interface {
	// LockWith is used for mutual exclusion based on the given key.
	LockWith(key, value string) (Lock, error)

	// Whether or not HA functionality is enabled
	HAEnabled() bool
}

// FencingHABackend is an HABackend which provides the additional guarantee that
// each Lock it returns from LockWith is also a FencingLock. A FencingLock
// provides a mechanism to retrieve a fencing token that can be included by
// future writes by the backend to ensure that it is still the current lock
// holder at the time the write commits. Without this timing might allow a lock
// holder not to notice it's no longer the active node for long enough for it to
// write data to storage even while a new active node is writing causing
// corruption. For Consul backend the fencing token is the session id which is
// submitted with `check-session` operation on each write to ensure the write
// only completes if the session is still holding the lock. For raft backend
// this isn't needed because our in-process raft library is unable to write if
// it's not the leader anyway.
//
// If you implement this, Vault will call RegisterActiveNodeLock with the Lock
// instance returned by LockWith after it successfully locks it. This keeps the
// backend oblivious to the specific key we use for active node locks and allows
// potential future usage of locks for other purposes in the future.
//
// Note that all implementations must support writing to storage before
// RegisterActiveNodeLock is called to support initialization of a new cluster.
// They must also skip fencing writes if the write's Context contains a special
// value. This is necessary to allow Vault to clear and re-initialise secondary
// clusters even though there is already an active node with a specific lock
// session since we clear the cluster while Vault is sealed and clearing the
// data might remove the lock in some storages (e.g. Consul). As noted above
// it's not generally safe to allow unfenced writes after a lock so instead we
// special case just a few types of writes that only happen rarely while the
// cluster is sealed. See the IsUnfencedWrite helper function.
type FencingHABackend interface {
	HABackend

	RegisterActiveNodeLock(l Lock) error
}

// unfencedWriteContextKeyType is a special type to identify context values to
// disable fencing. It's a separate type per the best-practice in Context.Value
// docs to avoid collisions even if the key might match.
type unfencedWriteContextKeyType string

const (
	// unfencedWriteContextKey is the context key we pass the option to bypass
	// fencing through to a FencingHABackend. Note that this is not an ideal use
	// of context values and violates the "do not use it for optional arguments"
	// guidance but has been agreed as a pragmatic option for this case rather
	// than needing to specialize every physical.Backend to understand this
	// option.
	unfencedWriteContextKey unfencedWriteContextKeyType = "vault-disable-fencing"
)

// UnfencedWriteCtx adds metadata to a ctx such that any writes performed
// directly on a FencingHABackend using that context will _not_ add a fencing
// token.
func UnfencedWriteCtx(ctx context.Context) context.Context {
	return context.WithValue(ctx, unfencedWriteContextKey, true)
}

// IsUnfencedWrite returns whether or not the context passed has the unfenced
// flag value set.
func IsUnfencedWrite(ctx context.Context) bool {
	isUnfenced, ok := ctx.Value(unfencedWriteContextKey).(bool)
	return ok && isUnfenced
}
```

`CacheInvalidationBackend` 让 standby 能服务读请求，前提是后端能通知 leader 的写入以便刷新缓存。`ReplicationIndexBackend` 把“已应用的复制索引”定义为不透明字符串（WAL 后端即最后应用的索引），并提供 `GreaterEqualReplicationIndex` 供需要远程往返的比较。`HABackend` 只要求基于键的互斥锁与 `HAEnabled()`。`FencingHABackend` 的长注释解释了引入 fencing token 的原因：避免旧锁持有者在不知自己已失去 active 身份的情况下继续写入；注释举例 Consul 用 session id 配合 `check-session`，而 raft 后端不需要，因为它不是 leader 就无法写入。注释同时要求实现必须支持在 `RegisterActiveNodeLock` 之前写存储（用于新集群初始化），并必须跳过“上下文带特殊值”的写入——这就是 `UnfencedWriteCtx`/`IsUnfencedWrite` 的用途，其上下文键是 `vault-disable-fencing`，注释坦承这不是 context 的理想用法。

### 3. physical_view.go：前缀视图的相对路径拒绝与键展开/截断

原文件 `sdk/physical/physical_view.go` L80-105：
```go

// Delete the entry from the prefix view
func (v *View) Delete(ctx context.Context, key string) error {
	if err := v.sanityCheck(key); err != nil {
		return err
	}
	return v.backend.Delete(ctx, v.expandKey(key))
}

// sanityCheck is used to perform a sanity check on a key
func (v *View) sanityCheck(key string) error {
	if strings.Contains(key, "..") {
		return ErrRelativePath
	}
	return nil
}

// expandKey is used to expand to the full key path with the prefix
func (v *View) expandKey(suffix string) string {
	return v.prefix + suffix
}

// truncateKey is used to remove the prefix of the key
func (v *View) truncateKey(full string) string {
	return strings.TrimPrefix(full, v.prefix)
}
```

前缀视图在 `Delete` 中先调用 `sanityCheck`：只要键里包含 `..` 子串就返回 `ErrRelativePath`，否则用 `expandKey` 把前缀拼上再交给后端。`expandKey` 是简单的 `v.prefix + suffix`，`truncateKey` 是 `strings.TrimPrefix(full, v.prefix)`。这个检查是字符串包含判断而非路径规范化，因此它拒绝的是任何含 `..` 的键（无论是否真的越界），属于偏保守的实现；它的价值在于把“视图逃逸”这类问题拦在物理后端之前。结合 barrier 的 `View`（同样做前缀隔离）可以看到两层前缀机制：barrier 视图面向逻辑存储，物理视图面向后端键。

## 二、缓存层与内存后端

### 4. cache.go：缓存容量、例外路径与刷新上下文

原文件 `sdk/physical/cache.go` L18-90：
```go
const (
	// DefaultCacheSize is used if no cache size is specified for NewCache
	DefaultCacheSize = 128 * 1024

	// TransactionCacheFactor is a multiple of cache size to reduce
	// transactions by, to avoid high memory usage.
	TransactionCacheFactor = DefaultParallelTransactions
)

type (
	contextKeyRefreshCache struct{}
)

// contextRefreshCache is a ctx value that denotes the cache should be
// refreshed during a Get call.
var contextRefreshCache contextKeyRefreshCache = struct{}{}

// These paths don't need to be cached by the LRU cache. This should
// particularly help memory pressure when unsealing.
var cacheExceptionsPaths = []string{
	"sys/expire/",
	"core/raft/tls",
	"core/seal-config",
	"core/recovery-config",
}

// CacheRefreshContext returns a context with an added value denoting if the
// cache should attempt a refresh.
func CacheRefreshContext(ctx context.Context, r bool) context.Context {
	return context.WithValue(ctx, contextRefreshCache, r)
}

// cacheRefreshFromContext is a helper to look up if the provided context is
// requesting a cache refresh.
func cacheRefreshFromContext(ctx context.Context) bool {
	r, ok := ctx.Value(contextRefreshCache).(bool)
	if !ok {
		return false
	}
	return r
}

// Cache is used to wrap an underlying physical backend
// and provide an LRU cache layer on top. Most of the reads done by
// Vault are for policy objects so there is a large read reduction
// by using a simple write-through cache.
type Cache interface {
	ToggleablePurgemonster
	Backend
}

type TransactionalCache interface {
	ToggleablePurgemonster
	TransactionalBackend
}

type cache struct {
	backend         Backend
	size            int
	lru             *lru.TwoQueueCache[string, *Entry]
	locks           []*locksutil.LockEntry
	logger          log.Logger
	enabled         atomic.Bool
	cacheExceptions *pathmanager.PathManager
	metricSink      metrics.MetricSink
}

type transactionalCache struct {
	cache
}

type cacheTransaction struct {
	cache
```

`DefaultCacheSize = 128 * 1024` 是条目数而非字节数；`TransactionCacheFactor` 取 `DefaultParallelTransactions`，注释说明它用来按缓存大小的倍数缩减事务数以避免高内存占用。`cacheExceptionsPaths` 列出四条不进 LRU 的路径：`sys/expire/`、`core/raft/tls`、`core/seal-config`、`core/recovery-config`，注释说明这尤其有助于缓解解封期间的内存压力。`CacheRefreshContext`/`cacheRefreshFromContext` 允许调用方要求某次 Get 刷新缓存。`Cache` 接口把 `ToggleablePurgemonster` 与 `Backend` 组合，`TransactionalCache` 对应事务后端；`cache` 结构持有后端、容量、`lru.TwoQueueCache`、分段锁、日志器、`enabled atomic.Bool`、路径管理器形式的例外集合与指标 sink。注释指出大多数读是策略对象，写穿透缓存能显著减少读。

### 5. inmem.go：内存后端的故障注入开关、操作码与事务记录结构

原文件 `sdk/physical/inmem/inmem.go` L23-127：
```go
var (
	_ physical.Backend   = (*InmemBackend)(nil)
	_ physical.HABackend = (*InmemHABackend)(nil)
	_ physical.Lock      = (*InmemLock)(nil)
)

var (
	ErrPutDisabled    = errors.New("put operations disabled in inmem backend")
	ErrGetDisabled    = errors.New("get operations disabled in inmem backend")
	ErrDeleteDisabled = errors.New("delete operations disabled in inmem backend")
	ErrListDisabled   = errors.New("list operations disabled in inmem backend")
)

// InmemBackend is an in-memory only physical backend. It is useful
// for testing and development situations where the data is not
// expected to be durable.
type InmemBackend struct {
	sync.RWMutex
	root         *radix.Tree
	permitPool   *physical.PermitPool
	logger       log.Logger
	failGet      atomic.Bool
	failPut      atomic.Bool
	failDelete   atomic.Bool
	failList     atomic.Bool
	logOps       bool
	maxValueSize int
}

var _ physical.Backend = &InmemBackend{}

type TransactionalInmemBackend struct {
	InmemBackend

	txnPermitPool *physical.PermitPool
}

var _ physical.TransactionalBackend = &TransactionalInmemBackend{}

// listInMemOp isn't required as it is handled by listPageInMemOp
const (
	PutInMemOp int = 1 << iota
	DeleteInMemOp
	ListInMemOp
	ListPageInMemOp
	GetInMemOp
	BeginTxInMemOp
	BeginReadOnlyTxInMemOp
	CommitTxInMemOp
	RollbackTxInMemOp
)

func OpName(op int) string {
	switch op {
	case PutInMemOp:
		return "put"
	case DeleteInMemOp:
		return "delete"
	case ListInMemOp:
		return "list"
	case ListPageInMemOp:
		return "list-page"
	case GetInMemOp:
		return "get"
	case BeginTxInMemOp:
		return "begin-tx"
	case BeginReadOnlyTxInMemOp:
		return "begin-ro-tx"
	case CommitTxInMemOp:
		return "commit-tx"
	case RollbackTxInMemOp:
		return "rollback-tx"
	}

	return "unknown"
}

type InmemOp struct {
	OpType int
	OpTx   int

	ArgKey   string
	ArgEntry *physical.Entry
	ArgAfter string
	ArgLimit int

	CurrEntry *physical.Entry

	RetList  []string
	RetEntry *physical.Entry
}

type InmemBackendTransaction struct {
	InmemBackend

	txLock     sync.Mutex
	writable   bool
	written    bool
	finishedTx bool
	operations []*InmemOp
	parent     *TransactionalInmemBackend
}

var _ physical.Transaction = &InmemBackendTransaction{}

```

内存后端明确标注“仅用于测试与开发，数据不保证持久”，并提供四条可切换的禁用错误：`put/get/delete/list operations disabled in inmem backend`。结构里除了基数树与许可池之外，还有四个 `atomic.Bool`（`failGet`/`failPut`/`failDelete`/`failList`）、`logOps` 与 `maxValueSize`——这些是测试用的故障注入点，也说明该后端不参与生产部署路径。操作码用 `1 << iota` 定义了 put、delete、list、list-page、get、begin-tx、begin-ro-tx、commit-tx、rollback-tx 九种，`OpName` 把它们映射为可读名称（未匹配时返回 `unknown`）。`InmemOp` 记录一次操作的类型、事务号、参数与返回值，`InmemBackendTransaction` 持有 `txLock`、`writable`、`written`、`finishedTx` 与操作列表——即事务在提交前只累积操作，不直接改基数树。

## 三、Raft 后端与 FSM

### 6. raft.go：环境变量覆盖、非投票节点类型与接口断言

原文件 `internal/physical/raft/raft.go` L50-80：
```go
const (
	// EnvVaultRaftNodeID is used to fetch the Raft node ID from the environment.
	EnvVaultRaftNodeID = "BAO_RAFT_NODE_ID"

	// EnvVaultRaftPath is used to fetch the path where Raft data is stored from the environment.
	EnvVaultRaftPath = "BAO_RAFT_PATH"

	// EnvVaultRaftNonVoter is used to override the non_voter config option, telling Vault to join as a non-voter (i.e. read replica).
	EnvVaultRaftNonVoter  = "BAO_RAFT_RETRY_JOIN_AS_NON_VOTER"
	raftNonVoterConfigKey = "retry_join_as_non_voter"

	// NodeNonVoter is a custom node type for non-voters
	NodeNonVoter = autopilot.NodeType("non-voter")
)

var getMmapFlags = func(string) int { return 0 }

// Verify RaftBackend satisfies the correct interfaces
var (
	_ physical.Backend                  = (*RaftBackend)(nil)
	_ physical.Transactional            = (*RaftBackend)(nil)
	_ physical.HABackend                = (*RaftBackend)(nil)
	_ physical.CacheInvalidationBackend = (*RaftBackend)(nil)
	_ physical.ReplicationIndexBackend  = (*RaftBackend)(nil)
	_ physical.Lock                     = (*RaftLock)(nil)
)

var (
	// raftLogCacheSize is the maximum number of logs to cache in-memory.
	// This is used to reduce disk I/O for the recently committed entries.
	raftLogCacheSize = 512
```

三个环境变量可以在配置之外覆盖 Raft 行为：`BAO_RAFT_NODE_ID`（节点 ID）、`BAO_RAFT_PATH`（数据目录）、`BAO_RAFT_RETRY_JOIN_AS_NON_VOTER`（覆盖 `retry_join_as_non_voter` 配置项，强制以非投票者即只读副本身份加入）。`NodeNonVoter` 是自定义的 `autopilot.NodeType("non-voter")`。`getMmapFlags` 被定义为返回 0 的函数变量，说明内存映射标志在此处不生效（可被构建标签替换）。接口断言显示 `RaftBackend` 同时实现 `physical.Backend`、`physical.Transactional`、`physical.HABackend`、`physical.CacheInvalidationBackend` 与 `physical.ReplicationIndexBackend`，`RaftLock` 实现 `physical.Lock`；日志缓存 `raftLogCacheSize = 512` 用于减少最近已提交条目的磁盘 I/O。

### 7. fsm.go：操作码、bolt 桶名、事务错误键与 FSM 结构注释

原文件 `internal/physical/raft/fsm.go` L34-141：
```go
const (
	deleteOp uint32 = 1 << iota
	putOp
	restoreCallbackOp
	getOp
	verifyReadOp
	verifyListOp
	beginTxOp
	commitTxOp

	chunkingPrefix   = "raftchunking/"
	databaseFilename = "vault.db"
)

var (
	// dataBucketName is the value we use for the bucket
	dataBucketName     = []byte("data")
	configBucketName   = []byte("config")
	latestIndexKey     = []byte("latest_indexes")
	latestConfigKey    = []byte("latest_config")
	localNodeConfigKey = []byte("local_node_config")
)

// Verify FSM satisfies the correct interfaces
var (
	_ physical.Backend = (*FSM)(nil)
	_ raft.FSM         = (*FSM)(nil)
	_ raft.BatchingFSM = (*FSM)(nil)
)

type restoreCallback func(context.Context) error

// fsmEntryTxErrorKey is the value for a FSMEntry to signal that it is
// not the result of a regular Get operation (which cannot occur in a
// transaction) but is instead contains the response value from failing to
// apply this transaction.
const fsmEntryTxErrorKey = "[\ttransaction-commit-failure\t]"

type FSMEntry struct {
	Key   string
	Value []byte
}

func (f *FSMEntry) String() string {
	return fmt.Sprintf("Key: %s. Value: %s", f.Key, hex.EncodeToString(f.Value))
}

func (f *FSMEntry) IsTxError() bool {
	return f.Key == fsmEntryTxErrorKey
}

func (f *FSMEntry) AsTxError() error {
	str := string(f.Value)
	commitErr := physical.ErrTransactionCommitFailure.Error()

	split := strings.SplitN(str, commitErr, 2)
	if len(split) != 2 {
		return errors.New(str)
	}

	return fmt.Errorf("%v%w%v", split[0], physical.ErrTransactionCommitFailure, split[1])
}

// FSMApplyResponse is returned from an FSM apply. It indicates if the apply was
// successful or not. EntryMap contains the keys/values from the Get operations.
type FSMApplyResponse struct {
	Success    bool
	EntrySlice []*FSMEntry
}

// FSM is Vault's primary state storage. It writes updates to a bolt db file
// that lives on local disk. FSM implements raft.FSM and physical.Backend
// interfaces.
type FSM struct {
	// latestIndex and latestTerm must stay at the top of this struct to be
	// properly 64-bit aligned.

	// latestIndex and latestTerm are the term and index of the last log we
	// received
	latestIndex atomic.Uint64
	latestTerm  atomic.Uint64
	// latestConfig is the latest server configuration we've seen
	latestConfig atomic.Pointer[ConfigurationValue]

	l           sync.RWMutex
	path        string
	logger      log.Logger
	noopRestore bool

	// applyCallback is used to control the pace of applies in tests
	applyCallback func()

	db *bolt.DB

	// retoreCb is called after we've restored a snapshot
	restoreCb restoreCallback

	chunker *raftchunking.ChunkingBatchingFSM

	localID         string
	desiredSuffrage string
	unknownOpTypes  sync.Map

	// tracker for fast application of transactions
	fastTxnTracker *fsmTxnCommitIndexTracker

	invalidateHook physical.InvalidateFunc
}
```

FSM 的日志操作码用 `1 << iota` 定义：delete、put、restoreCallback、get、verifyRead、verifyList、beginTx、commitTx；另有 `chunkingPrefix = "raftchunking/"` 与数据库文件名 `databaseFilename = "vault.db"`。bolt 中的桶与键包括 `data`、`config` 两个桶，以及 `latest_indexes`、`latest_config`、`local_node_config` 三个键。接口断言确认 `FSM` 同时实现 `physical.Backend`、`raft.FSM` 与 `raft.BatchingFSM`。`fsmEntryTxErrorKey = "[\ttransaction-commit-failure\t]"` 是一个哨兵键：它表示该条目不是普通 Get 的结果，而是事务应用失败的响应；`AsTxError` 会把值按 `physical.ErrTransactionCommitFailure` 的文本切开并重新包装，使上层能用 `errors.Is` 识别事务提交失败。`FSM` 的注释说明它是主要状态存储，把更新写进本地磁盘上的 bolt 文件，并且 `latestIndex`/`latestTerm` 必须放在结构体最前面以保证 64 位对齐。

### 8. fsm.go：LatestState、Delete/DeletePrefix 与 Get 的读写路径

原文件 `internal/physical/raft/fsm.go` L460-506：
```go
// LatestState returns the latest index and configuration values
// we have seen on this FSM.
func (f *FSM) LatestState() (*IndexValue, *ConfigurationValue) {
	return &IndexValue{
		Term:  f.latestTerm.Load(),
		Index: f.latestIndex.Load(),
	}, f.latestConfig.Load()
}

// Delete deletes the given key from the bolt file.
func (f *FSM) Delete(ctx context.Context, path string) error {
	defer metrics.MeasureSince([]string{"raft_storage", "fsm", "delete"}, time.Now())

	f.l.RLock()
	defer f.l.RUnlock()

	return f.db.Update(func(tx *bolt.Tx) error {
		return tx.Bucket(dataBucketName).Delete([]byte(path))
	})
}

// Delete deletes the given key from the bolt file.
func (f *FSM) DeletePrefix(ctx context.Context, prefix string) error {
	defer metrics.MeasureSince([]string{"raft_storage", "fsm", "delete_prefix"}, time.Now())

	f.l.RLock()
	defer f.l.RUnlock()

	err := f.db.Update(func(tx *bolt.Tx) error {
		// Assume bucket exists and has keys
		c := tx.Bucket(dataBucketName).Cursor()

		prefixBytes := []byte(prefix)
		for k, _ := c.Seek(prefixBytes); k != nil && bytes.HasPrefix(k, prefixBytes); k, _ = c.Next() {
			if err := c.Delete(); err != nil {
				return err
			}
		}

		return nil
	})

	return err
}

// Get retrieves the value at the given path from the bolt file.
func (f *FSM) Get(ctx context.Context, path string) (*physical.Entry, error) {
```

`LatestState` 直接返回原子加载的 `latestTerm`、`latestIndex` 与 `latestConfig`，供复制索引与配置比较使用。`Delete` 在读锁下用 `f.db.Update` 打开写事务并从 `data` 桶删除指定键，同时用 `raft_storage/fsm/delete` 指标测量耗时；`DeletePrefix` 用游标 `Seek` 到前缀后循环 `Delete` 直到前缀不再匹配，指标名为 `raft_storage/fsm/delete_prefix`。两条路径都只持读锁（`f.l.RLock()`）却执行写事务，说明 FSM 的并发控制依赖 bolt 自身的事务隔离与上层 Raft 的串行应用，而不是这把读锁。函数注释里 `Delete` 与 `DeletePrefix` 重复写了同一句“deletes the given key from the bolt file”，属于注释未同步的痕迹。

### 9. fsm.go：快照、noop 恢复与 Restore 的原子替换流程

原文件 `internal/physical/raft/fsm.go` L989-1099：
```go
// Snapshot implements the FSM interface. It returns a noop snapshot object.
func (f *FSM) Snapshot() (raft.FSMSnapshot, error) {
	return &noopSnapshotter{
		fsm: f,
	}, nil
}

// SetNoopRestore is used to disable restore operations on raft startup. Because
// we are using persistent storage in our FSM we do not need to issue a restore
// on startup.
func (f *FSM) SetNoopRestore(enabled bool) {
	f.l.Lock()
	f.noopRestore = enabled
	f.l.Unlock()
}

// Restore installs a new snapshot from the provided reader. It does an atomic
// rename of the snapshot file into the database filepath. While a restore is
// happening the FSM is locked and no writes or reads can be performed.
func (f *FSM) Restore(r io.ReadCloser) error {
	defer metrics.MeasureSince([]string{"raft_storage", "fsm", "restore_snapshot"}, time.Now())

	if f.noopRestore {
		return nil
	}

	snapshotInstaller, ok := r.(*boltSnapshotInstaller)
	if !ok {
		wrapper, ok := r.(raft.ReadCloserWrapper)
		if !ok {
			return fmt.Errorf("expected ReadCloserWrapper object, got: %T", r)
		}
		snapshotInstallerRaw := wrapper.WrappedReadCloser()
		snapshotInstaller, ok = snapshotInstallerRaw.(*boltSnapshotInstaller)
		if !ok {
			return fmt.Errorf("expected snapshot installer object, got: %T", snapshotInstallerRaw)
		}
	}

	f.l.Lock()
	defer f.l.Unlock()

	// Cache the local node config before closing the db file
	lnConfig, err := f.localNodeConfig()
	if err != nil {
		return err
	}

	// Close the db file
	if err := f.db.Close(); err != nil {
		f.logger.Error("failed to close database file", "error", err)
		return err
	}

	dbPath := filepath.Join(f.path, databaseFilename)

	f.logger.Info("installing snapshot to FSM")

	// Install the new boltdb file
	var retErr *multierror.Error
	if err := snapshotInstaller.Install(dbPath); err != nil {
		f.logger.Error("failed to install snapshot", "error", err)
		retErr = multierror.Append(retErr, fmt.Errorf("failed to install snapshot database: %w", err))
	} else {
		f.logger.Info("snapshot installed")
	}

	// Open the db file. We want to do this regardless of if the above install
	// worked. If the install failed we should try to open the old DB file.
	if err := f.openDBFile(dbPath); err != nil {
		f.logger.Error("failed to open new database file", "error", err)
		retErr = multierror.Append(retErr, fmt.Errorf("failed to open new bolt file: %w", err))
	}

	// Handle local node config restore. lnConfig should not be nil here, but
	// adding the nil check anyways for safety.
	if lnConfig != nil {
		// Persist the local node config on the restored fsm.
		if err := f.persistDesiredSuffrage(lnConfig); err != nil {
			f.logger.Error("failed to persist local node config from before the restore", "error", err)
			retErr = multierror.Append(retErr, fmt.Errorf("failed to persist local node config from before the restore: %w", err))
		}
	}

	return retErr.ErrorOrNil()
}

// noopSnapshotter implements the fsm.Snapshot interface. It doesn't do anything
// since our SnapshotStore reads data out of the FSM on Open().
type noopSnapshotter struct {
	fsm *FSM
}

// Persist implements the fsm.Snapshot interface. It doesn't need to persist any
// state data, but it does persist the raft metadata. This is necessary so we
// can be sure to capture indexes for operation types that are not sent to the
// FSM.
func (s *noopSnapshotter) Persist(sink raft.SnapshotSink) error {
	boltSnapshotSink := sink.(*BoltSnapshotSink)

	// We are processing a snapshot, fastforward the index, term, and
	// configuration to the latest seen by the raft system.
	if err := s.fsm.witnessSnapshot(&boltSnapshotSink.meta); err != nil {
		return err
	}

	return nil
}

// Release doesn't do anything.
func (s *noopSnapshotter) Release() {}
```

`Snapshot` 返回 `noopSnapshotter`，注释说明由于 FSM 使用持久化存储，`Persist` 只需记录 raft 元数据（索引、term、配置）而不必写出数据，这样才能捕获那些不经过 FSM 的操作类型的索引。`SetNoopRestore` 用于在 raft 启动时禁用恢复（因为持久化存储不需要 restore）。`Restore` 先要求传入的 reader 是 `boltSnapshotInstaller`（或可解包出它），否则返回类型错误；然后在写锁下先缓存本地节点配置、关闭数据库文件、把新 bolt 文件安装到 `filepath.Join(f.path, databaseFilename)`，**无论安装是否成功都会重新打开数据库文件**（注释说明安装失败时应尝试打开旧文件），最后把恢复前的本地节点配置重新持久化。错误用 `multierror` 汇总后返回。这意味着恢复过程中存在一个“数据库文件已关闭”的窗口，此时读写都会失败。

## 四、HTTP 表面：受限端点、路由与状态码

### 10. handler.go：受限系统 API 列表、路由注册与未认证端点开关

原文件 `internal/http/handler.go` L100-213：
```go
func init() {
	alwaysRedirectPaths.AddPaths([]string{
		"sys/storage/raft/snapshot",
		"sys/storage/raft/snapshot-force",
	})

	restrictedSysAPIsNonLogical.AddPaths([]string{
		"raw",
		"generate-recovery-token",
		"init",
		"seal",
		"step-down",
		"unseal",
		"health",
		"rekey-recovery-key",
		"rekey",
		"storage",
		"generate-root",
		"metrics",
		"pprof",
		"in-flight-req",
	})
}

type HandlerAnchor struct{}

func (h HandlerAnchor) Handler(props *vault.HandlerProperties) http.Handler {
	return handler(props)
}

var Handler vault.HandlerHandler = HandlerAnchor{}

type HandlerFunc func(props *vault.HandlerProperties) http.Handler

func (h HandlerFunc) Handler(props *vault.HandlerProperties) http.Handler {
	return h(props)
}

var _ vault.HandlerHandler = HandlerFunc(func(props *vault.HandlerProperties) http.Handler { return nil })

// handler returns an http.Handler for the API. This can be used on
// its own to mount the Vault API within another web server.
func handler(props *vault.HandlerProperties) http.Handler {
	core := props.Core

	// This mux takes final endpoint registrations.
	mux := http.NewServeMux()

	// This mux will wrap the above mux, but only after applying several
	// middleware layers beneath it. This allows fixing up behavior for specific
	// paths in a way that avoids traversal of the middleware chain.
	overlay := http.NewServeMux()

	switch {
	case props.RecoveryMode:
		raw := vault.NewRawBackend(core)
		strategy := vault.GenerateRecoveryTokenStrategy(props.RecoveryToken)
		mux.Handle("/v1/sys/raw/", handleLogicalRecovery(raw, props.RecoveryToken))
		mux.Handle("/v1/sys/generate-recovery-token/attempt", handleSysGenerateRootAttempt(core, strategy))
		mux.Handle("/v1/sys/generate-recovery-token/update", handleSysGenerateRootUpdate(core, strategy))
	default:
		// Handle non-forwarded paths
		mux.Handle("/v1/sys/config/state/", handleLogicalNoForward(core))
		mux.Handle("/v1/sys/host-info", handleLogicalNoForward(core))

		mux.Handle("/v1/sys/init", handleSysInit(core))
		mux.Handle("/v1/sys/seal-status", handleSysSealStatus(core))
		mux.Handle("/v1/sys/seal", handleSysSeal(core))
		mux.Handle("/v1/sys/step-down", handleForwardIfStandby(core, handleSysStepDown(core)))
		mux.Handle("/v1/sys/unseal", handleSysUnseal(core))
		mux.Handle("/v1/sys/leader", handleSysLeader(core))
		mux.Handle("/v1/sys/health", handleSysHealth(core))
		mux.Handle("/v1/sys/monitor", handleLogicalNoForward(core))

		generateRootHandlers := map[string]http.Handler{
			"/v1/sys/generate-root/attempt": handleSysGenerateRootAttempt(core, vault.GenerateStandardRootTokenStrategy),
			"/v1/sys/generate-root/update":  handleSysGenerateRootUpdate(core, vault.GenerateStandardRootTokenStrategy),
		}
		rekeyHandlers := map[string]http.Handler{
			"/v1/sys/rekey/init":                handleSysRekeyInit(core, false),
			"/v1/sys/rekey/update":              handleSysRekeyUpdate(core, false),
			"/v1/sys/rekey/verify":              handleSysRekeyVerify(core, false),
			"/v1/sys/rekey-recovery-key/init":   handleSysRekeyInit(core, true),
			"/v1/sys/rekey-recovery-key/update": handleSysRekeyUpdate(core, true),
			"/v1/sys/rekey-recovery-key/verify": handleSysRekeyVerify(core, true),
		}

		// Register enabled endpoints on the main mux and disabled paths on
		// the overlay mux, which acts as a firewall in this case. The cluster
		// listener is not user-configurable and trusts the forwarding peer, so
		// it is statically configured to always register the below endpoints.
		// Instead, user-configured "ingressing" listeners must enforce disabled
		// paths when a request first enters the cluster. It is important to
		// register disabled paths to the overlay mux such that middleware
		// cannot make a forwarding decision without having evaluated disabled
		// paths.
		if props.ListenerConfig == nil || props.ListenerConfig.DisableUnauthedGenerateRootEndpoints == nil || *props.ListenerConfig.DisableUnauthedGenerateRootEndpoints {
			for path := range generateRootHandlers {
				overlay.Handle(path, http.HandlerFunc(handleDisabledPath))
			}
		} else {
			for path, handler := range generateRootHandlers {
				mux.Handle(path, handleForwardIfStandby(core, handleAuditNonLogical(core, handler)))
			}
		}
		if props.ListenerConfig == nil || props.ListenerConfig.DisableUnauthedRekeyEndpoints == nil || *props.ListenerConfig.DisableUnauthedRekeyEndpoints {
			for path := range rekeyHandlers {
				overlay.Handle(path, http.HandlerFunc(handleDisabledPath))
			}
		} else {
			for path, handler := range rekeyHandlers {
				mux.Handle(path, handleForwardIfStandby(core, handleAuditNonLogical(core, handler)))
			}
		}
```

`init()` 把 `sys/storage/raft/snapshot` 与 `snapshot-force` 加入总是重定向的路径，并把 `raw`、`generate-recovery-token`、`init`、`seal`、`step-down`、`unseal`、`health`、`rekey-recovery-key`、`rekey`、`storage`、`generate-root`、`metrics`、`pprof`、`in-flight-req` 加入受限非逻辑系统 API 列表。`handler` 在恢复模式下只注册 `sys/raw` 与两个 `generate-recovery-token` 端点；正常模式下注册 `sys/init`、`sys/seal-status`、`sys/seal`、`sys/step-down`、`sys/unseal`、`sys/leader`、`sys/health` 等。generate-root 与 rekey 两组端点是否可用由监听器配置决定：`DisableUnauthedGenerateRootEndpoints` 与 `DisableUnauthedRekeyEndpoints` 为 nil 或 true 时，这些路径被注册到 overlay mux 并由 `handleDisabledPath` 拦截；只有显式设为 false 才注册到主 mux。注释强调必须把禁用路径注册到 overlay，以免中间件在未评估禁用路径前就做出转发决定。

### 11. sys_health.go：健康检查的四种状态码与可覆盖参数

原文件 `internal/http/sys_health.go` L77-168：
```go
func getSysHealth(core *vault.Core, r *http.Request) (int, *HealthResponse, error) {
	var err error

	// Check if being a standby is allowed for the purpose of a 200 OK
	standbyOKStr, standbyOK := r.URL.Query()["standbyok"]
	if standbyOK {
		standbyOK, err = parseutil.ParseBool(standbyOKStr[0])
		if err != nil {
			return http.StatusBadRequest, nil, fmt.Errorf("bad value for standbyok parameter: %w", err)
		}
	}

	uninitCode := http.StatusNotImplemented
	if code, found, ok := fetchStatusCode(r, "uninitcode"); !ok {
		return http.StatusBadRequest, nil, nil
	} else if found {
		uninitCode = code
	}

	sealedCode := http.StatusServiceUnavailable
	if code, found, ok := fetchStatusCode(r, "sealedcode"); !ok {
		return http.StatusBadRequest, nil, nil
	} else if found {
		sealedCode = code
	}

	standbyCode := http.StatusTooManyRequests // Consul warning code
	if code, found, ok := fetchStatusCode(r, "standbycode"); !ok {
		return http.StatusBadRequest, nil, nil
	} else if found {
		standbyCode = code
	}

	activeCode := http.StatusOK
	if code, found, ok := fetchStatusCode(r, "activecode"); !ok {
		return http.StatusBadRequest, nil, nil
	} else if found {
		activeCode = code
	}

	// Check system status
	sealed := core.Sealed()
	standby := core.Standby()
	var replicationState consts.ReplicationState
	if standby {
		replicationState = core.ActiveNodeReplicationState()
	} else {
		replicationState = core.ReplicationState()
	}

	ctx := namespace.RootContext(context.Background())
	init, err := core.Initialized(ctx)
	if err != nil {
		return http.StatusInternalServerError, nil, err
	}

	// Determine the status code
	code := activeCode
	switch {
	case !init:
		code = uninitCode
	case sealed:
		code = sealedCode
	case standby:
		if !standbyOK {
			code = standbyCode
		}
	}

	hr := &HealthResponse{
		Initialized:                init,
		Sealed:                     sealed,
		Standby:                    standby,
		ReplicationPerformanceMode: replicationState.GetPerformanceString(),
		ReplicationDRMode:          replicationState.GetDRString(),
		ServerTimeUTC:              time.Now().UTC().Unix(),
		Version:                    version.GetVersion().VersionNumber(),
	}

	// Fetch the local cluster name and identifier
	if !sealed {
		cluster, err := core.Cluster(ctx)
		if err != nil {
			return http.StatusInternalServerError, nil, err
		}

		hr.ClusterName = cluster.Name
		hr.ClusterID = cluster.ID
	}

	return code, hr, nil
}
```

`getSysHealth` 按实例状态给出默认状态码：未初始化 501、已密封 503、standby 429、active 200，并允许用查询参数 `uninitcode`、`sealedcode`、`standbycode`、`activecode` 覆盖，这使健康检查可以被改造成“只要活着就返回 200”的探针。`HealthResponse` 的字段覆盖初始化、密封、standby、leader、集群信息、版本与复制状态等，其中版本字段会暴露构建版本号——`internals/security.mdx` 把“指纹识别”列为威胁模型之外，并明确提到服务端可能返回版本号等非敏感信息。由于该端点在 `restrictedSysAPIsNonLogical` 列表中但不需要令牌，它是未认证状态下可获得的最丰富状态来源，也是判断“密封/未初始化/standby”的首选证据。

### 12. sys_rekey.go：rekey 初始化的 PGP/备份一致性校验与取消

原文件 `internal/http/sys_rekey.go` L97-138：
```go
func handleSysRekeyInitPut(ctx context.Context, core *vault.Core, recovery bool, w http.ResponseWriter, r *http.Request) {
	// Parse the request
	var req RekeyRequest
	if err := parseJSONRequest(r, &req); err != nil && !errors.Is(err, io.EOF) {
		respondError(w, http.StatusBadRequest, err)
		return
	}

	if req.Backup && len(req.PGPKeys) == 0 {
		respondError(w, http.StatusBadRequest, errors.New("cannot request a backup of the new keys without providing PGP keys for encryption"))
		return
	}

	if len(req.PGPKeys) > 0 && len(req.PGPKeys) != req.SecretShares {
		respondError(w, http.StatusBadRequest, errors.New("incorrect number of PGP keys for rekey"))
		return
	}

	// Initialize the rekey
	err := core.RekeyInit(&vault.SealConfig{
		SecretShares:         req.SecretShares,
		SecretThreshold:      req.SecretThreshold,
		PGPKeys:              req.PGPKeys,
		Backup:               req.Backup,
		VerificationRequired: req.RequireVerification,
	}, recovery)
	if err != nil {
		respondError(w, err.Code(), err)
		return
	}

	handleSysRekeyInitGet(ctx, core, recovery, w, r)
}

func handleSysRekeyInitDelete(ctx context.Context, core *vault.Core, recovery bool, w http.ResponseWriter, r *http.Request) {
	if err := core.RekeyCancel(recovery); err != nil {
		respondError(w, err.Code(), err)
		return
	}
	respondOk(w, nil)
}

```

`handleSysRekeyInitPut` 解析 JSON（允许空体，`io.EOF` 不算错误），然后做两条参数一致性校验：`backup` 为真但没有 PGP 公钥时返回 400 与 `cannot request a backup of the new keys without providing PGP keys for encryption`；提供了 PGP 公钥但数量不等于 `secret_shares` 时返回 400 与 `incorrect number of PGP keys for rekey`。通过后把五个字段组装成 `vault.SealConfig` 交给 `core.RekeyInit`，错误按 `err.Code()` 原样返回（保留 400/500 区分），成功则回填进度响应。`handleSysRekeyInitDelete` 调用 `core.RekeyCancel(recovery)`，成功返回 `respondOk`。注意 `recovery` 参数决定这一组端点操作的是 barrier 密钥还是 recovery 密钥，两个路径共用同一份处理函数。

### 13. sys_generate_root.go：OTP 自动生成、初始化调用与取消

原文件 `internal/http/sys_generate_root.go` L97-150：
```go
func handleSysGenerateRootAttemptPut(core *vault.Core, w http.ResponseWriter, r *http.Request, generateStrategy vault.GenerateRootStrategy) {
	ctx, cancel := core.GetContext()
	defer cancel()

	var req GenerateRootInitRequest
	if err := parseJSONRequest(r, &req); err != nil && !errors.Is(err, io.EOF) {
		respondError(w, http.StatusBadRequest, err)
		return
	}

	var err error
	var genned bool

	switch {
	case len(req.PGPKey) > 0, len(req.OTP) > 0:
	default:
		genned = true
		if core.DisableSSCTokens() {
			req.OTP, err = base62.Random(vault.TokenLength + vault.OldTokenPrefixLength)
		} else {
			req.OTP, err = base62.Random(vault.TokenLength + vault.TokenPrefixLength)
		}
		if err != nil {
			respondError(w, http.StatusInternalServerError, err)
			return
		}
	}

	// Attemptialize the generation
	if err := core.GenerateRootInit(ctx, req.OTP, req.PGPKey, generateStrategy); err != nil {
		respondError(w, http.StatusBadRequest, err)
		return
	}

	if genned {
		handleSysGenerateRootAttemptGet(core, w, r, req.OTP)
		return
	}

	handleSysGenerateRootAttemptGet(core, w, r, "")
}

func handleSysGenerateRootAttemptDelete(core *vault.Core, w http.ResponseWriter, r *http.Request) {
	ctx, cancel := core.GetContext()
	defer cancel()

	err := core.GenerateRootCancel(ctx)
	if err != nil {
		respondError(w, http.StatusInternalServerError, err)
		return
	}
	respondOk(w, nil)
}

```

`handleSysGenerateRootAttemptPut` 在请求既没有 `pgp_key` 也没有 `otp` 时自动生成 OTP：禁用 SSC 令牌时长度为 `TokenLength + OldTokenPrefixLength`，否则为 `TokenLength + TokenPrefixLength`，生成失败返回 500。随后调用 `core.GenerateRootInit(ctx, req.OTP, req.PGPKey, generateStrategy)`，**任何错误都返回 400**（包括“已有进行中的生成”这类并发冲突）。若 OTP 是自动生成的，则把 OTP 回显在状态响应中（`handleSysGenerateRootAttemptGet(core, w, r, req.OTP)`），否则以空串调用——即“自动生成 OTP 时才把 OTP 返回给调用方”。`handleSysGenerateRootAttemptDelete` 调用 `core.GenerateRootCancel`，失败返回 500。该端点是否可用取决于监听器的 `DisableUnauthedGenerateRootEndpoints` 开关。

## 五、令牌存储的常量、sanitize 与根令牌

### 14. token_store.go：存储前缀、令牌长度与 SSC 计数器常量

原文件 `internal/vault/token_store.go` L48-120：
```go
const (
	// idPrefix is the prefix used to store tokens for their
	// primary ID based index
	idPrefix = "id/"

	// accessorPrefix is the prefix used to store the index from
	// Accessor to Token ID
	accessorPrefix = "accessor/"

	// parentPrefix is the prefix used to store tokens for their
	// secondary parent based index
	parentPrefix = "parent/"

	// tokenSubPath is the sub-path used for the token store
	// view. This is nested under the system view.
	tokenSubPath = "token/"

	// rolesPrefix is the prefix used to store role information
	rolesPrefix = "roles/"

	// sscGenCounterPath is the path used for storing the token generation
	// counter of "sync points" - number of times all nodes in the cluster
	// have stepped down
	sscGenCounterPath = "core/sscGenCounter/"

	// tokenRevocationPending indicates that the token should not be used
	// again. If this is encountered during an existing request flow, it means
	// that the token is but is currently fulfilling its final use; after this
	// request it will not be able to be looked up as being valid.
	tokenRevocationPending = -1

	// TokenLength is the size of tokens we are currently generating, without
	// any namespace information
	TokenLength = 24

	// NSTokenLength is the size of tokens we are currently generating for namespaces.
	// (TokenLen + "."[1] + nsID)
	NSTokenLength = TokenLength + namespaceIdLength + 1

	// TokenPrefixLength is the length of the new token prefixes ("hvs.", "hvb.",
	// and "hvr.")
	TokenPrefixLength = 4

	// OldTokenPrefixLength is the length of the old token prefixes ("s.", "b.". "r.")
	OldTokenPrefixLength = 2

	// GenerationCounterBuffer is a buffer for the generation counter estimation in the
	// case where a counter cannot be retrieved from storage
	GenerationCounterBuffer = 5

	// MaxRetrySSCTokensGenerationCounter is the maximum number of retries the TokenStore
	// will make when attempting to get the SSCTokensGenerationCounter
	MaxRetrySSCTokensGenerationCounter = 3

	// IgnoreForBilling used for HCP Link batch tokens and inserted into the InternalMeta
	// Tokens created for the purpose of HCP Link should bypass counting for billing purposes
	IgnoreForBilling = "ignore_for_billing"
)

var (
	// displayNameSanitize is used to sanitize a display name given to a token.
	displayNameSanitize = regexp.MustCompile("[^a-zA-Z0-9-]")

	// pathSuffixSanitize is used to ensure a path suffix in a role is valid.
	pathSuffixSanitize = regexp.MustCompile(`\w[\w-.]+\w`)

	destroyCubbyhole = func(ctx context.Context, ts *TokenStore, te *logical.TokenEntry) error {
		if ts.cubbyholeBackend == nil {
			// Should only ever happen in testing
			return nil
		}

		if te == nil {
```

这组常量决定了令牌在 barrier 内的布局与长度：`idPrefix = "id/"`、`accessorPrefix = "accessor/"`、`parentPrefix = "parent/"`、`tokenSubPath = "token/"`、`rolesPrefix` 与 `sscGenCounterPath = "core/sscGenCounter/"`。长度与前缀方面：`TokenLength = 24`、`NSTokenLength`（命名空间令牌）、`TokenPrefixLength = 4`（对应 `hvs.`/`hvb.`/`hvr.` 前缀）、`OldTokenPrefixLength = 2`、`GenerationCounterBuffer = 5`、`MaxRetrySSCTokensGenerationCounter = 3`；`tokenRevocationPending = -1` 用负值标记待撤销。随后的 sanitize 正则与 `destroyCubbyhole` 声明说明令牌 ID 在写入前会被规范化，而 cubbyhole 数据在令牌销毁时一并删除。

### 15. token_store.go：rootToken 的策略与存储路径

原文件 `internal/vault/token_store.go` L1152-1175：
```go
func (ts *TokenStore) rootToken(ctx context.Context) (*logical.TokenEntry, error) {
	ns, err := namespace.FromContext(ctx)
	if err != nil {
		return nil, err
	}

	te := &logical.TokenEntry{
		Policies:     []string{"root"},
		Path:         NamespaceStoragePathPrefix(ns) + "auth/token/root",
		DisplayName:  "root",
		CreationTime: time.Now().Unix(),
		NamespaceID:  ns.ID,
		Type:         logical.TokenTypeService,
	}

	if ns.UUID != namespace.RootNamespaceUUID {
		te.DisplayName = fmt.Sprintf("%s_%s", ns.ID, te.DisplayName)
	}

	if err := ts.create(ctx, te, true /* persist */); err != nil {
		return nil, err
	}
	return te, nil
}
```

`rootToken` 构造的是标准根令牌条目：策略集合固定为 `["root"]`，存储路径为 `auth/token/root`，因此根令牌与普通令牌一样落在令牌存储里、同样可被查找与撤销，而不是某种“内存中的特殊令牌”。结合 `generate_root.go` 中 `generateStandardRootToken.generate` 调用它并返回 `revokeOrphan` 清理函数，可以确定：生成根令牌的流程是“先在令牌存储里建条目，失败则撤销”，而 `GenerateRootUpdate` 的成功响应会把 `te.ExternalID` 返回给最后一个提交分片的操作者。这也解释了为什么文档强调根令牌必须立即撤销——它一旦写入存储就与普通令牌一样长期有效。

### 16. token_store.go：lookupInternal 的批量/SSC 分支、盐化 ID 与撤销判定

原文件 `internal/vault/token_store.go` L1804-1908：
```go
func (ts *TokenStore) lookupInternal(ctx context.Context, id string, salted, tainted bool) (*logical.TokenEntry, error) {
	ns, err := namespace.FromContext(ctx)
	if err != nil {
		return nil, fmt.Errorf("failed to find namespace in context: %w", err)
	}

	// If it starts with "b." or consts.BatchTokenPrefix it's a batch token
	if IsBatchToken(id) {
		return ts.lookupBatchToken(ctx, id)
	}

	// lookupInternal is called internally with tokens that oftentimes come from request
	// parameters that we cannot really guess. Most notably, these calls come from either
	// validateWrappedToken and/or lookupTokenTainted, used in the wrapping token logic.
	// We can't really catch all these instances of lookup token, so we have to check the
	// SSC token in this function itself.
	if IsSSCToken(id) {
		internalID, err := ts.core.DecodeSSCToken(id)
		if err == nil && internalID != "" {
			// A malformed token was passed in, is our best guess here. Just use id going
			// forward.
			id = internalID
		}
	}

	var raw *logical.StorageEntry
	lookupID := id

	if !salted {
		// If possible, always use the token's namespace. If it doesn't match
		// the request namespace, ensure the request namespace is a child
		_, nsID := namespace.SplitIDFromString(id)
		if nsID != "" {
			tokenNS, err := ts.core.NamespaceByID(ctx, nsID)
			if err != nil {
				return nil, fmt.Errorf("failed to look up namespace from the token: %w", err)
			}
			if tokenNS != nil {
				if tokenNS.ID != ns.ID {
					ns = tokenNS
					ctx = namespace.ContextWithNamespace(ctx, tokenNS)
				}
			}
		} else {
			// Any non-root-ns token should have an accessor and child
			// namespaces cannot have custom IDs. If someone omits or tampers
			// with it, the lookup in the root namespace simply won't work.
			ns = namespace.RootNamespace
			ctx = namespace.ContextWithNamespace(ctx, ns)
		}

		lookupID, err = ts.SaltID(ctx, id)
		if err != nil {
			return nil, err
		}
	}

	raw, err = ts.idView(ns).Get(ctx, lookupID)
	if err != nil {
		return nil, fmt.Errorf("failed to read entry: %w", err)
	}

	// Bail if not found
	if raw == nil {
		return nil, nil
	}

	// Unmarshal the token
	entry := new(logical.TokenEntry)
	if err := jsonutil.DecodeJSON(raw.Value, entry); err != nil {
		return nil, fmt.Errorf("failed to decode entry: %w", err)
	}

	// This is a token that is awaiting deferred revocation or tainted
	if entry.NumUses < 0 && !tainted {
		return nil, nil
	}

	if entry.NamespaceID == "" {
		entry.NamespaceID = namespace.RootNamespaceID
	}

	// This will be the upgrade case
	if entry.Type == logical.TokenTypeDefault {
		entry.Type = logical.TokenTypeService
	}

	persistNeeded := false

	// Upgrade the deprecated fields
	if entry.DisplayNameDeprecated != "" {
		if entry.DisplayName == "" {
			entry.DisplayName = entry.DisplayNameDeprecated
		}
		entry.DisplayNameDeprecated = ""
		persistNeeded = true
	}

	if entry.CreationTimeDeprecated != 0 {
		if entry.CreationTime == 0 {
			entry.CreationTime = entry.CreationTimeDeprecated
		}
		entry.CreationTimeDeprecated = 0
		persistNeeded = true
	}
```

`lookupInternal` 是令牌查找的核心：它按令牌类型分流——批量令牌与 SSC（服务侧计数）令牌走各自的无存储或计数路径，普通服务令牌则按 ID 读取存储条目。当令牌未做盐化时，代码会调用 `ts.SaltID` 生成带盐的 ID 再查，这意味着“同一个令牌 ID 在不同盐值下对应的存储键不同”，盐值本身是令牌存储的内部状态。撤销判定使用 `NumUses < 0`：注释说明负值表示该令牌已被标记撤销（对应常量 `tokenRevocationPending = -1`），查找路径据此把已撤销令牌视为不存在或不可用。对检测方而言，令牌查找失败的原因可能是“不存在”“已撤销”“类型不匹配”三类，而 HTTP 层通常只回 403，因此需要结合审计日志里的令牌类型与 accessor 才能区分。

## 六、认证方法挂载与登录校验

### 17. auth.go：setupCredential 的只读窗口、弃用内置插件与后端类型校验

原文件 `internal/vault/auth.go` L1108-1211：
```go
func (c *Core) setupCredential(ctx context.Context, entry *routing.MountEntry) (func(), error) {
	view, err := c.mountEntryView(entry)
	if err != nil {
		return nil, err
	}

	// Mark the view as read-only until the mounting is complete and ensure that
	// it is reset after. This ensures that there will be no writes during the
	// construction of the backend.
	view.SetReadOnlyErr(logical.ErrSetupReadOnly)
	if slices.Contains(singletonMounts, entry.Type) {
		defer view.SetReadOnlyErr(nil)
	}

	// Initialize the backend
	var backend logical.Backend
	sysView := c.mountEntrySysView(entry)
	backend, err = c.newCredentialBackend(ctx, entry, sysView, view)
	if err != nil {
		c.logger.Error("failed to create credential entry", "path", entry.Path, "error", err)
		if !c.isMountable(ctx, entry, consts.PluginTypeCredential) {
			return nil, errLoadAuthFailed
		}

		c.logger.Warn("skipping plugin-based auth entry", "path", entry.Path)
	} else {
		// Do not start up deprecated builtin plugins. If this is a major
		// upgrade, stop unsealing and shutdown. If we've already mounted this
		// plugin, skip backend initialization and mount the data for posterity.
		if versions.IsBuiltinVersion(entry.RunningVersion) {
			_, err := c.handleDeprecatedMountEntry(ctx, entry, consts.PluginTypeCredential)
			if c.isMajorVersionFirstMount(ctx) && err != nil {
				go c.ShutdownCoreError(fmt.Errorf("could not mount %q: %w", entry.Type, err))
				return nil, errLoadAuthFailed
			} else if err != nil {
				c.logger.Error("skipping deprecated auth entry", "name", entry.Type, "path", entry.Path, "error", err)
				backend.Cleanup(ctx)
				backend = nil
			}
		}
	}

	if backend != nil {
		// Check for the correct backend type
		backendType := backend.Type()
		if backendType != logical.TypeCredential {
			return nil, fmt.Errorf("cannot mount %q of type %q as an auth backend", entry.Type, backendType)
		}
	}

	path := routing.CredentialRoutePrefix + entry.Path
	if err = c.router.Mount(backend, path, entry, view); err != nil {
		c.logger.Error("failed to mount auth entry", "path", entry.Path, "namespace", entry.Namespace, "error", err)
		return nil, errLoadAuthFailed
	}

	// Check if this is the token store
	if entry.Type == routing.MountTypeToken {
		c.tokenStore = backend.(*TokenStore)

		// At some point when this isn't beta we may persist this but for
		// now always set it on mount
		entry.Config.TokenType = logical.TokenTypeDefaultService

		// this is loaded *after* the normal mounts, including cubbyhole
		c.router.SetTokenStoreSaltFunc(c.tokenStore.Salt)
		c.tokenStore.cubbyholeBackend = c.router.MatchingBackend(ctx, routing.MountPathCubbyhole).(*CubbyholeBackend)
	}

	// Bind locally as mount entry might be mutated in-between.
	localEntry := entry
	postUnsealFunc := func() {
		postUnsealLogger := c.logger.With("type", localEntry.Type, "version", localEntry.RunningVersion, "path", localEntry.Path)
		if backend == nil {
			postUnsealLogger.Error("skipping initialization for nil auth backend")
			return
		}
		if !slices.Contains(singletonMounts, localEntry.Type) {
			view.SetReadOnlyErr(nil)
		}

		if err := backend.Initialize(namespace.ContextWithNamespace(ctx, localEntry.Namespace), &logical.InitializationRequest{Storage: view}); err != nil {
			postUnsealLogger.Error("failed to initialize auth backend", "error", err)
		}
	}

	c.logger.Info("successfully mounted", "type", entry.Type, "version", entry.RunningVersion, "path", entry.Path, "namespace", entry.Namespace)

	// Ensure the path is tainted if set in the auth table.
	if entry.Tainted {
		// Calculate any namespace prefixes here, because when Taint() is called, there won't be
		// a namespace to pull from the context. This is similar to what we do above in c.router.Mount().
		path = entry.Namespace.Path + path
		c.logger.Debug("tainting a mount due to it being marked as tainted in auth table", "entry.path", entry.Path, "entry.namespace.path", entry.Namespace.Path, "full_path", path)
		if err := c.router.Taint(ctx, path); err != nil {
			return nil, err
		}
	}

	return postUnsealFunc, nil
}

// teardownCredentials is used before we seal the vault to reset the credential
// backends to their unloaded state. This is reversed by loadCredentials.
```

`setupCredential` 先取挂载视图并**立即设为只读**（`logical.ErrSetupReadOnly`），注释说明这是为了保证后端构造期间没有写入；对 `singletonMounts` 中的类型只在函数返回时解除，其余类型在 `postUnsealFunc` 中解除。后端创建失败时，若该条目不可挂载则返回 `errLoadAuthFailed`，否则记录 `skipping plugin-based auth entry` 并继续。对仍标记为内置版本的条目，`handleDeprecatedMountEntry` 会在首次主版本挂载失败时触发 `ShutdownCoreError`；否则只清理后端并置 nil。后端非 nil 时强制校验 `backend.Type() == logical.TypeCredential`，否则返回 `cannot mount %q of type %q as an auth backend`。挂载成功后，若条目类型是令牌存储，则把 `c.tokenStore` 指向该后端、把令牌类型固定为 `TokenTypeDefaultService`，并绑定 salt 函数与 cubbyhole 后端。

### 18. approle/path_login.go：SecretID 用量与 CIDR 校验、递减与删除

原文件 `internal/builtin/credential/approle/path_login.go` L240-348：
```go
		switch entry.SecretIDNumUses {
		case 0:
			//
			// SecretIDNumUses will be zero only if the usage limit was not set at all,
			// in which case, the SecretID will remain to be valid as long as it is not
			// expired.
			//

			// Ensure that the CIDRs on the secret ID are still a subset of that of
			// role's
			err = verifyCIDRRoleSecretIDSubset(entry.CIDRList, role.SecretIDBoundCIDRs)
			if err != nil {
				return nil, err
			}

			// If CIDR restrictions are present on the secret ID, check if the
			// source IP complies to it
			if len(entry.CIDRList) != 0 {
				if req.Connection == nil || req.Connection.RemoteAddr == "" {
					return nil, errors.New("failed to get connection information")
				}

				belongs, err := cidrutil.IPBelongsToCIDRBlocksSlice(req.Connection.RemoteAddr, entry.CIDRList)
				if err != nil {
					return logical.ErrorResponse(err.Error()), logical.ErrInvalidRequest
				}

				if !belongs {
					return logical.ErrorResponse(fmt.Errorf(
						"source address %q unauthorized through CIDR restrictions on the secret ID",
						req.Connection.RemoteAddr,
					).Error()), nil
				}
			}
		default:
			//
			// If the SecretIDNumUses is non-zero, it means that its use-count should be updated
			// in the storage. Switch the lock from a `read` to a `write` and update
			// the storage entry.
			//

			secretIDLock.RUnlock()
			secretIDLock.Lock()
			unlockFunc = secretIDLock.Unlock

			// Lock switching may change the data. Refresh the contents.
			entry, err = b.nonLockedSecretIDStorageEntry(ctx, req.Storage, role.SecretIDPrefix, roleNameHMAC, secretIDHMAC)
			if err != nil {
				return nil, err
			}
			if entry == nil {
				return logical.ErrorResponse("invalid secret_id %q", secretID), nil
			}

			// If there exists a single use left, delete the SecretID entry from
			// the storage but do not fail the validation request. Subsequent
			// requests to use the same SecretID will fail.
			if entry.SecretIDNumUses == 1 {
				// Delete the secret IDs accessor first
				err = b.deleteSecretIDAccessorEntry(ctx, req.Storage, entry.SecretIDAccessor, role.SecretIDPrefix)
				if err != nil {
					return nil, err
				}
				err = req.Storage.Delete(ctx, entryIndex)
				if err != nil {
					return nil, fmt.Errorf("failed to delete secret ID: %w", err)
				}
			} else {
				// If the use count is greater than one, decrement it and update the last updated time.
				entry.SecretIDNumUses -= 1
				entry.LastUpdatedTime = time.Now()

				sEntry, err := logical.StorageEntryJSON(entryIndex, &entry)
				if err != nil {
					return nil, err
				}

				err = req.Storage.Put(ctx, sEntry)
				if err != nil {
					return nil, err
				}
			}

			// Ensure that the CIDRs on the secret ID are still a subset of that of
			// role's
			err = verifyCIDRRoleSecretIDSubset(entry.CIDRList, role.SecretIDBoundCIDRs)
			if err != nil {
				return nil, err
			}

			// If CIDR restrictions are present on the secret ID, check if the
			// source IP complies to it
			if len(entry.CIDRList) != 0 {
				if req.Connection == nil || req.Connection.RemoteAddr == "" {
					return nil, errors.New("failed to get connection information")
				}

				belongs, err := cidrutil.IPBelongsToCIDRBlocksSlice(req.Connection.RemoteAddr, entry.CIDRList)
				if err != nil || !belongs {
					return logical.ErrorResponse(
						fmt.Errorf(
							"source address %q unauthorized by CIDR restrictions on the secret ID: %w",
							req.Connection.RemoteAddr,
							err,
						).Error(),
					), nil
				}
			}
		}
```

登录路径在拿到 SecretID 条目后按 `SecretIDNumUses` 分支处理：为 0 表示不限次数；否则每次成功使用都要递减计数，递减到 0 时连同 SecretID 条目一起删除，从而实现“一次性 SecretID”。CIDR 校验把角色绑定的 CIDR 列表与 SecretID 绑定的 CIDR 列表做子集关系判断，不满足时拒绝登录；两者都为空表示不限制来源。由于计数递减与删除发生在同一次请求内，并发登录同一个 SecretID 时会争用 `secretIDLock`，因此“一次性 SecretID 被并发重放”在实现上是被锁串行化的，但观测方只能看到成功与失败的结果，看不到被拒绝的并发尝试次数。

### 19. approle/validation.go：CIDR 子集错误、HMAC 输入上限与存储条目规范化

原文件 `internal/builtin/credential/approle/validation.go` L100-190：
```go
				return fmt.Errorf(
					"failed to verify subset relationship between CIDR blocks on the role %q and CIDR blocks on the secret ID %q: %w",
					roleBoundCIDRList,
					secretIDCIDRs,
					err,
				)
			}
		}
	}

	return nil
}

const maxHmacInputLength = 4096

// Creates a SHA256 HMAC of the given 'value' using the given 'key' and returns
// a hex encoded string.
func createHMAC(key, value string) (string, error) {
	if key == "" {
		return "", errors.New("invalid HMAC key")
	}

	if len(value) > maxHmacInputLength {
		return "", fmt.Errorf("value is longer than maximum of %d bytes", maxHmacInputLength)
	}

	hm := hmac.New(sha256.New, []byte(key))
	hm.Write([]byte(value))
	return hex.EncodeToString(hm.Sum(nil)), nil
}

func (b *backend) secretIDLock(secretIDHMAC string) *locksutil.LockEntry {
	return locksutil.LockForKey(b.secretIDLocks, secretIDHMAC)
}

func (b *backend) secretIDAccessorLock(secretIDAccessor string) *locksutil.LockEntry {
	return locksutil.LockForKey(b.secretIDAccessorLocks, secretIDAccessor)
}

func decodeSecretIDStorageEntry(entry *logical.StorageEntry) (*secretIDStorageEntry, error) {
	result := secretIDStorageEntry{}
	if err := entry.DecodeJSON(&result); err != nil {
		return nil, err
	}

	cleanup := func(in []string) []string {
		if len(in) == 0 {
			// Don't change unnecessarily, if it was empty list leave as empty list
			// instead of making it nil.
			return in
		}
		var out []string
		for _, s := range in {
			out = append(out, parseip.TrimLeadingZeroesCIDR(s))
		}
		return out
	}

	result.CIDRList = cleanup(result.CIDRList)
	result.TokenBoundCIDRs = cleanup(result.TokenBoundCIDRs)
	return &result, nil
}

// nonLockedSecretIDStorageEntry fetches the secret ID properties from physical
// storage. The entry will be indexed based on the given HMACs of both role
// name and the secret ID. This method will not acquire secret ID lock to fetch
// the storage entry. Locks need to be acquired before calling this method.
func (b *backend) nonLockedSecretIDStorageEntry(ctx context.Context, s logical.Storage, roleSecretIDPrefix, roleNameHMAC, secretIDHMAC string) (*secretIDStorageEntry, error) {
	if secretIDHMAC == "" {
		return nil, errors.New("missing secret ID HMAC")
	}

	if roleNameHMAC == "" {
		return nil, errors.New("missing role name HMAC")
	}

	// Prepare the storage index at which the secret ID will be stored
	entryIndex := fmt.Sprintf("%s%s/%s", roleSecretIDPrefix, roleNameHMAC, secretIDHMAC)

	entry, err := s.Get(ctx, entryIndex)
	if err != nil {
		return nil, err
	}
	if entry == nil {
		return nil, nil
	}

	result, err := decodeSecretIDStorageEntry(entry)
	if err != nil {
		return nil, err
	}
```

CIDR 子集校验失败时返回的错误文本包含角色与 SecretID 两侧的 CIDR 列表，便于定位是哪一侧配置不一致。`maxHmacInputLength = 4096` 是 HMAC 输入的长度上限：`createHMAC` 对空密钥返回 `invalid HMAC key`，对超长输入返回 `value is longer than maximum of %d bytes`，然后用 SHA-256 计算并以十六进制返回——SecretID 在存储中只以 HMAC 形式出现。`decodeSecretIDStorageEntry` 在解码后用 `parseip.TrimLeadingZeroesCIDR` 规范化 CIDR 列表，注释说明空列表保持空列表而不转成 nil（避免无谓的存储改写）。`nonLockedSecretIDStorageEntry` 要求 SecretID 与角色名的 HMAC 都非空，并以 `roleSecretIDPrefix + roleNameHMAC + "/" + secretIDHMAC` 作为存储索引——调用方必须先自行加锁。

### 20. userpass/path_login.go：防时序泄漏的 dummyHash 与 bcrypt 登录判定

原文件 `internal/builtin/credential/userpass/path_login.go` L20-120：
```go
// bcrypt.GenerateFromPassword is impossible to error, assuming we:
// - provide password of a appriopriate length (<72)
// - provide valid cost
// both criteria we meet
var dummyHash, _ = bcrypt.GenerateFromPassword([]byte("dummy"), bcrypt.DefaultCost)

func pathLogin(b *backend) *framework.Path {
	return &framework.Path{
		Pattern: "login/" + framework.GenericNameRegex("username"),

		DisplayAttrs: &framework.DisplayAttributes{
			OperationPrefix: operationPrefixUserpass,
			OperationVerb:   "login",
		},

		Fields: map[string]*framework.FieldSchema{
			"username": {
				Type:        framework.TypeString,
				Description: "Username of the user.",
			},

			"password": {
				Type:        framework.TypeString,
				Description: "Password for this user.",
			},
		},

		Operations: map[logical.Operation]framework.OperationHandler{
			logical.UpdateOperation: &framework.PathOperation{
				Callback: b.pathLogin,
			},
			logical.AliasLookaheadOperation: &framework.PathOperation{
				Callback: b.pathLoginAliasLookahead,
			},
		},

		HelpSynopsis:    pathLoginSyn,
		HelpDescription: pathLoginDesc,
	}
}

func (b *backend) pathLoginAliasLookahead(ctx context.Context, req *logical.Request, d *framework.FieldData) (*logical.Response, error) {
	username := strings.ToLower(d.Get("username").(string))
	if username == "" {
		return nil, errors.New("missing username")
	}

	return &logical.Response{
		Auth: &logical.Auth{
			Alias: &logical.Alias{
				Name: username,
			},
		},
	}, nil
}

func (b *backend) pathLogin(ctx context.Context, req *logical.Request, d *framework.FieldData) (*logical.Response, error) {
	username := strings.ToLower(d.Get("username").(string))

	password := d.Get("password").(string)
	if password == "" {
		return nil, errors.New("missing password")
	}

	// bypass cache as we want to hit the storage
	getUserCtx := physical.CacheRefreshContext(ctx, false)
	// Get the user and validate auth
	user, userError := b.user(getUserCtx, req.Storage, username)

	var userPassword []byte
	// If there was an error or it's nil, we fake a password hash
	// for the bcrypt check so as not to have a timing leak.
	if user != nil && userError == nil {
		if len(user.PasswordHash) == 0 {
			return logical.ErrorResponse("invalid username or password"), nil
		}

		userPassword = user.PasswordHash
	} else {
		// This is still acceptable as bcrypt will still make sure
		// it takes comparable amount of time, assuming the hash
		// meets the criteria set before hash comparison
		userPassword = dummyHash
	}

	// Check for a password match.
	passwordBytes := []byte(password)
	if err := bcrypt.CompareHashAndPassword(userPassword, passwordBytes); err != nil {
		// The failed login info of existing users alone are tracked as only
		// existing user's failed login information is stored in storage for optimization
		if user == nil || userError != nil {
			return logical.ErrorResponse("invalid username or password"), nil
		}
		return logical.ErrorResponse("invalid username or password"), logical.ErrInvalidCredentials
	}

	if userError != nil {
		return nil, userError
	}
	if user == nil {
		return logical.ErrorResponse("invalid username or password"), nil
```

文件开头定义了一个 `dummyHash`，注释说明 `bcrypt.GenerateFromPassword` 在给定条件下不会出错，该哈希用于在用户名不存在时仍然执行一次 bcrypt 比较，从而避免通过响应时间区分“用户不存在”与“密码错误”。登录路径读取用户名与密码后计算 bcrypt 哈希并与存储值比较，失败时统一返回 `invalid username or password` 与 `logical.ErrInvalidCredentials`——错误文本不区分用户名与密码哪一侧出错。这一设计把“用户枚举”挡在响应内容与时序两个层面，但也意味着审计日志里看不到“用户名不存在”这类细节，除非认证后端自身记录。

## 七、cubbyhole：每令牌私有存储

### 21. logical_cubbyhole.go：每令牌私有视图与随令牌销毁

原文件 `internal/vault/logical_cubbyhole.go` L21-80：
```go
// CubbyholeBackendFactory constructs a new cubbyhole backend
func CubbyholeBackendFactory(ctx context.Context, conf *logical.BackendConfig) (logical.Backend, error) {
	if conf == nil {
		return nil, errors.New("configuration passed into backend is nil")
	}

	b := &CubbyholeBackend{}
	b.Backend = &framework.Backend{
		Help:           strings.TrimSpace(cubbyholeHelp),
		RunningVersion: versions.GetBuiltinVersion(consts.PluginTypeSecrets, "cubbyhole"),
		Paths:          b.paths(),
	}

	return b, b.Setup(ctx, conf)
}

// CubbyholeBackend is used for storing secrets directly into the physical
// backend. The secrets are encrypted in the durable storage.
// This differs from kv in that every token has its own private
// storage view. The view is removed when the token expires.
type CubbyholeBackend struct {
	*framework.Backend

	saltUUID string
}

func (b *CubbyholeBackend) paths() []*framework.Path {
	return []*framework.Path{
		{
			Pattern: framework.MatchAllRegex("path"),

			DisplayAttrs: &framework.DisplayAttributes{
				OperationPrefix: "cubbyhole",
			},

			Fields: map[string]*framework.FieldSchema{
				"path": {
					Type:        framework.TypeString,
					Description: "Specifies the path of the secret.",
				},
			},

			Operations: map[logical.Operation]framework.OperationHandler{
				logical.ReadOperation: &framework.PathOperation{
					Callback: b.handleRead,
					DisplayAttrs: &framework.DisplayAttributes{
						OperationVerb: "read",
					},
					Summary: "Retrieve the secret at the specified location.",
				},
				logical.UpdateOperation: &framework.PathOperation{
					Callback: b.handleWrite,
					DisplayAttrs: &framework.DisplayAttributes{
						OperationVerb: "write",
					},
					Summary: "Store a secret at the specified location.",
				},
				logical.CreateOperation: &framework.PathOperation{
					Callback: b.handleWrite,
					DisplayAttrs: &framework.DisplayAttributes{
```

cubbyhole 后端的工厂与注释写明其语义：每个令牌拥有私有的存储视图，数据随令牌过期或撤销而移除。路径定义包含读写回调，读路径按令牌 ID 定位视图，因此不同令牌即使使用相同的相对路径也互不可见。结合 `token_store.go` 中的 `destroyCubbyhole` 与默认策略里授予 `cubbyhole/*` 全部能力的声明，可以看到这一机制的边界：它依赖令牌 ID 做隔离，且默认策略允许令牌自由读写自己的 cubbyhole。响应包装（response wrapping）正是建立在 cubbyhole 之上——`policy_store.go` 中的 `response-wrapping` 固定策略授予 `cubbyhole/response` 的 create/read 能力。

## 八、文档声明与实现对照

### 22. concepts/tokens.mdx：令牌类型、令牌存储与根令牌的三种产生方式

原文件 `website/content/docs/concepts/tokens.mdx` L60-127：
```mdx
## Token types

There are two types of tokens: `service` tokens and `batch` tokens. A section
near the bottom of this page contains detailed information about their
differences, but it is useful to understand other token concepts first. The
features in the following sections all apply to service tokens, and their
applicability to batch tokens is discussed later.

## The token store

Often in documentation or in help channels, the "token store" is referenced.
This is the same as the [`token` authentication
backend](../auth/token.mdx). This is a special
backend in that it is responsible for creating and storing tokens, and cannot
be disabled. It is also the only auth method that has no login
capability -- all actions require existing authenticated tokens.

## Root tokens

Root tokens are tokens that have the `root` policy attached to them. Root
tokens can do anything in OpenBao. _Anything_. In addition, they are the only
type of token within OpenBao that can be set to never expire without any renewal
needed. As a result, it is purposefully hard to create root tokens; in fact
there are only three ways to create root tokens:

1. The initial root token generated at `bao operator init` time -- this token has no
   expiration
1. By using another root token; a root token with an expiration cannot create a
   root token that never expires
1. By using `bao operator generate-root`
   with the permission of a quorum of unseal key holders

Root tokens are useful in development but should be extremely carefully guarded
in production. In fact, the OpenBao team recommends that root tokens are only
used for just enough initial setup (usually, setting up auth methods
and policies necessary to allow administrators to acquire more limited tokens)
or in emergencies, and are revoked immediately after they are no longer needed.
If a new root token is needed, the `operator generate-root` command and associated
[API endpoint](../api/system/generate-root.mdx) can be used to generate one on-the-fly.

It is also good security practice for there to be multiple eyes on a terminal
whenever a root token is live. This way multiple people can verify as to the
tasks performed with the root token, and that the token was revoked immediately
after these tasks were completed.

## Token hierarchies and orphan tokens

Normally, when a token holder creates new tokens, these tokens will be created
as children of the original token; tokens they create will be children of them;
and so on. When a parent token is revoked, all of its child tokens -- and all
of their leases -- are revoked as well. This ensures that a user cannot escape
revocation by simply generating a never-ending tree of child tokens.

Often this behavior is not desired, so users with appropriate access can create
`orphan` tokens. These tokens have no parent -- they are the root of their own
token tree. These orphan tokens can be created:

1. Via `write` access to the `auth/token/create-orphan` endpoint
1. By having `sudo` or `root` access to the `auth/token/create`
   and setting the `no_parent` parameter to `true`
1. Via token store roles
1. By logging in with any other (non-`token`) auth method

Users with appropriate permissions can also use the `auth/token/revoke-orphan`
endpoint, which revokes the given token but rather than revoke the rest of the
tree, it instead sets the tokens' immediate children to be orphans. Use with
caution!

```

文档区分 service 与 batch 两类令牌，并说明 token store 就是 `token` 认证后端：它负责创建与存储令牌、不可禁用，且是唯一没有登录能力的认证方法（所有操作都需要已有令牌）。根令牌被定义为附带 `root` 策略的令牌，可以做任何事，且是唯一可以设置为永不过期而无需续期的类型；文档列出产生根令牌的**三种**途径：`bao operator init` 的初始根令牌、用另一个根令牌创建、以及 `bao operator generate-root` 配合法定人数的 unseal key 持有者。令牌层级方面，父令牌撤销会连带撤销所有子令牌及其租约，而 orphan 令牌没有父节点，可以通过 `auth/token/create-orphan`、`sudo`/`root` 加 `no_parent=true`、令牌存储角色或用其它认证方法登录来创建。

### 23. concepts/storage.mdx：存储后端选择与备份的两部分

原文件 `website/content/docs/concepts/storage.mdx` L12-39：
```mdx
## Supported storage backends

Many other options for storage are available for OpenBao - see our
[Storage Configuration](../configuration/storage/index.mdx) section for more
information.

:::info

**Choosing a storage backend:** Refer to the [integrated Storage vs. external
storage](../configuration/storage/index.mdx#integrated-storage-raft-vs-postgresql)
section of the storage configuration page to help make a decision about which
storage backend to use.

:::

## Backups

Due to the highly flexible nature of OpenBao's potential storage configurations,
providing exact guidance on backing up OpenBao is challenging.

When backing up OpenBao, there are two pieces to consider:

1. OpenBao's encrypted data in the storage backend
2. Configuration files and management scripts for running the OpenBao server

There's also a big question - what is the error case you're trying to guard
against by saving a backup?

```

文档把存储后端的选择指向配置页的“集成存储 vs 外部存储”小节，并强调备份需要同时考虑两部分：存储后端中的**加密数据**，以及运行服务的配置文件与管理脚本。它还提出一个前置问题——备份要防的是哪种错误情形。这一段与 `sdk/physical/physical.go` 中“物理后端完全不可信”的接口注释互为补充：备份能恢复的是密文与配置，不能恢复密钥；结合概念文档中“seal 机制密钥被永久删除则即使有备份也无法恢复”的警告，可以确定备份策略必须与 seal 机制的生命周期一起规划。

### 24. concepts/integrated-storage/index.mdx：节点间 mTLS、加入前提与不可重加入

原文件 `website/content/docs/concepts/integrated-storage/index.mdx` L24-59：
```mdx
## Server-to-Server communication

Once nodes are joined to one another they begin to communicate using mTLS over
OpenBao's cluster port. The cluster port defaults to `8201`. The TLS information
is exchanged at join time and is rotated on a cadence.

A requirement for Integrated Storage is that the
[`cluster_addr`](../ha.mdx#per-node-cluster-address) configuration option
is set. This allows OpenBao to assign an address to the node ID at join time.

## Cluster membership

This section will outline how to bootstrap and manage a cluster of OpenBao nodes
running Integrated Storage.

Integrated Storage is bootstrapped during the initialization process
and results in a cluster of size 1. Depending on the [desired deployment
size](../../internals/integrated-storage.mdx#deployment-table), nodes can be joined
to the active OpenBao node.

### Joining nodes

Joining is the process of taking an uninitialized OpenBao node and making it a
member of an existing cluster. In order to authenticate the new node to the
cluster it must use the same seal mechanism. If using a Auto Unseal the node
must be configured to use the same KMS provider and Key as the cluster it's
attempting to join. If using a Shamir seal the unseal keys must be provided to
the new node before the join process can complete. Once a node has successfully
joined, data from the active node can begin to replicate to it. Once a node has
been joined it cannot be re-joined to a different cluster.

You can either join the node automatically via the config file or manually through the
API (both methods described below). When joining a node, the API address of the leader node must be used. We
recommend setting the [`api_addr`](../ha.mdx#direct-access) configuration
option on all nodes to make joining simpler.

```

文档说明节点加入后通过集群端口（默认 `8201`）使用 mTLS 通信，TLS 信息在加入时交换并按周期轮换；集成存储要求必须配置 `cluster_addr`，以便在加入时为节点 ID 分配地址。加入流程的前提是使用**相同的 seal 机制**：Auto Unseal 下必须配置相同的 KMS provider 与 Key，Shamir 下必须先向新节点提供 unseal key；加入成功后数据开始从 active 节点复制，并且**一个节点加入后不能再加入另一个集群**。文档还指出集成存储在初始化过程中被 bootstrap 为大小 1 的集群。这些约束与 `raft.go` 中的 `BAO_RAFT_RETRY_JOIN_AS_NON_VOTER` 环境变量、`core.go` 中的 `isRaftUnseal` 分支共同构成“节点加入”这一信任边界的两侧。

### 25. api/system/seal.mdx：密封端点的权限与 HA 限制

原文件 `website/content/docs/api/system/seal.mdx` L5-20：
```mdx
# `/sys/seal`

The `/sys/seal` endpoint seals the OpenBao.

## Seal

This endpoint seals the OpenBao. In HA mode, only an active node can be sealed.
Standby nodes should be restarted to get the same effect. Requires a token with
`root` policy or `sudo` capability on the path.

| Method | Path        |
| :----- | :---------- |
| `POST` | `/sys/seal` |

### Sample request

```

文档写明 `/sys/seal` 会密封 OpenBao，HA 模式下只有 active 节点可以被密封，standby 节点应通过重启达到同样效果；权限要求是持有 `root` 策略或对该路径有 `sudo` 能力。请求为 `POST /sys/seal`。对照实现可以补充两点：`internal/http/sys_seal.go` 的 `handleSysSeal` 只接受 Update 操作，权限不足时返回 403；而 `core.go` 的 `sealInternalWithOptions` 通过 CAS 保证重复密封幂等，并在 `DefaultMaxRequestDuration` 窗口内排空在途请求。文档没有说明排空窗口，这一点只能从代码获得。

### 26. api/system/seal-status.mdx：未认证的密封状态端点

原文件 `website/content/docs/api/system/seal-status.mdx` L9-18：
```mdx
## Seal status

This endpoint returns the seal status of the OpenBao. This is an unauthenticated
endpoint.

| Method | Path               |
| :----- | :----------------- |
| `GET`  | `/sys/seal-status` |

### Sample request
```

文档明确该端点返回 OpenBao 的密封状态，且**是未认证端点**（`GET /sys/seal-status`）。这一点与 `handler.go` 把 `seal-status` 注册为非逻辑系统端点、以及 `restrictedSysAPIsNonLogical` 列表中包含 `seal`/`unseal`/`init` 等条目相互印证：“受限”指的是这些路径不走逻辑路由与策略评估，而不是要求令牌。对检测方而言，未认证可读意味着密封状态、初始化状态、阈值 t/n 与进度 progress 都可以在无令牌的情况下获取，因此“观察密封进度”本身不需要任何凭据，而 `internals/security.mdx` 也把指纹识别与命名空间存在性推断列为威胁模型之外。
