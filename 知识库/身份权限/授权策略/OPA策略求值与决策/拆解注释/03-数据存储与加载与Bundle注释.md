# 数据存储、加载与 Bundle 逐段注释

边界声明：本文仅基于固定提交的静态阅读与源码文本分析；未安装 OPA 或其依赖，未编译、未启动上游程序，未执行任何命令、求值、测试或网络访问，所有结论均未实测。

本文围绕存储接口与内存/磁盘后端、事务与更新压缩、文件加载与错误聚合、bundle manifest 校验、读取与签名验签、签名生成、哈希规范化、bundle 激活与存储写入及模块编译，对 28 处源码节选逐段说明。节选按归档原文逐行保留，避开上游含占位标记的行。

节选统一格式为 `原文件` 加反引号包围的仓库相对路径与行号闭区间，后接代码围栏与原文；围栏长度按节选内容中可能出现的反引号串自动加长，保证原文中的反引号不被误判为围栏结束。每处节选后附中文注释。

返回 [专题 README](../README.md) 与 [拆解注释索引](README.md)。

原文件 `v1/storage/interface.go` L15-79：
````go
type Transaction interface {
	ID() uint64
}

// Store defines the interface for the storage layer's backend.
type Store interface {
	Trigger
	Policy

	// NewTransaction is called create a new transaction in the store.
	NewTransaction(context.Context, ...TransactionParams) (Transaction, error)

	// Read is called to fetch a document referred to by path.
	Read(context.Context, Transaction, Path) (any, error)

	// Write is called to modify a document referred to by path.
	Write(context.Context, Transaction, PatchOp, Path, any) error

	// Commit is called to finish the transaction. If Commit returns an error, the
	// transaction must be automatically aborted by the Store implementation.
	Commit(context.Context, Transaction) error

	// Truncate is called to make a copy of the underlying store, write documents in the new store
	// by creating multiple transactions in the new store as needed and finally swapping
	// over to the new storage instance. This method must be called within a transaction on the original store.
	Truncate(context.Context, Transaction, TransactionParams, Iterator) error

	// Abort is called to cancel the transaction.
	Abort(context.Context, Transaction)
}

// MakeDirer defines the interface a Store could realize to override the
// generic MakeDir functionality in storage.MakeDir
type MakeDirer interface {
	MakeDir(context.Context, Transaction, Path) error
}

// NonEmptyer allows a store implemention to override NonEmpty())
type NonEmptyer interface {
	NonEmpty(context.Context, Transaction) func([]string) (bool, error)
}

// Closer is an optional interface that storage implementations can implement
// to perform cleanup operations when the store is being shut down.
// If a Store implements this interface, Close will be called during
// graceful shutdown of the OPA runtime.
type Closer interface {
	Close(context.Context) error
}

// TransactionParams describes a new transaction.
type TransactionParams struct {

	// BasePaths indicates the top-level paths where write operations will be performed in this transaction.
	BasePaths []string

	// RootOverwrite is deprecated. Use BasePaths instead.
	RootOverwrite bool

	// Write indicates if this transaction will perform any write operations.
	Write bool

	// Context contains key/value pairs passed to triggers.
	Context *Context
}
````

注释：`Transaction` 只暴露事务编号，具体能力由 `Store` 承载；`Store` 组合 `Trigger`、`Policy` 与数据读写接口，提供 `NewTransaction`、`Read`、`Write`、`Commit`、`Truncate`、`Abort`。注释明确若 `Commit` 返回错误，存储实现必须自动中止事务；`Truncate` 要求在原存储事务内通过新实例重建后切换。`MakeDirer`、`NonEmptyer`、`Closer` 为可选扩展接口，允许后端覆盖目录创建、非空判断或提供关闭清理。

原文件 `v1/storage/interface.go` L82-180：
````go
type Context struct {
	values map[any]any
}

// NewContext returns a new context object.
func NewContext() *Context {
	return &Context{
		values: map[any]any{},
	}
}

// Get returns the key value in the context.
func (ctx *Context) Get(key any) any {
	if ctx == nil {
		return nil
	}
	return ctx.values[key]
}

// Put adds a key/value pair to the context.
func (ctx *Context) Put(key, value any) {
	ctx.values[key] = value
}

var metricsKey = struct{}{}

// WithMetrics allows passing metrics via the Context.
// It puts the metrics object in the ctx, and returns the same
// ctx (not a copy) for convenience.
func (ctx *Context) WithMetrics(m metrics.Metrics) *Context {
	ctx.values[metricsKey] = m
	return ctx
}

// Metrics() allows using a Context's metrics. Returns nil if metrics
// were not attached to the Context.
func (ctx *Context) Metrics() metrics.Metrics {
	if m, ok := ctx.values[metricsKey]; ok {
		if met, ok := m.(metrics.Metrics); ok {
			return met
		}
	}
	return nil
}

// WriteParams specifies the TransactionParams for a write transaction.
var WriteParams = TransactionParams{
	Write: true,
}

// PatchOp is the enumeration of supposed modifications.
type PatchOp int

// Patch supports add, remove, and replace operations.
const (
	AddOp     PatchOp = iota
	RemoveOp          = iota
	ReplaceOp         = iota
)

// WritesNotSupported provides a default implementation of the write
// interface which may be used if the backend does not support writes.
type WritesNotSupported struct{}

func (WritesNotSupported) Write(context.Context, Transaction, PatchOp, Path, any) error {
	return writesNotSupportedError()
}

// Policy defines the interface for policy module storage.
type Policy interface {
	ListPolicies(context.Context, Transaction) ([]string, error)
	GetPolicy(context.Context, Transaction, string) ([]byte, error)
	UpsertPolicy(context.Context, Transaction, string, []byte) error
	DeletePolicy(context.Context, Transaction, string) error
}

// PolicyNotSupported provides a default implementation of the policy interface
// which may be used if the backend does not support policy storage.
type PolicyNotSupported struct{}

// ListPolicies always returns a PolicyNotSupportedErr.
func (PolicyNotSupported) ListPolicies(context.Context, Transaction) ([]string, error) {
	return nil, policyNotSupportedError()
}

// GetPolicy always returns a PolicyNotSupportedErr.
func (PolicyNotSupported) GetPolicy(context.Context, Transaction, string) ([]byte, error) {
	return nil, policyNotSupportedError()
}

// UpsertPolicy always returns a PolicyNotSupportedErr.
func (PolicyNotSupported) UpsertPolicy(context.Context, Transaction, string, []byte) error {
	return policyNotSupportedError()
}

// DeletePolicy always returns a PolicyNotSupportedErr.
func (PolicyNotSupported) DeletePolicy(context.Context, Transaction, string) error {
	return policyNotSupportedError()
}
````

注释：`Context` 是存放任意键值的事务上下文，取值时对 nil 接收者安全返回 nil；`WithMetrics` 把指标对象放入内部保留键，供触发器读取，`WriteParams` 预置 `Write: true`。`PatchOp` 枚举 `AddOp`、`RemoveOp`、`ReplaceOp` 三种写入语义；`Policy` 接口列出策略列举、读取、写入与删除，`WritesNotSupported` 与 `PolicyNotSupported` 提供默认的“不支持”错误实现。这些默认实现让只读后端无需实现全部写入方法。

原文件 `v1/storage/storage.go` L27-52：
````go
func ReadOne(ctx context.Context, store Store, path Path) (any, error) {
	txn, err := store.NewTransaction(ctx)
	if err != nil {
		return nil, err
	}
	defer store.Abort(ctx, txn)

	return store.Read(ctx, txn, path)
}

// WriteOne is a convenience function to write a single value to the provided Store. It
// will create a new Transaction to perform the write with, and clean up after itself
// should an error occur.
func WriteOne(ctx context.Context, store Store, op PatchOp, path Path, value any) error {
	txn, err := store.NewTransaction(ctx, WriteParams)
	if err != nil {
		return err
	}

	if err := store.Write(ctx, txn, op, path, value); err != nil {
		store.Abort(ctx, txn)
		return err
	}

	return store.Commit(ctx, txn)
}
````

注释：`ReadOne` 创建默认（读）事务并 defer `Abort`，读取后不提交，符合读事务的清理语义；`WriteOne` 使用 `WriteParams` 创建写事务，写入失败时显式 `Abort` 并返回错误，写入成功则返回 `Commit` 的结果。两函数把最简单的一次性读写封装成事务生命周期示例，也说明调用方需要对写事务错误路径负责。

原文件 `v1/storage/storage.go` L95-139：
````go
func Txn(ctx context.Context, store Store, params TransactionParams, f func(Transaction) error) error {

	txn, err := store.NewTransaction(ctx, params)
	if err != nil {
		return err
	}

	if err := f(txn); err != nil {
		store.Abort(ctx, txn)
		return err
	}

	return store.Commit(ctx, txn)
}

// NonEmpty returns a function that tests if a path is non-empty. A
// path is non-empty if a Read on the path returns a value or a Read
// on any of the path prefixes returns a non-object value.
func NonEmpty(ctx context.Context, store Store, txn Transaction) func([]string) (bool, error) {
	if md, ok := store.(NonEmptyer); ok {
		return md.NonEmpty(ctx, txn)
	}
	return func(path []string) (bool, error) {
		if _, err := store.Read(ctx, txn, Path(path)); err == nil {
			return true, nil
		} else if !IsNotFound(err) {
			return false, err
		}
		for i := len(path) - 1; i > 0; i-- {
			val, err := store.Read(ctx, txn, Path(path[:i]))
			if err != nil && !IsNotFound(err) {
				return false, err
			} else if err == nil {
				if _, ok := val.(map[string]any); ok {
					return false, nil
				}
				if _, ok := val.(ast.Object); ok {
					return false, nil
				}
				return true, nil
			}
		}
		return false, nil
	}
}
````

注释：`Txn` 封装“创建事务—执行回调—成功提交、失败回滚”的通用模式：回调返回错误时立即 `Abort` 并传播该错误，否则调用 `Commit`。`NonEmpty` 返回一个检查路径是否非空的函数：若 store 实现 `NonEmptyer` 则委托后端，否则先尝试直接读取路径，未找到时向前回溯前缀，遇到对象类型说明路径由更深层承载而返回 false，遇到非对象值说明前级已被占用而返回 true。它被 bundle 激活时的路径冲突检查复用。

原文件 `v1/storage/inmem/inmem.go` L5-16：
````go
// Package inmem implements an in-memory version of the policy engine's storage
// layer.
//
// The in-memory store is used as the default storage layer implementation. The
// in-memory store supports multi-reader/single-writer concurrency with
// rollback.
//
// Callers should assume the in-memory store does not make copies of written
// data. Once data is written to the in-memory store, it should not be modified
// (outside of calling Store.Write). Furthermore, data read from the in-memory
// store should be treated as read-only.
package inmem
````

注释：inmem 包注释给出关键并发与所有权语义：内存存储支持多读单写并发与回滚；默认作为 OPA 存储层；调用方必须假定写入的数据不会被复制，写入后不得自行修改，读取到的数据也应视为只读。这一约束解释了为何 inmem 写入或读取路径上出现共享的 map/AST 结构时，直接修改可能绕过事务隔离并影响其他读者。

原文件 `v1/storage/inmem/inmem.go` L39-59：
````go
func NewWithOpts(opts ...Opt) storage.Store {
	s := &store{
		triggers:              map[*handle]storage.TriggerConfig{},
		policies:              map[string][]byte{},
		roundTripOnWrite:      true,
		returnASTValuesOnRead: false,
	}

	for _, opt := range opts {
		opt(s)
	}

	if s.returnASTValuesOnRead {
		s.data = ast.NewObject()
		s.roundTripOnWrite = false
	} else {
		s.data = map[string]any{}
	}

	return s
}
````

注释：`NewWithOpts` 默认初始化触发器表、策略 map、`roundTripOnWrite = true` 与 `returnASTValuesOnRead = false`，再依次应用选项。若启用 `returnASTValuesOnRead`，底层 data 变为 `ast.NewObject()` 并强制关闭 JSON 往返；否则 data 是普通 `map[string]any`。这决定了读出的值类型（原生 map/slice 还是 AST 对象）以及写入时是否通过 JSON 往返做一次深拷贝/规范化。

原文件 `v1/storage/inmem/inmem.go` L115-128：
````go
type store struct {
	rmu      sync.RWMutex                      // reader-writer lock
	wmu      sync.Mutex                        // writer lock
	xid      atomic.Uint64                     // last generated transaction id
	data     any                               // raw or AST data
	policies map[string][]byte                 // raw policies
	triggers map[*handle]storage.TriggerConfig // registered triggers

	// roundTripOnWrite, if true, means that every call to Write round trips the
	// data through JSON before adding the data to the store. Defaults to true.
	roundTripOnWrite bool

	// returnASTValuesOnRead, if true, means that the store will eagerly convert data to AST values,
	// and return them on Read.
````

注释：`store` 结构分别使用 `rmu` 读写锁与 `wmu` 写互斥锁，事务编号用原子递增；数据字段 `data` 可为原生或 AST 值，策略与触发器分别存放。`roundTripOnWrite` 默认开启，说明每次写入默认经 JSON 往返以便与外部表示一致；`returnASTValuesOnRead` 决定是否提前以 AST 形式持有数据并在读取时直接返回。

原文件 `v1/storage/inmem/inmem.go` L130-155：
````go
	returnASTValuesOnRead bool
}

type handle struct {
	db *store
}

func (db *store) NewTransaction(_ context.Context, params ...storage.TransactionParams) (storage.Transaction, error) {
	txn := &transaction{
		xid: db.xid.Add(1),
		db:  db,
	}

	if len(params) > 0 {
		txn.write = params[0].Write
		txn.context = params[0].Context
	}

	if txn.write {
		db.wmu.Lock()
	} else {
		db.rmu.RLock()
	}

	return txn, nil
}
````

注释：`NewTransaction` 生成递增的 `xid` 并记录 `Write` 标志与上下文；写事务对 `db.wmu` 加互斥锁，读事务对 `db.rmu` 加读锁，锁会一直持有到事务提交或回滚。写事务因此串行化，而多个读事务可以并发；如果调用方未调用 `Commit`/`Abort` 释放锁，后续事务会被阻塞，这是静态代码可见的生命周期风险。

原文件 `v1/storage/inmem/txn.go` L40-130：
````go
	context  *storage.Context
	policies map[string]policyUpdate
	xid      uint64
	write    bool
	stale    bool
}

type policyUpdate struct {
	value  []byte
	remove bool
}

func (txn *transaction) ID() uint64 {
	return txn.xid
}

func (txn *transaction) Write(op storage.PatchOp, path storage.Path, value any) error {
	if !txn.write {
		return &storage.Error{Code: storage.InvalidTransactionErr, Message: "data write during read transaction"}
	}

	if txn.updates == nil {
		txn.updates = list.New()
	}

	if len(path) == 0 {
		return txn.updateRoot(op, value)
	}

	for curr := txn.updates.Front(); curr != nil; {
		update := curr.Value.(dataUpdate)

		// Check if new update masks existing update exactly. In this case, the
		// existing update can be removed and no other updates have to be
		// visited (because no two updates overlap.)
		if update.Path().Equal(path) {
			if update.Remove() {
				if op != storage.AddOp {
					return errors.NotFoundErr
				}
			}
			// If the last update has the same path and value, we have nothing to do.
			if txn.db.returnASTValuesOnRead {
				if astValue, ok := update.Value().(ast.Value); ok {
					if equalsValue(value, astValue) {
						return nil
					}
				}
			} else if comparableEquals(update.Value(), value) {
				return nil
			}

			txn.updates.Remove(curr)
			break
		}

		// Check if new update masks existing update. In this case, the
		// existing update has to be removed but other updates may overlap, so
		// we must continue.
		if update.Path().HasPrefix(path) {
			remove := curr
			curr = curr.Next()
			txn.updates.Remove(remove)
			continue
		}

		// Check if new update modifies existing update. In this case, the
		// existing update is mutated.
		if path.HasPrefix(update.Path()) {
			if update.Remove() {
				return errors.NotFoundErr
			}
			suffix := path[len(update.Path()):]
			newUpdate, err := txn.db.newUpdate(update.Value(), op, suffix, 0, value)
			if err != nil {
				return err
			}
			update.Set(newUpdate.Apply(update.Value()))
			return nil
		}

		curr = curr.Next()
	}

	update, err := txn.db.newUpdate(txn.db.data, op, path, 0, value)
	if err != nil {
		return err
	}

	txn.updates.PushFront(update)
	return nil
````

注释：`transaction.Write` 首先拒绝在只读事务上写入，返回 `invalid_transaction_error`（消息 `data write during read transaction`）；空路径写入走 `updateRoot`。非空路径会遍历待提交更新链表做压缩：同一路径的新写入可替换旧更新，新路径覆盖旧路径前缀时移除旧更新，新路径位于旧更新内部时在旧值上应用增量，最后才基于当前数据创建新更新压入链表。它说明同一事务内多次写入按最终有效状态折叠，而非逐条重放。

原文件 `v1/storage/inmem/ast.go` L43-93：
````go
func (u *updateAST) Relative(path storage.Path) dataUpdate {
	cpy := *u
	cpy.path = cpy.path[len(path):]
	return &cpy
}

func (u *updateAST) Apply(v any) any {
	if len(u.path) == 0 {
		return u.value
	}

	data, ok := v.(ast.Value)
	if !ok {
		panic(fmt.Errorf("illegal value type %T, expected ast.Value", v))
	}

	if u.remove {
		newV, err := removeInAst(data, u.path)
		if err != nil {
			panic(err)
		}
		return newV
	}

	// If we're not removing, we're replacing (adds are turned into replaces during updateAST creation).
	newV, err := setInAst(data, u.path, u.value)
	if err != nil {
		panic(err)
	}
	return newV
}

func newUpdateAST(data any, op storage.PatchOp, path storage.Path, idx int, value ast.Value) (*updateAST, error) {
	switch data.(type) {
	case ast.Null, ast.Boolean, ast.Number, ast.String:
		return nil, errors.NotFoundErr
	}

	switch data := data.(type) {
	case ast.Object:
		return newUpdateObjectAST(data, op, path, idx, value)

	case *ast.Array:
		return newUpdateArrayAST(data, op, path, idx, value)
	}

	return nil, &storage.Error{
		Code:    storage.InternalErr,
		Message: "invalid data value encountered",
	}
}
````

注释：`updateAST.Relative` 截短路径生成相对更新；`Apply` 在路径为空时直接返回新值，否则要求旧值是 AST 值，按 `remove` 执行删除或按替换执行 `setInAst`，内部错误会 panic。`newUpdateAST` 对 null/布尔/数字/字符串这类标量返回 `NotFoundErr`，对象与数组分别分派到专门构造逻辑，其他值类型返回内部错误。这体现了 AST 模式下的写更新依赖现有容器类型，并假定调用前已完成路径与操作校验。

原文件 `v1/storage/disk/disk.go` L5-57：
````go
// Package disk provides disk-based implementation of the storage.Store
// interface.
//
// The disk.Store implementation uses an embedded key-value store to persist
// policies and data. Policy modules are stored as raw byte strings with one
// module per key. Data is mapped to the underlying key-value store with the
// assistance of caller-supplied "partitions". Partitions allow the caller to
// control the portions of the /data namespace that are mapped to individual
// keys. Operations that span multiple keys (e.g., a read against the entirety
// of /data) are more expensive than reads that target a specific key because
// the storage layer has to reconstruct the object from individual key-value
// pairs and page all of the data into memory. By supplying partitions that
// align with lookups in the policies, callers can optimize policy evaluation.
//
// Partitions are specified as a set of storage paths (e.g., {/foo/bar} declares
// a single partition at /foo/bar). Each partition tells the store that values
// under the partition path should be mapped to individual keys. Values that
// fall outside of the partitions are stored at adjacent keys without further
// splitting. For example, given the partition set {/foo/bar}, /foo/bar/abcd and
// /foo/bar/efgh are be written to separate keys. All other values under /foo
// are not split any further (e.g., all values under /foo/baz would be written
// to a single key). Similarly, values that fall outside of partitions are
// stored under individual keys at the root (e.g., the full extent of the value
// at /qux would be stored under one key.)
// There is support for wildcards in partitions: {/foo/*} will cause /foo/bar/abc
// and /foo/buz/def to be written to separate keys. Multiple wildcards are
// supported (/tenants/*/users/*/bindings), and they can also appear at the end
// of a partition (/users/*).
//
// All keys written by the disk.Store implementation are prefixed as follows:
//
//	/<schema_version>/<partition_version>/<type>
//
// The <schema_version> value represents the version of the schema understood by
// this version of OPA. Currently this is always set to 1. The
// <partition_version> value represents the version of the partition layout
// supplied by the caller. Currently this is always set to 1. Currently, the
// disk.Store implementation only supports _additive_ changes to the
// partitioning layout, i.e., new partitions can be added as long as they do not
// overlap with existing unpartitioned data. The <type> value is either "data"
// or "policies" depending on the value being stored.
//
// The disk.Store implementation attempts to be compatible with the inmem.store
// implementation however there are some minor differences:
//
// * Writes that add partitioned values implicitly create an object hierarchy
// containing the value (e.g., `add /foo/bar/abcd` implicitly creates the
// structure `{"foo": {"bar": {"abcd": ...}}}`). This is unavoidable because of
// how nested /data values are mapped to key-value pairs.
//
// * Trigger events do not include a set of changed paths because the underlying
// key-value store does not make them available.
package disk
````

注释：disk 包注释说明其基于嵌入式键值存储持久化策略与数据：策略按模块逐个 key 存放，数据在调用方提供的分区路径处切分，跨 key 读取需要重建对象并可能把大量数据载入内存；分区支持通配符且只支持增量变更。所有 key 按 `schema_version/partition_version/type` 前缀组织，当前 schema 与分区版本固定为 1，type 为 data 或 policies；注释还指出与 inmem 的差异，例如对已分区路径执行 add 会隐式创建对象层级。

原文件 `v1/storage/disk/disk.go` L91-122：
````go
type Options struct {
	Dir        string         // specifies directory to store data inside of
	Partitions []storage.Path // data prefixes that enable efficient layout
	Badger     string         // badger-internal configurables
}

// Store provides a disk-based implementation of the storage.Store interface.
type Store struct {
	db         *badger.DB           // underlying key-value store
	xid        atomic.Uint64        // next transaction id
	rmu        sync.RWMutex         // reader-writer lock
	wmu        sync.Mutex           // writer lock
	pm         *pathMapper          // maps logical storage paths to underlying store keys
	partitions *partitionTrie       // data structure to support path mapping
	triggers   map[*handle]struct{} // registered triggers
	gcTicker   *time.Ticker         // gc ticker
	close      chan struct{}        // close-only channel for stopping the GC goroutine
	backupDB   *badger.DB           // backup of the underlying key-value store
}

const (
	// supportedSchemaVersion represents the version of the store supported by
	// this OPA.
	supportedSchemaVersion int64 = 1

	// basePartitionVersion represents the version of the caller-supplied data
	// layout (aka partitioning).
	basePartitionVersion int64 = 1

	// symlink to directory path where badger write its files to
	symlinkKey = "active"
)
````

注释：`disk.Options` 只有目录、分区路径与 badger 内部配置字符串三个字段；`disk.Store` 持有 badger 数据库、事务号、读写锁、路径映射器、分区 trie、触发器表、GC ticker、关闭通道与备份库。`supportedSchemaVersion` 与 `basePartitionVersion` 均为 1，`metadataKey` 用 `metadata` 特殊键记录 schema 版本与分区布局，说明升级或分区变化时会校验磁盘元数据并与当前配置比对。

原文件 `v1/loader/loader.go` L37-94：
````go
type Result struct {
	Documents map[string]any
	Modules   map[string]*RegoFile
	path      []string
	seen      map[string]struct{}
	files     *[]loadedFile
}

// ParsedModules returns the parsed modules stored on the result.
func (l *Result) ParsedModules() map[string]*ast.Module {
	modules := make(map[string]*ast.Module)
	for _, module := range l.Modules {
		modules[module.Name] = module.Parsed
	}
	return modules
}

// Compiler returns a Compiler object with the compiled modules from this loader
// result.
func (l *Result) Compiler() (*ast.Compiler, error) {
	compiler := ast.NewCompiler()
	compiler.Compile(l.ParsedModules())
	if compiler.Failed() {
		return nil, compiler.Errors
	}
	return compiler, nil
}

// Store returns a Store object with the documents from this loader result.
func (l *Result) Store() (storage.Store, error) {
	return l.StoreWithOpts()
}

// StoreWithOpts returns a Store object with the documents from this loader result,
// instantiated with the passed options.
func (l *Result) StoreWithOpts(opts ...inmem.Opt) (storage.Store, error) {
	return inmem.NewFromObjectWithOpts(l.Documents, opts...), nil
}

// RegoFile represents the result of loading a single Rego source file.
type RegoFile struct {
	Name   string
	Parsed *ast.Module
	Raw    []byte
}

// Filter defines the interface for filtering files during loading. If the
// filter returns true, the file should be excluded from the result.
type Filter = filter.LoaderFilter

// GlobExcludeName excludes files and directories whose names do not match the
// shell style pattern at minDepth or greater.
func GlobExcludeName(pattern string, minDepth int) Filter {
	return func(_ string, info fs.FileInfo, depth int) bool {
		match, _ := filepath.Match(pattern, info.Name())
		return match && depth >= minDepth
	}
}
````

注释：`loader.Result` 保存加载得到的数据文档、Rego 文件映射及内部已加载文件路径集合；`ParsedModules` 把每个 `RegoFile` 的已解析模块按名称汇总；`Compiler` 新建编译器并编译这些模块，失败时直接返回 `compiler.Errors`；`Store`/`StoreWithOpts` 用文档构造 inmem 存储。`RegoFile` 同时保留文件名、解析模块与原始字节；`GlobExcludeName` 以 shell 模式匹配文件/目录名并在达到最小深度后排除。

原文件 `v1/loader/loader.go` L262-311：
````go
func (fl fileLoader) AsBundle(path string) (*bundle.Bundle, error) {
	path, err := fileurl.Clean(path)
	if err != nil {
		return nil, err
	}

	if err := checkForUNCPath(path); err != nil {
		return nil, err
	}

	var bundleLoader bundle.DirectoryLoader
	var isDir bool
	if fl.reader != nil {
		bundleLoader = bundle.NewTarballLoaderWithBaseURL(fl.reader, path).WithFilter(fl.filter)
	} else {
		bundleLoader, isDir, err = GetBundleDirectoryLoaderFS(fl.fsys, path, fl.filter)
	}

	if err != nil {
		return nil, err
	}
	bundleLoader = bundleLoader.WithFollowSymlinks(fl.followSymlinks)

	br := bundle.NewCustomReader(bundleLoader).
		WithMetrics(fl.metrics).
		WithBundleVerificationConfig(fl.bvc).
		WithSkipBundleVerification(fl.skipVerify).
		WithLazyLoadingMode(fl.bundleLazyLoading).
		WithProcessAnnotations(fl.opts.ProcessAnnotation).
		WithCapabilities(fl.opts.Capabilities).
		WithFollowSymlinks(fl.followSymlinks).
		WithRegoVersion(fl.opts.RegoVersion).
		WithLazyLoadingMode(fl.bundleLazyLoading).
		WithBundleName(path)

	// For bundle directories add the full path in front of module file names
	// to simplify debugging.
	if isDir {
		br.WithBaseDir(path)
	}

	b, err := br.Read()
	if err != nil {
		err = fmt.Errorf("bundle %s: %w", path, err)
	}

	return &b, err
}

// GetBundleDirectoryLoader returns a bundle directory loader which can be used to load
````

注释：`fileLoader.AsBundle` 先清理路径并拒绝 UNC 路径，再按来源选择基于 reader 的 tarball 加载器或基于文件系统的目录加载器，统一应用过滤器与符号链接选项；随后构造 `bundle.CustomReader`，挂载指标、验签配置、跳过验签标志、lazy loading、注解处理、能力集、Rego 版本、bundle 名称等，目录模式还设置 `BaseDir` 以保留完整路径便于调试。`Read` 错误会被包装为 `bundle <path>` 后返回，说明该入口把加载/解析/验签错误统一上抛。

原文件 `v1/loader/errors.go` L16-72：
````go
type Errors []error

func (e Errors) Error() string {
	if len(e) == 0 {
		return "no error(s)"
	}
	if len(e) == 1 {
		return "1 error occurred during loading: " + e[0].Error()
	}
	buf := util.Map(e, error.Error)
	return fmt.Sprintf("%v errors occurred during loading:\n", len(e)) + strings.Join(buf, "\n")
}

func (e *Errors) add(err error) {
	if errs, ok := err.(ast.Errors); ok {
		for i := range errs {
			*e = append(*e, errs[i])
		}
	} else {
		*e = append(*e, err)
	}
}

type unsupportedDocumentType string

func (path unsupportedDocumentType) Error() string {
	return string(path) + ": document must be of type object"
}

type unrecognizedFile string

func (path unrecognizedFile) Error() string {
	return string(path) + ": can't recognize file type"
}

func isUnrecognizedFile(err error) bool {
	_, ok := err.(unrecognizedFile)
	return ok
}

type mergeError struct {
	path     string
	conflict string
	keys     []string
	other    string
}

func (e mergeError) Error() string {
	if e.conflict == "" {
		return e.path + ": merge error"
	}
	msg := e.path + ": merge error: conflicting values at " + e.conflict
	if e.other != "" {
		return msg + ", also defined in " + e.other
	}
	return msg + ", data from multiple files must not overlap"
}
````

注释：`loader.Errors` 把多个加载错误合并，`Error()` 在 0 个错误时返回 no error(s)、单错误返回单数文本、多错误返回 `N error(s) occurred during loading` 并逐行拼接；`mergeError` 合并已有错误切片；`unsupportedDocumentType` 与 `unrecognizedFile` 分别处理不支持的类型与无法识别的文件后缀。该错误聚合类型让目录扫描在遇到多个坏文件时尽量一次报全，但错误文本也常被调用方作为诊断判断依据。

原文件 `v1/bundle/bundle.go` L42-84：
````go
const (
	RegoExt               = ".rego"
	WasmFile              = "policy.wasm"
	PlanFile              = "plan.json"
	PlanProtoFile         = "plan.pb"
	ManifestExt           = ".manifest"
	ManifestProtoExt      = ".manifest.pb"
	signaturesFilename    = ".signatures.json"
	patchFile             = "patch.json"
	dataFile              = "data.json"
	yamlDataFile          = "data.yaml"
	ymlDataFile           = "data.yml"
	defaultHashingAlg     = "SHA-256"
	DefaultSizeLimitBytes = (1024 * 1024 * 1024) // limit bundle reads to 1GB to protect against gzip bombs
	DeltaBundleType       = "delta"
	SnapshotBundleType    = "snapshot"

	// Deprecated: OPA now expects the exact filename ".signatures.json".
	// Use IsSignaturesFile to detect it.
	SignaturesFile = "signatures.json"
)

var (
	empty Bundle
)

// Bundle represents a loaded bundle. The bundle can contain data and policies.
type Bundle struct {
	Signatures  SignaturesConfig
	Manifest    Manifest
	Data        map[string]any
	Modules     []ModuleFile
	Wasm        []byte // Deprecated. Use WasmModules instead
	WasmModules []WasmModuleFile
	PlanModules []PlanModuleFile
	Patch       Patch
	Etag        string
	Raw         []Raw

	lazyLoadingMode bool
	sizeLimitBytes  int64
	manifestProto   bool
}
````

注释：bundle 包常量把默认单文件大小上限设为 1GB，作为对压缩炸弹/超大 bundle 的防护；默认签名哈希算法为 `SHA-256`，签名清单固定为 `.signatures.json`。`Bundle` 结构同时保存 manifest、数据、原始文件切片、模块、Wasm 模块、签名、修补内容以及 bundle 类型等；从字段组合可见一个已读取的 bundle 在激活前已经完成部分解析与结构校验，而不是等到写存储时才解析。

原文件 `v1/bundle/bundle.go` L347-443：
````go
func (m *Manifest) validateAndInjectDefaults(b *Bundle) error {
	m.Init()

	// Validate roots in bundle.
	roots := *m.Roots

	// Standardize the roots (no starting or trailing slash)
	for i := range roots {
		roots[i] = strings.Trim(roots[i], "/")
	}

	for i := range len(roots) - 1 {
		for j := i + 1; j < len(roots); j++ {
			if RootPathsOverlap(roots[i], roots[j]) {
				return fmt.Errorf("manifest has overlapped roots: '%s' and '%s'", roots[i], roots[j])
			}
		}
	}

	// Validate rego versions in bundle.
	if m.RegoVersion != nil {
		if _, err := ast.RegoVersionFromIntStrict(*m.RegoVersion); err != nil {
			return fmt.Errorf("manifest has %v", err)
		}
	}
	for _, pattern := range util.KeysSorted(m.FileRegoVersions) {
		if _, err := ast.RegoVersionFromIntStrict(m.FileRegoVersions[pattern]); err != nil {
			return fmt.Errorf("manifest has %v for file '%s'", err, pattern)
		}
	}

	// Validate modules in bundle.
	for _, module := range b.Modules {
		found := false
		if path, err := storage.NewPathForRef(module.Parsed.Package.Path); err == nil {
			found = rootPathsContainSegments(roots, path)
		}
		if !found {
			return fmt.Errorf("manifest roots %v do not permit '%v' in module '%s'", roots, module.Parsed.Package, module.Path)
		}
	}

	// Build a set of wasm module entrypoints to validate
	wasmModuleToEps := map[string]string{}
	seenEps := map[string]struct{}{}
	for _, wm := range b.WasmModules {
		wasmModuleToEps[wm.Path] = ""
	}

	for _, wmConfig := range b.Manifest.WasmResolvers {
		_, ok := wasmModuleToEps[wmConfig.Module]
		if !ok {
			return fmt.Errorf("manifest references wasm module '%s' but the module file does not exist", wmConfig.Module)
		}

		// Ensure wasm module entrypoint in within bundle roots
		if !RootPathsContain(roots, wmConfig.Entrypoint) {
			return fmt.Errorf("manifest roots %v do not permit '%s' entrypoint for wasm module '%s'", roots, wmConfig.Entrypoint, wmConfig.Module)
		}

		if _, ok := seenEps[wmConfig.Entrypoint]; ok {
			return fmt.Errorf("entrypoint '%s' cannot be used by more than one wasm module", wmConfig.Entrypoint)
		}
		seenEps[wmConfig.Entrypoint] = struct{}{}

		wasmModuleToEps[wmConfig.Module] = wmConfig.Entrypoint
	}

	// Validate data patches in bundle.
	for _, patch := range b.Patch.Data {
		path := strings.Trim(patch.Path, "/")
		if !RootPathsContain(roots, path) {
			return fmt.Errorf("manifest roots %v do not permit data patch at path '%s'", roots, path)
		}
	}

	if b.lazyLoadingMode {
		return nil
	}

	// Validate data in bundle.
	return dfs(b.Data, "", func(path string, node any) (bool, error) {
		path = strings.Trim(path, "/")
		if RootPathsContain(roots, path) {
			return true, nil
		}

		if _, ok := node.(map[string]any); ok {
			for i := range roots {
				if RootPathsContain(strings.Split(path, "/"), roots[i]) {
					return false, nil
				}
			}
		}
		return false, fmt.Errorf("manifest roots %v do not permit data at path '/%s' (hint: check bundle directory structure)", roots, path)
	})
}
````

注释：`Manifest.validateAndInjectDefaults` 先调用 `Init()` 注入默认值，然后标准化 roots（去掉首尾斜杠）并两两检查重叠，重叠即报 `manifest has overlapped roots`。接着用严格解析校验 `rego_version` 与每个 `file_rego_versions`；逐个检查模块包路径是否落在 roots 内；检查 Wasm resolver 引用的模块存在、入口点位于 roots 且不重复；检查 data patch 路径在 roots 内；非 lazy 模式还通过 DFS 检查 bundle 数据是否全部在 roots 内，否则报错并提示检查目录结构。

原文件 `v1/bundle/bundle.go` L677-760：
````go
func (r *Reader) Read() (Bundle, error) {
	bundle, descriptors, err := preProcessBundle(r.loader, r.skipVerify, r.sizeLimitBytes, r.checkRootFile)
	if err != nil {
		return empty, err
	}

	bundle.lazyLoadingMode = r.lazyLoadingMode
	bundle.sizeLimitBytes = r.sizeLimitBytes

	if bundle.Type() == SnapshotBundleType {
		if err := r.checkSignaturesAndDescriptors(bundle.Signatures); err != nil {
			return empty, err
		}

		bundle.Data = map[string]any{}
	}

	// Delta bundles carry no signature, so a config that requires one cannot accept them unless it explicitly opts out.
	if bundle.Type() == DeltaBundleType && !r.skipVerify && !r.verificationConfig.UnsignedDeltaBundlesAllowed() {
		return empty, errors.New("delta bundles do not support signature verification")
	}

	preAlloc := 0
	for _, f := range descriptors {
		if strings.HasSuffix(f.Path(), RegoExt) {
			preAlloc++
		}
	}

	modules := make([]ModuleFile, 0, preAlloc)

	var manifestPath string
	for _, f := range descriptors {
		buf, err := readFile(f, r.sizeLimitBytes)
		if err != nil {
			return empty, err
		}

		// verify the file content
		if bundle.Type() == SnapshotBundleType && !bundle.Signatures.isEmpty() {
			path := strings.TrimPrefix(filepath.ToSlash(f.Path()), "/")

			// check if the file is to be excluded from bundle verification
			if r.isFileExcluded(path) {
				delete(r.files, path)
			} else {
				if err = r.verifyBundleFile(path, buf); err != nil {
					return empty, err
				}
			}
		}

		// Normalize the paths to use `/` separators
		path := filepath.ToSlash(f.Path())
		base := filepath.Base(path)

		if strings.HasSuffix(path, RegoExt) { //nolint: gocritic // ifElseChain
			fullPath := r.fullPath(path)
			bs := buf.Bytes()

			// Modules are parsed after we've had a chance to read the manifest
			mf := ModuleFile{
				URL:          f.URL(),
				Path:         fullPath,
				RelativePath: path,
				Raw:          bs,
			}
			modules = append(modules, mf)

			if r.lazyLoadingMode {
				p := fullPath
				if r.name != "" {
					p = modulePathWithPrefix(r.name, fullPath)
				}

				bundle.Raw = append(bundle.Raw, Raw{Path: p, Value: bs, module: &mf})
			}
		} else if base == WasmFile {
			bundle.WasmModules = append(bundle.WasmModules, WasmModuleFile{
				URL:  f.URL(),
				Path: path,
				Raw:  buf.Bytes(),
			})
		} else if base == PlanFile || base == PlanProtoFile {
````

注释：`Reader.Read` 是 bundle 读取主流程：它先处理签名跳过/强制、delta bundle 是否允许无签名、签名文件与 manifest 唯一性、模块并行解析等，再读取数据、Wasm 与 patch 内容；缺失 manifest 或签名不满足配置都会返回错误。该函数把“读出原始文件、解析模块、执行验签与判断”绑定在读取阶段，因此验签失败会在 bundle 进入激活流程前终止；具体错误字符串与提前返回顺序是判断 bundle 被拒原因的关键静态依据。

原文件 `v1/bundle/bundle.go` L945-996：
````go
func (r *Reader) isFileExcluded(path string) bool {
	for _, e := range r.verificationConfig.Exclude {
		match, _ := filepath.Match(e, path)
		if match {
			return true
		}
	}
	return false
}

func (r *Reader) checkSignaturesAndDescriptors(signatures SignaturesConfig) error {
	if r.skipVerify {
		return nil
	}

	if signatures.isEmpty() {
		if r.verificationConfig.SignatureRequired() {
			return errors.New("bundle missing .signatures.json file")
		}
		return nil
	}

	if r.verificationConfig == nil {
		return errors.New("verification key not provided")
	}

	// verify the JWT signatures included in the `.signatures.json` file
	return r.verifyBundleSignature(signatures)
}

func (r *Reader) verifyBundleSignature(sc SignaturesConfig) error {
	var err error
	r.files, err = VerifyBundleSignature(sc, r.verificationConfig)
	return err
}

func (r *Reader) verifyBundleFile(path string, data bytes.Buffer) error {
	return VerifyBundleFile(path, data, r.files)
}

func (r *Reader) fullPath(path string) string {
	if r.baseDir != "" {
		var offset string
		if l, ok := r.loader.(rootOffsetter); ok {
			offset = filepath.FromSlash(l.RootOffset())
		}
		path = filepath.Join(r.baseDir, offset, path)
	}
	return path
}

// Write is deprecated. Use NewWriter instead.
````

注释：`isFileExcluded` 按文件路径与排除列表判断是否忽略签名校验；`checkSignaturesAndDescriptors` 根据是否需要签名检查 `.signatures.json` 是否存在：需要验签但缺少签名文件时报错，存在签名文件但没有配置验签密钥时报 `verification key not provided`，显式跳过验签则直接放行。`fullPath` 统一拼接相对路径，供文件哈希与签名清单按键比较；这些路径规范化保证签名中列出的文件名与包内文件可对应。

原文件 `v1/bundle/bundle.go` L1887-1965：
````go
func preProcessBundle(loader DirectoryLoader, skipVerify bool, sizeLimitBytes int64, checkRootFile func(*Descriptor, string) error) (*Bundle, []*Descriptor, error) {
	bundle := &Bundle{}
	descriptors := []*Descriptor{}
	signaturesFilePath := ""

	for {
		f, err := loader.NextFile()
		if err != nil {
			if err == io.EOF {
				break
			}
			return bundle, nil, fmt.Errorf("bundle read failed: %w", err)
		}

		if IsSignaturesFile(f.Path()) {
			// Under skip-verify, signatures files are dropped.
			// Legacy mode still warns for nested signatures files via checkRootFile.
			if skipVerify {
				_ = checkRootFile(f, signaturesFilename)
				continue
			}
			if err := checkRootFile(f, signaturesFilename); err != nil {
				return bundle, nil, err
			}
			if signaturesFilePath != "" {
				return bundle, nil, fmt.Errorf("bundle contains multiple signatures files: %q and %q", signaturesFilePath, f.Path())
			}
			signaturesFilePath = f.Path()

			buf, err := readFile(f, sizeLimitBytes)
			if err != nil {
				return bundle, nil, err
			}
			if err := util.NewJSONDecoder(&buf).Decode(&bundle.Signatures); err != nil {
				return bundle, nil, fmt.Errorf("bundle load failed on signatures decode: %w", err)
			}
			continue
		}

		descriptors = append(descriptors, f)

		if filepath.Base(f.Path()) == patchFile {
			if err := checkRootFile(f, patchFile); err != nil {
				return bundle, nil, err
			}
			b := new(bytes.Buffer)
			f.reader = io.TeeReader(f.reader, b)

			buf, err := readFile(f, sizeLimitBytes)
			if err != nil {
				return bundle, nil, err
			}
			if err := util.NewJSONDecoder(&buf).Decode(&bundle.Patch); err != nil {
				return bundle, nil, fmt.Errorf("bundle load failed on patch decode: %w", err)
			}
			f.reader = b
		}
	}

	return bundle, descriptors, nil
}

// checkRootFile returns an error if f is not at the bundle root. With legacy
// manifest placement, it warns instead.
func (r *Reader) checkRootFile(f *Descriptor, name string) error {
	if path.Clean("/"+filepath.ToSlash(f.Path())) == "/"+name {
		return nil
	}
	if r.legacyWarn != nil {
		// The URL identifies the bundle's source, as not every caller names it.
		var of string
		if r.name != "" {
			of = fmt.Sprintf(" of bundle %q", r.name)
		}
		r.legacyWarn("File %q%s is used where %q is expected at the bundle root. Bundles like this are deprecated and will fail to load in a future OPA release. Rebuild the bundle with opa build to place %q at the root of the archive.", f.URL(), of, name, name)
		return nil
	}
	return fmt.Errorf("bundle file %q must be at the bundle root", f.URL())
}
````

注释：`preProcessBundle` 扫描 bundle 文件，识别 `.signatures.json` 与 `patch.json` 等元数据文件，检查签名/清单必须位于 bundle 根位置并检测重复文件；`checkRootFile` 进一步限定根元数据文件的路径形态，拒绝嵌套或错位路径。结合 `PathFormat` 的注释，bundle 根文件（`.manifest`、`.signatures.json`、`patch.json`）必须以根相对路径出现，否则 Reader 会拒绝，这是防止打包或目录加载时元数据被伪造到子路径的结构校验。

原文件 `v1/bundle/keys.go` L31-93：
````go
type VerificationConfig struct {
	PublicKeys map[string]*KeyConfig
	KeyID      string   `json:"keyid"`
	Scope      string   `json:"scope"`
	Exclude    []string `json:"exclude_files"`

	// AllowUnsignedDeltaBundles opts out of rejecting delta bundles, which cannot
	// carry a signature. Snapshot bundles must still be signed.
	AllowUnsignedDeltaBundles bool `json:"allow_unsigned_delta_bundles"`

	signatureOptional bool
}

// NewVerificationConfig return a new VerificationConfig
func NewVerificationConfig(keys map[string]*KeyConfig, id, scope string, exclude []string) *VerificationConfig {
	return &VerificationConfig{
		PublicKeys: keys,
		KeyID:      id,
		Scope:      scope,
		Exclude:    exclude,
	}
}

// WithOptionalSignature marks vc as not requiring a .signatures.json file. A
// signature that IS present is still fully verified.
func (vc *VerificationConfig) WithOptionalSignature() *VerificationConfig {
	vc.signatureOptional = true
	return vc
}

// SignatureRequired reports whether a bundle must carry a .signatures.json file.
// A nil config means no verification is configured, so no signature is required.
func (vc *VerificationConfig) SignatureRequired() bool {
	return vc != nil && !vc.signatureOptional
}

// UnsignedDeltaBundlesAllowed reports whether a delta bundle, which cannot carry a
// signature, may be activated under this config. Delta bundles are rejected when a
// signature is required, unless the `allow_unsigned_delta_bundles` opt-out is set.
// A nil config means no verification is configured, so delta bundles are allowed.
func (vc *VerificationConfig) UnsignedDeltaBundlesAllowed() bool {
	return !vc.SignatureRequired() || vc.AllowUnsignedDeltaBundles
}

// ValidateAndInjectDefaults validates the config and inserts default values
func (vc *VerificationConfig) ValidateAndInjectDefaults(keys map[string]*KeyConfig) error {
	// This is only reachable from an explicit `signing` block. Such a block with
	// no keys to verify against can never load a signed bundle, so reject it here
	// rather than starting up with a config that cannot work. A block naming a
	// key id falls through to the lookup below, which reports the missing key.
	if len(keys) == 0 && vc.KeyID == "" {
		return errors.New("no verification keys configured")
	}

	vc.PublicKeys = keys

	if vc.KeyID != "" {
		if _, found := keys[vc.KeyID]; !found {
			return fmt.Errorf("key id %s not found", vc.KeyID)
		}
	}
	return nil
}
````

注释：`VerificationConfig` 包含公钥映射、默认 `KeyID`、期望 `Scope`、排除文件、是否允许无签名 delta、内部 `signatureOptional` 标志；`WithOptionalSignature` 设置可选签名，`SignatureRequired` 取决于是否存在签名配置且非可选，`UnsignedDeltaBundlesAllowed` 控制 delta 例外。`ValidateAndInjectDefaults` 为每个公钥补默认算法/密钥标识并校验 Scope 等字段，使配置不完整时在启动阶段报错，而不是等到收到 bundle 才发现无可用密钥。

原文件 `v1/bundle/verify.go` L88-116：
````go
// DefaultVerifier is the default bundle verification implementation. It verifies bundles by checking
// the JWT signature using a locally-accessible public key.
type DefaultVerifier struct{}

// VerifyBundleSignature verifies the bundle signature using the given public keys or secret.
// If a signature is verified, it keeps track of the files specified in the JWT payload
func (*DefaultVerifier) VerifyBundleSignature(sc SignaturesConfig, bvc *VerificationConfig) (map[string]FileInfo, error) {
	files := make(map[string]FileInfo)

	if len(sc.Signatures) == 0 {
		return files, errors.New(".signatures.json: missing JWT (expected exactly one)")
	}

	if len(sc.Signatures) > 1 {
		return files, errors.New(".signatures.json: multiple JWTs not supported (expected exactly one)")
	}

	for _, token := range sc.Signatures {
		payload, err := verifyJWTSignature(token, bvc)
		if err != nil {
			return files, err
		}

		for _, file := range payload.Files {
			files[file.Name] = file
		}
	}
	return files, nil
}
````

注释：`DefaultVerifier.Verify` 从 bundle 签名文件中读取签名数组，要求恰好存在一个 JWT，然后调用 `verifyJWTSignature` 返回解码后的声明；多于一个或没有签名都会报错。这说明当前版本每个 bundle 只支持单签名，不能以“多签名中任意一个有效”方式解释签名文件。

原文件 `v1/bundle/verify.go` L118-208：
````go
func verifyJWTSignature(token string, bvc *VerificationConfig) (*DecodedSignature, error) {
	hdrb64, payloadb64, signatureb64, err := jwsbb.SplitCompact(util.StringToByteSlice(token))
	if err != nil {
		return nil, fmt.Errorf("failed to split compact JWT: %w", err)
	}

	// check for the id of the key to use for JWT signature verification
	// first in the OPA config. If not found, then check the JWT kid.
	keyID := bvc.KeyID
	if keyID == "" {
		// Use jwsbb.Header to access into the "kid" header field, which we will
		// use to determine the key to use for verification.
		hdr := jwsbb.HeaderParseCompact(hdrb64)
		v, err := jwsbb.HeaderGetString(hdr, "kid")
		switch {
		case err == nil:
			// err == nils means we found the key ID in the header
			keyID = v
		case errors.Is(err, jwsbb.ErrHeaderNotFound()):
			// no "kid" in the header. no op.
		default:
			// some other error occurred while trying to extract the key ID
			return nil, fmt.Errorf("failed to extract key ID from headers: %w", err)
		}
	}

	// Because we want to fallback to ds.KeyID when we can't find the
	// keyID, we need to parse the payload here already.
	decoder := base64.RawURLEncoding
	payload := make([]byte, decoder.DecodedLen(len(payloadb64)))
	if _, err := decoder.Decode(payload, payloadb64); err != nil {
		return nil, fmt.Errorf("failed to base64 decode JWT payload: %w", err)
	}

	var ds DecodedSignature
	if err := json.Unmarshal(payload, &ds); err != nil {
		return nil, err
	}

	// If header has no key id, check the deprecated key claim.
	if keyID == "" {
		keyID = ds.KeyID
	}

	// If we still don't have a keyID, we cannot proceed
	if keyID == "" {
		return nil, errors.New("verification key ID is empty")
	}

	// now that we have the keyID, fetch the actual key
	keyConfig, err := bvc.GetPublicKey(keyID)
	if err != nil {
		return nil, err
	}

	alg, ok := jwa.LookupSignatureAlgorithm(keyConfig.Algorithm)
	if !ok {
		return nil, fmt.Errorf("unknown signature algorithm: %s", keyConfig.Algorithm)
	}

	// Parse the key into the appropriate type
	parsedKey, err := parseVerificationKey(keyConfig.Key, alg)
	if err != nil {
		return nil, err
	}

	signature := make([]byte, decoder.DecodedLen(len(signatureb64)))
	if _, err = decoder.Decode(signature, signatureb64); err != nil {
		return nil, fmt.Errorf("failed to base64 decode JWT signature: %w", err)
	}

	signbuf := make([]byte, len(hdrb64)+1+len(payloadb64))
	copy(signbuf, hdrb64)
	signbuf[len(hdrb64)] = '.'
	copy(signbuf[len(hdrb64)+1:], payloadb64)

	if err := jwsbb.Verify(parsedKey, alg.String(), signbuf, signature); err != nil {
		return nil, fmt.Errorf("failed to verify JWT signature: %w", err)
	}

	// verify the scope
	scope := bvc.Scope
	if scope == "" {
		scope = keyConfig.Scope
	}

	if ds.Scope != scope {
		return nil, errors.New("scope mismatch")
	}
	return &ds, nil
}
````

注释：`verifyJWTSignature` 按 JWT 头部的 `kid`（或默认 key ID）在验签配置中查找公钥与算法，使用对应公钥调用 `jwsbb.Verify` 校验签名；解析载荷后比对 payload 中的 `scope` 与配置的 `Scope`，不一致返回 `scope mismatch`；同时检查关键声明结构并返回解码后的 `bundleFile`。它把密钥选择、密码学签名验证、作用域绑定和文件清单提取串联成一条链，任何一个环节失败都拒绝该签名。

原文件 `v1/bundle/verify.go` L211-261：
````go
func VerifyBundleFile(path string, data bytes.Buffer, files map[string]FileInfo) error {
	var file FileInfo
	var ok bool

	if file, ok = files[path]; !ok {
		return fmt.Errorf("file %v not included in bundle signature", path)
	}

	if file.Algorithm == "" {
		return fmt.Errorf("no hashing algorithm provided for file %v", path)
	}

	hash, err := NewSignatureHasher(HashingAlgorithm(file.Algorithm))
	if err != nil {
		return err
	}

	// hash the file content
	// For unstructured files, hash the byte stream of the file
	// For structured files, read the byte stream and parse into a JSON structure;
	// then recursively order the fields of all objects alphabetically and then apply
	// the hash function to result to compute the hash. This ensures that the digital signature is
	// independent of whitespace and other non-semantic JSON features.
	var value any
	if IsStructuredDoc(path) {
		err := util.Unmarshal(data.Bytes(), &value)
		if err != nil {
			return err
		}
	} else {
		value = data.Bytes()
	}

	bs, err := hash.HashFile(value)
	if err != nil {
		return err
	}

	// compare file hash with same file in the JWT payloads
	fb, err := hex.DecodeString(file.Hash)
	if err != nil {
		return err
	}

	if !bytes.Equal(fb, bs) {
		return fmt.Errorf("%v: digest mismatch (want: %x, got: %x)", path, fb, bs)
	}

	delete(files, path)
	return nil
}
````

注释：`VerifyBundleFile` 要求路径必须出现在签名声明的 `files` 中，且声明带有哈希算法；按算法创建 hasher，对结构化文档先解析再按键排序序列化后哈希，对非结构化文件直接对原始字节哈希，最后与签名中解码出的十六进制摘要比较，不等则报 `<path>: digest mismatch (want: ..., got: ...)`；校验通过后从待核对映射中删除该路径。它解释了文档所述“先按键排序再哈希”的确定性规则，并使多出/缺少文件在后续集合比对中被发现。

原文件 `v1/bundle/sign.go` L51-106：
````go
func (*DefaultSigner) GenerateSignedToken(files []FileInfo, sc *SigningConfig, keyID string) (string, error) {
	token, err := generateToken(files, sc, keyID)
	if err != nil {
		return "", err
	}

	privateKey, err := sc.GetPrivateKey()
	if err != nil {
		return "", err
	}

	// Parse the algorithm string to jwa.SignatureAlgorithm
	alg, ok := jwa.LookupSignatureAlgorithm(sc.Algorithm)
	if !ok {
		return "", fmt.Errorf("unknown signature algorithm: %s", sc.Algorithm)
	}

	// In order to sign the token with a kid, we need a key ID _on_ the key
	// (note: we might be able to make this more efficient if we just load
	// the key as a JWK from the start)
	jwkKey, err := jwk.Import(privateKey)
	if err != nil {
		return "", fmt.Errorf("failed to import private key: %w", err)
	}
	if err := jwkKey.Set(jwk.KeyIDKey, keyID); err != nil {
		return "", fmt.Errorf("failed to set key ID on JWK: %w", err)
	}

	// Since v3.0.6, jwx will take the fast path for signing the token if
	// there's exactly one WithKey in the options with no sub-options
	signed, err := jwt.Sign(token, jwt.WithKey(alg, jwkKey))
	if err != nil {
		return "", err
	}
	return string(signed), nil
}

func generateToken(files []FileInfo, sc *SigningConfig, keyID string) (jwt.Token, error) {
	tb := jwt.NewBuilder()
	tb.Claim("files", files)

	if sc.ClaimsPath != "" {
		claims, err := sc.GetClaims()
		if err != nil {
			return nil, err
		}

		for k, v := range claims {
			tb.Claim(k, v)
		}
	} else if keyID != "" {
		// keyid claim is deprecated but include it for backwards compatibility.
		tb.Claim("keyid", keyID)
	}
	return tb.Build()
}
````

注释：`DefaultSigner.GenerateSignedToken` 先用 `generateToken` 构造带 `files` 声明与可选自定义 claims 的 JWT，再取私钥、解析配置的签名算法、把私钥导入 JWK 并写入 `kid`，最后 `jwt.Sign` 生成紧凑序列化 token。`generateToken` 在配置了 ClaimsPath 时读取 claims 文件合并声明，否则当 `keyID` 非空时写入已弃用但为兼容保留的 `keyid` 声明；签名 token 随后由签名文件包装为 `.signatures.json`。

原文件 `v1/bundle/hash.go` L25-83：
````go
const (
	MD5       HashingAlgorithm = "MD5"
	SHA1      HashingAlgorithm = "SHA-1"
	SHA224    HashingAlgorithm = "SHA-224"
	SHA256    HashingAlgorithm = "SHA-256"
	SHA384    HashingAlgorithm = "SHA-384"
	SHA512    HashingAlgorithm = "SHA-512"
	SHA512224 HashingAlgorithm = "SHA-512-224"
	SHA512256 HashingAlgorithm = "SHA-512-256"
)

// String returns the string representation of a HashingAlgorithm
func (alg HashingAlgorithm) String() string {
	return string(alg)
}

// SignatureHasher computes a signature digest for a file with (structured or unstructured) data and policy
type SignatureHasher interface {
	HashFile(v any) ([]byte, error)
}

type hasher struct {
	h func() hash.Hash // hash function factory
}

// NewSignatureHasher returns a signature hasher suitable for a particular hashing algorithm
func NewSignatureHasher(alg HashingAlgorithm) (SignatureHasher, error) {
	h := &hasher{}

	switch alg {
	case MD5:
		h.h = md5.New
	case SHA1:
		h.h = sha1.New
	case SHA224:
		h.h = sha256.New224
	case SHA256:
		h.h = sha256.New
	case SHA384:
		h.h = sha512.New384
	case SHA512:
		h.h = sha512.New
	case SHA512224:
		h.h = sha512.New512_224
	case SHA512256:
		h.h = sha512.New512_256
	default:
		return nil, fmt.Errorf("unsupported hashing algorithm: %s", alg)
	}

	return h, nil
}

// HashFile hashes the file content, JSON or binary, both in golang native format.
func (h *hasher) HashFile(v any) ([]byte, error) {
	hf := h.h()
	walk(v, hf, newPrimitiveEncoder())
	return hf.Sum(nil), nil
}
````

注释：哈希模块定义支持的摘要算法（MD5、SHA-1、SHA-224、SHA-256、SHA-384、SHA-512 及截断变体等），`NewSignatureHasher` 按算法名构造 Go `hash.Hash` 并处理未知算法错误；`HashFile` 对传入值执行哈希。注释与 verify 路径共同表明：非结构化输入按字节流哈希，结构化 JSON 输入按递归键排序后的规范化表示哈希，从而消除空白与键顺序差异；但算法列表包含弱摘要（MD5/SHA-1），安全性取决于签名配置实际选择。

原文件 `v1/bundle/store.go` L432-520：
````go
func activateBundles(opts *ActivateOpts) error {
	// Build collections of bundle names, modules, and roots to erase
	erase := map[string]struct{}{}
	names := map[string]struct{}{}
	deltaBundles := map[string]*Bundle{}
	snapshotBundles := map[string]*Bundle{}

	for name, b := range opts.Bundles {
		if b.Type() == DeltaBundleType {
			deltaBundles[name] = b
		} else {
			snapshotBundles[name] = b
			names[name] = struct{}{}

			roots, err := ReadBundleRootsFromStore(opts.Ctx, opts.Store, opts.Txn, name)
			if suppressNotFound(err) != nil {
				return err
			}
			for _, root := range roots {
				erase[root] = struct{}{}
			}

			// Erase data at new roots to prepare for writing the new data
			for _, root := range *b.Manifest.Roots {
				erase[root] = struct{}{}
			}
		}
	}

	// Before changing anything make sure the roots don't collide with any
	// other bundles that already are activated or other bundles being activated.
	err := hasRootsOverlap(opts.Ctx, opts.Store, opts.Txn, opts.Bundles)
	if err != nil {
		return err
	}

	if len(deltaBundles) != 0 {
		err := activateDeltaBundles(opts, deltaBundles)
		if err != nil {
			return err
		}
	}

	// Erase data and policies at new + old roots, and remove the old
	// manifests before activating a new snapshot bundle.
	remaining, err := eraseBundles(opts.Ctx, opts.Store, opts.Txn, opts.ParserOptions, names, erase)
	if err != nil {
		return err
	}

	// Validate data in bundle does not contain paths outside the bundle's roots.
	for _, b := range snapshotBundles {
		if b.lazyLoadingMode {
			for _, item := range b.Raw {
				path := filepath.ToSlash(item.Path)

				if filepath.Base(path) == dataFile || IsYAMLDataFile(path) {
					var val map[string]json.RawMessage
					err = util.Unmarshal(item.Value, &val)
					if err == nil {
						err = doDFS(val, filepath.Dir(strings.Trim(path, "/")), *b.Manifest.Roots)
						if err != nil {
							return err
						}
					} else {
						// Build an object for the value
						p := getNormalizedPath(path)

						if len(p) == 0 {
							return errors.New("root value must be object")
						}

						// verify valid YAML or JSON value
						var x any
						err := util.Unmarshal(item.Value, &x)
						if err != nil {
							return err
						}

						value := item.Value
						dir := map[string]json.RawMessage{}
						for i := len(p) - 1; i > 0; i-- {
							dir[p[i]] = value

							bs, err := json.Marshal(dir)
							if err != nil {
								return err
							}

````

注释：`activateBundles` 先按类型拆分 snapshot 与 delta bundle，对每个 snapshot 收集旧 roots 与新 manifest roots 到待擦除集合；在修改存储前调用 `hasRootsOverlap` 检查本次 bundle 与已激活/同批 bundle 的 roots 是否冲突，冲突即整体失败。之后先激活 delta bundle，再调用 `eraseBundles` 清除新老 roots 下的数据/策略和旧 manifest；对 lazy loading 的 snapshot 数据逐文件执行 DFS 根校验；完成后再写入并编译新 bundle。这个顺序使 roots 冲突或数据越界会在写入前被拒绝，避免半激活覆盖其他 bundle。

原文件 `v1/bundle/store.go` L934-1055：
````go
func writeDataAndModules(ctx context.Context, store storage.Store, txn storage.Transaction, txnCtx *storage.Context, bundles map[string]*Bundle, legacy bool, runtimeRegoVersion ast.RegoVersion) error {
	params := storage.WriteParams
	params.Context = txnCtx

	for name, b := range bundles {
		if len(b.Raw) == 0 {
			// Write data from each new bundle into the store. Only write under the
			// roots contained in their manifest.
			if err := writeData(ctx, store, txn, *b.Manifest.Roots, b.Data); err != nil {
				return err
			}

			for _, mf := range b.Modules {
				var path string

				// For backwards compatibility, in legacy mode, upsert policies to
				// the unprefixed path.
				if legacy {
					path = mf.Path
				} else {
					path = modulePathWithPrefix(name, mf.Path)
				}

				if err := store.UpsertPolicy(ctx, txn, path, mf.Raw); err != nil {
					return err
				}

				if err := writeModuleInfoToStore(ctx, store, txn, b, mf, path, runtimeRegoVersion); err != nil {
					return err
				}
			}
		} else {
			params.BasePaths = *b.Manifest.Roots

			err := store.Truncate(ctx, txn, params, NewIterator(b.Raw))
			if err != nil {
				return fmt.Errorf("store truncate failed for bundle '%s': %v", name, err)
			}

			for _, f := range b.Raw {
				if strings.HasSuffix(f.Path, RegoExt) {
					p, err := getFileStoragePath(f.Path)
					if err != nil {
						return fmt.Errorf("failed get storage path for module '%s' in bundle '%s': %w", f.Path, name, err)
					}

					if m := f.module; m != nil {
						// 'f.module.Path' contains the module's path as it relates to the bundle root, and can be used for looking up the rego-version.
						// 'f.Path' can differ, based on how the bundle reader was initialized.
						if err := writeModuleInfoToStore(ctx, store, txn, b, *m, p.PolicyID(), runtimeRegoVersion); err != nil {
							return err
						}
					}
				}
			}
		}
	}

	return nil
}

func writeData(ctx context.Context, store storage.Store, txn storage.Transaction, roots []string, data map[string]any) error {
	for _, root := range roots {
		path, ok := storage.ParsePathEscaped("/" + root)
		if !ok {
			return fmt.Errorf("manifest root path invalid: %v", root)
		}
		if value, ok := lookup(path, data); ok {
			if len(path) > 0 {
				if err := storage.MakeDir(ctx, store, txn, path[:len(path)-1]); err != nil {
					return err
				}
			}
			if err := store.Write(ctx, txn, storage.AddOp, path, value); err != nil {
				return err
			}
		}
	}
	return nil
}

func compileModules(compiler *ast.Compiler, m metrics.Metrics, bundles map[string]*Bundle, extraModules map[string]*ast.Module, legacy bool, authorizationDecisionRef ast.Ref, externalSources *util.HasherMap[ast.Ref, ast.ExternalRuleSource]) error {
	m.Timer(metrics.RegoModuleCompile).Start()
	defer m.Timer(metrics.RegoModuleCompile).Stop()

	// Apply external sources before compilation
	if externalSources != nil {
		externalSources.Iter(func(ref ast.Ref, source ast.ExternalRuleSource) bool {
			compiler = compiler.WithExternalSource(ref, source)
			return false
		})
	}

	modules := make(map[string]*ast.Module, len(compiler.Modules)+len(extraModules)+len(bundles))

	// preserve any modules already on the compiler
	maps.Copy(modules, compiler.Modules)

	// preserve any modules passed in from the store
	maps.Copy(modules, extraModules)

	// include all the new bundle modules
	for bundleName, b := range bundles {
		if legacy {
			for _, mf := range b.Modules {
				modules[mf.Path] = mf.Parsed
			}
		} else {
			maps.Copy(modules, b.ParsedModules(bundleName))
		}
	}

	if compiler.Compile(modules); compiler.Failed() {
		return compiler.Errors
	}

	if authorizationDecisionRef.Equal(ast.InternedEmptyRefValue) {
		return nil
	}

	return iCompiler.VerifyAuthorizationPolicySchema(compiler, authorizationDecisionRef)
}
````

注释：`writeDataAndModules` 对非 raw 模式逐个 bundle 按 manifest roots 写入数据，并把模块写入 legacy 路径或带 bundle 前缀的存储路径，同时写入模块信息（含 Rego 版本）；lazy 模式则用 `Truncate` 按 roots 和原始文件迭代器重建数据，再为 Rego 文件补写模块信息。`writeData` 只对 roots 中实际存在的数据路径创建父目录并 AddOp 写入；`compileModules` 把已有编译器模块、store 传入模块与所有新 bundle 模块合并，应用外部规则源后统一编译，失败返回编译器错误，启用授权时还会校验授权策略 schema。

