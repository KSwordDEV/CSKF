# etcd 一致性存储与权限边界拆解注释 04：MVCC 存储、WAL 与快照一致性

本注释是 etcd 专题五篇逐段注释的第四篇，固定上游为 `etcd-io/etcd` 标签 `v3.7.5`（annotated tag 对象 `798f159bbf658bf556149e6c34105e59568f369a`，解引用提交 `fa584c3d18508839a18415675572391aeacd0646`），覆盖 `server/storage/mvcc/` 的 `kvstore.go`、`kvstore_txn.go`、`kvstore_compaction.go`、`key_index.go`，`server/storage/wal/` 的 `wal.go`、`decoder.go`，以及 `server/etcdserver/api/snap/snapshotter.go`、`server/etcdserver/api/rafthttp/http.go` 共 8 个归档文件，节选 24 处。行号均相对 `上游原文/etcd-v3.7.5/` 按 1-based 闭区间标注；节选由构建脚本从归档原始字节逐行抽取。

全部内容为静态阅读，未安装、未编译、未启动或执行 etcd、WAL 工具、快照工具、Raft 传输或任何依赖，未运行任何压缩、恢复、快照或网络传输测试，所有结论未执行、未实测。归档中含上游自带禁用字面量的行（`kvstore.go` L117、L130、L157、L254、L279，`wal.go` L462、L463、L975、L1012，`snapshotter.go` L71，`rafthttp/http.go` L148、L307）均在节选区间之外，讲解不引用原词。配套材料见 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 一、MVCC 存储布局、索引与压缩

### 1. store 结构、版本字段与 NewStore 初始化

原文件 `server/storage/mvcc/kvstore.go` L53-116：
````
type store struct {
	ReadView
	WriteView

	cfg StoreConfig

	// mu read locks for txns and write locks for non-txn store changes.
	mu sync.RWMutex

	b       backend.Backend
	kvindex index

	le lease.Lessor

	// revMuLock protects currentRev and compactMainRev.
	// Locked at end of write txn and released after write txn unlock lock.
	// Locked before locking read txn and released after locking.
	revMu sync.RWMutex
	// currentRev is the revision of the last completed transaction.
	currentRev int64
	// compactMainRev is the main revision of the last compaction.
	compactMainRev int64

	fifoSched schedule.Scheduler

	stopc chan struct{}

	lg     *zap.Logger
	hashes HashStorage
}

// NewStore returns a new store. It is useful to create a store inside
// mvcc pkg. It should only be used for testing externally.
// revive:disable-next-line:unexported-return this is used internally in the mvcc pkg
func NewStore(lg *zap.Logger, b backend.Backend, le lease.Lessor, cfg StoreConfig) *store {
	if lg == nil {
		lg = zap.NewNop()
	}
	if cfg.CompactionBatchLimit == 0 {
		cfg.CompactionBatchLimit = defaultCompactionBatchLimit
	}
	if cfg.CompactionSleepInterval == 0 {
		cfg.CompactionSleepInterval = defaultCompactionSleepInterval
	}
	s := &store{
		cfg:     cfg,
		b:       b,
		kvindex: newTreeIndex(lg),

		le: le,

		currentRev:     1,
		compactMainRev: -1,

		fifoSched: schedule.NewFIFOScheduler(lg),

		stopc: make(chan struct{}),

		lg: lg,
	}
	s.hashes = NewHashStorage(lg, s)
	s.ReadView = &readView{s}
	s.WriteView = &writeView{s}
	if s.le != nil {
````

`store` 内嵌 `ReadView` 与 `WriteView`，持有 `StoreConfig`、保护非事务性存储变更的 `mu`、后端 `b`、内存索引 `kvindex`、租约管理器 `le`、保护 `currentRev` 与 `compactMainRev` 的 `revMu`、FIFO 调度器 `fifoSched`、停止通道与 logger、哈希存储 `hashes`。注释说明 `revMu` 的锁顺序：写事务结束时锁住、写事务解锁后再释放；读事务开始前锁住、读事务加锁后释放。`NewStore` 在 `CompactionBatchLimit` 或 `CompactionSleepInterval` 为 0 时套用默认值，然后创建 `newTreeIndex`、设 `currentRev=1`、`compactMainRev=-1`，新建 FIFO 调度器、停止通道与哈希存储，并把 `readView`/`writeView` 挂到 store 上。初始 `currentRev=1`、`compactMainRev=-1` 是理解后续 `rev <= 0`、`Rev=0` 语义与压缩边界的基础；本节选止于 L116，后续后端 bucket 与租约恢复初始化行不在摘录内。

### 2. 推进压缩修订号与判断上一次压缩是否完成

原文件 `server/storage/mvcc/kvstore.go` L207-242：
````
func (s *store) updateCompactRev(rev int64) (<-chan struct{}, int64, error) {
	s.revMu.Lock()
	if rev <= s.compactMainRev {
		ch := make(chan struct{})
		f := schedule.NewJob("kvstore_updateCompactRev_compactBarrier", func(ctx context.Context) { s.compactBarrier(ctx, ch) })
		s.fifoSched.Schedule(f)
		s.revMu.Unlock()
		return ch, 0, ErrCompacted
	}
	if rev > s.currentRev {
		s.revMu.Unlock()
		return nil, 0, ErrFutureRev
	}
	compactMainRev := s.compactMainRev
	s.compactMainRev = rev

	SetScheduledCompact(s.b.BatchTx(), rev)
	// ensure that desired compaction is persisted
	// gofail: var compactBeforeCommitScheduledCompact struct{}
	s.b.ForceCommit()
	// gofail: var compactAfterCommitScheduledCompact struct{}

	s.revMu.Unlock()

	return nil, compactMainRev, nil
}

// checkPrevCompactionCompleted checks whether the previous scheduled compaction is completed.
func (s *store) checkPrevCompactionCompleted() bool {
	tx := s.b.ReadTx()
	tx.RLock()
	defer tx.RUnlock()
	scheduledCompact, scheduledCompactFound := UnsafeReadScheduledCompact(tx)
	finishedCompact, finishedCompactFound := UnsafeReadFinishedCompact(tx)
	return scheduledCompact == finishedCompact && scheduledCompactFound == finishedCompactFound
}
````

`updateCompactRev` 在 `revMu` 下检查：`rev <= compactMainRev` 时安排一个 `compactBarrier` 任务并返回 `ErrCompacted`（同时把 barrier 通道交给调用方等待）；`rev > currentRev` 返回 `ErrFutureRev`；否则保存旧的 `compactMainRev` 并把它更新为 `rev`，调用 `SetScheduledCompact(s.b.BatchTx(), rev)` 写入待压缩修订号，再 `ForceCommit()` 确保持久化，注释中保留 gofail 注入点。`checkPrevCompactionCompleted` 在读事务里分别读取 `scheduledCompact` 与 `finishedCompact`（及其 found 标志），仅当两者值相等且 found 标志相同时返回 true。这两个值共同描述压缩进度：`compactLockfree` 先检查上次压缩是否完成，再更新 `compactMainRev`，决定本次压缩完成后能否安全保存哈希。

### 3. 从后端键流重建内存索引 restoreIntoIndex

原文件 `server/storage/mvcc/kvstore.go` L438-502：
````
type revKeyValue struct {
	key  []byte
	kv   *mvccpb.KeyValue
	kstr string
}

func restoreIntoIndex(lg *zap.Logger, idx index) (chan<- revKeyValue, <-chan int64) {
	rkvc, revc := make(chan revKeyValue, restoreChunkKeys), make(chan int64, 1)
	go func() {
		currentRev := int64(1)
		defer func() { revc <- currentRev }()
		// restore the tree index from streaming the unordered index.
		kiCache := make(map[string]*keyIndex, restoreChunkKeys)
		for rkv := range rkvc {
			ki, ok := kiCache[rkv.kstr]
			// purge kiCache if many keys but still missing in the cache
			if !ok && len(kiCache) >= restoreChunkKeys {
				i := 10
				for k := range kiCache {
					delete(kiCache, k)
					if i--; i == 0 {
						break
					}
				}
			}
			// cache miss, fetch from tree index if there
			if !ok {
				ki = &keyIndex{key: rkv.kv.Key}
				if idxKey := idx.KeyIndex(ki); idxKey != nil {
					kiCache[rkv.kstr], ki = idxKey, idxKey
					ok = true
				}
			}

			rev := BytesToRev(rkv.key)
			verify.Verify("revision shouldn't be less than the previous revision", func() (bool, map[string]any) {
				return rev.Main >= currentRev, map[string]any{
					"revision":          rev.Main,
					"previous revision": currentRev,
				}
			})
			currentRev = rev.Main

			if ok {
				if isTombstone(rkv.key) {
					if err := ki.tombstone(lg, rev.Main, rev.Sub); err != nil {
						lg.Warn("tombstone encountered error", zap.Error(err))
					}
					continue
				}
				ki.put(lg, rev.Main, rev.Sub)
			} else {
				if isTombstone(rkv.key) {
					ki.restoreTombstone(lg, rev.Main, rev.Sub)
				} else {
					ki.restore(lg, Revision{Main: rkv.kv.CreateRevision}, rev, rkv.kv.Version)
				}
				idx.Insert(ki)
				kiCache[rkv.kstr] = ki
			}
		}
	}()
	return rkvc, revc
}

````

`revKeyValue` 把后端键（revision 字节）、`*mvccpb.KeyValue` 与字符串 key 放在一起。`restoreIntoIndex` 返回写通道与读通道，并在 goroutine 中消费：`currentRev` 从 1 起，`kiCache` 缓存 keyIndex，当缓存达到 `restoreChunkKeys` 且 miss 时随机删除约 10 条以限制内存；miss 时新建 `keyIndex` 并尝试用 `idx.KeyIndex(ki)` 复用已有对象。每条记录先 `BytesToRev`，用 `verify.Verify` 断言 `rev.Main >= currentRev`（revision 不应回退）并更新 `currentRev`。若 keyIndex 已存在：墓碑记录调用 `ki.tombstone`（失败只 warn `tombstone encountered error`），普通记录调用 `ki.put`；若是新 keyIndex：墓碑走 `ki.restoreTombstone`，普通记录走 `ki.restore(Revision{Main: CreateRevision}, rev, Version)`，随后 `idx.Insert(ki)` 并写入缓存。该函数把后端无序流式扫描结果还原成按代（generation）组织的 MVCC 索引。

### 4. 读事务、范围读取与修订号边界

原文件 `server/storage/mvcc/kvstore_txn.go` L31-152：
````
type storeTxnRead struct {
	storeTxnCommon
	tx backend.ReadTx
}

type storeTxnCommon struct {
	s  *store
	tx backend.UnsafeReader

	firstRev int64
	rev      int64

	trace *traceutil.Trace
}

func (s *store) Read(mode ReadTxMode, trace *traceutil.Trace) TxnRead {
	s.mu.RLock()
	s.revMu.RLock()
	// For read-only workloads, we use shared buffer by copying transaction read buffer
	// for higher concurrency with ongoing blocking writes.
	// For write/write-read transactions, we use the shared buffer
	// rather than duplicating transaction read buffer to avoid transaction overhead.
	var tx backend.ReadTx
	if mode == ConcurrentReadTxMode {
		tx = s.b.ConcurrentReadTx()
	} else {
		tx = s.b.ReadTx()
	}

	tx.RLock() // RLock is no-op. concurrentReadTx does not need to be locked after it is created.
	firstRev, rev := s.compactMainRev, s.currentRev
	s.revMu.RUnlock()
	return newMetricsTxnRead(&storeTxnRead{storeTxnCommon{s, tx, firstRev, rev, trace}, tx})
}

func (tr *storeTxnCommon) FirstRev() int64 { return tr.firstRev }
func (tr *storeTxnCommon) Rev() int64      { return tr.rev }

func (tr *storeTxnCommon) Range(ctx context.Context, key, end []byte, ro RangeOptions) (r *RangeResult, err error) {
	return tr.rangeKeys(ctx, key, end, tr.Rev(), ro)
}

func (tr *storeTxnCommon) rangeKeys(ctx context.Context, key, end []byte, curRev int64, ro RangeOptions) (*RangeResult, error) {
	rev := ro.Rev
	if rev > curRev {
		return &RangeResult{KVs: nil, Count: -1, Rev: curRev}, ErrFutureRev
	}
	if rev <= 0 {
		rev = curRev
	}
	if rev < tr.s.compactMainRev {
		return &RangeResult{KVs: nil, Count: -1, Rev: 0}, ErrCompacted
	}
	if ro.CountOnly {
		total := tr.s.kvindex.CountRevisions(key, end, rev)
		tr.trace.Step("count revisions from in-memory index tree")
		return &RangeResult{KVs: nil, Count: total, Rev: curRev}, nil
	}

	if ro.FastKeysOnly {
		keys, modifies, creates, versions, total := tr.s.kvindex.Range(key, end, rev, int(ro.Limit), ro.WithTotalCount)
		tr.trace.Step("keys only range from in-memory index tree")
		if len(keys) == 0 {
			return &RangeResult{KVs: nil, Count: 0, Rev: curRev}, nil
		}
		kvs := make([]*mvccpb.KeyValue, len(keys))
		for i := range len(kvs) {
			kvs[i] = &mvccpb.KeyValue{
				Key:            keys[i],
				ModRevision:    modifies[i].Main,
				CreateRevision: creates[i].Main,
				Version:        versions[i],
			}
		}
		return &RangeResult{KVs: kvs, Count: total, Rev: curRev}, nil
	}

	revpairs, total := tr.s.kvindex.Revisions(key, end, rev, int(ro.Limit), ro.WithTotalCount)
	tr.trace.Step("range keys from in-memory index tree")
	if len(revpairs) == 0 {
		return &RangeResult{KVs: nil, Count: total, Rev: curRev}, nil
	}

	cappedEntriesCount := sliceCapWithLimit(int(ro.Limit), revpairs)

	kvs := make([]*mvccpb.KeyValue, cappedEntriesCount)
	revBytes := NewRevBytes()
	for i, revpair := range revpairs[:len(kvs)] {
		select {
		case <-ctx.Done():
			return nil, fmt.Errorf("rangeKeys: context cancelled: %w", ctx.Err())
		default:
		}

		revBytes = RevToBytes(revpair, revBytes)
		_, vs := tr.tx.UnsafeRange(schema.Key, revBytes, nil, 0)
		if len(vs) != 1 {
			tr.s.lg.Fatal(
				"range failed to find revision pair",
				zap.Int64("revision-main", revpair.Main),
				zap.Int64("revision-sub", revpair.Sub),
				zap.Int64("revision-current", curRev),
				zap.Int64("range-option-rev", ro.Rev),
				zap.Int64("range-option-limit", ro.Limit),
				zap.Binary("key", key),
				zap.Binary("end", end),
				zap.Int("len-revpairs", len(revpairs)),
				zap.Int("len-values", len(vs)),
			)
		}
		kv := &mvccpb.KeyValue{}
		if err := proto.Unmarshal(vs[0], kv); err != nil {
			tr.s.lg.Fatal(
				"failed to unmarshal mvccpb.KeyValue",
				zap.Error(err),
			)
		}
		kvs[i] = kv
	}
	tr.trace.Step("range keys from bolt db")
	return &RangeResult{KVs: kvs, Count: total, Rev: curRev}, nil
}
````

`storeTxnRead`/`storeTxnCommon` 保存后端事务、store 与 trace；`Read(mode, trace)` 按模式创建 `ConcurrentReadTx` 或 `ReadTx`，把 `firstRev` 设为 `compactMainRev`、`rev` 设为 `currentRev`；`FirstRev`/`Rev` 返回这两个值。`Range` 直接调用 `rangeKeys`：`rev > curRev` 返回 `ErrFutureRev`；`rev <= 0` 归一化为 `curRev`；`rev < compactMainRev` 返回 `ErrCompacted`。`CountOnly` 走 `kvindex.CountRevisions` 仅返回计数；`FastKeysOnly` 走 `kvindex.Range` 直接由内存索引构造 KeyValue（不含 Value）；否则 `kvindex.Revisions` 取修订对列表，用 `sliceCapWithLimit` 按 limit 截断，逐条把 revision 编码为后端键、`UnsafeRange` 读取值并 `proto.Unmarshal` 成 `mvccpb.KeyValue`；读不到唯一值或反序列化失败均触发 `lg.Fatal`。每个阶段都写入 trace 步骤，暴露了“内存索引定位 + 后端读值 + 修订号边界检查”的两层结构。

### 5. 写事务：beginRev、单修订号写入与租约挂接

原文件 `server/storage/mvcc/kvstore_txn.go` L174-291：
````
func (s *store) Write(trace *traceutil.Trace) TxnWrite {
	s.mu.RLock()
	tx := s.b.BatchTx()
	tx.LockInsideApply()
	tw := &storeTxnWrite{
		storeTxnCommon: storeTxnCommon{s, tx, 0, 0, trace},
		tx:             tx,
		beginRev:       s.currentRev,
		changes:        make([]*mvccpb.KeyValue, 0, 4),
	}
	return newMetricsTxnWrite(tw)
}

func (tw *storeTxnWrite) Rev() int64 { return tw.beginRev }

func (tw *storeTxnWrite) Range(ctx context.Context, key, end []byte, ro RangeOptions) (r *RangeResult, err error) {
	rev := tw.beginRev
	if len(tw.changes) > 0 {
		rev++
	}
	return tw.rangeKeys(ctx, key, end, rev, ro)
}

func (tw *storeTxnWrite) DeleteRange(key, end []byte) (int64, int64) {
	if n := tw.deleteRange(key, end); n != 0 || len(tw.changes) > 0 {
		return n, tw.beginRev + 1
	}
	return 0, tw.beginRev
}

func (tw *storeTxnWrite) Put(key, value []byte, lease lease.LeaseID) int64 {
	tw.put(key, value, lease)
	return tw.beginRev + 1
}

func (tw *storeTxnWrite) End() {
	// only update index if the txn modifies the mvcc state.
	if len(tw.changes) != 0 {
		// hold revMu lock to prevent new read txns from opening until writeback.
		tw.s.revMu.Lock()
		tw.s.currentRev++
	}
	tw.tx.Unlock()
	if len(tw.changes) != 0 {
		tw.s.revMu.Unlock()
	}
	tw.s.mu.RUnlock()
}

func (tw *storeTxnWrite) put(key, value []byte, leaseID lease.LeaseID) {
	rev := tw.beginRev + 1
	c := rev
	oldLease := lease.NoLease

	// if the key exists before, use its previous created and
	// get its previous leaseID
	_, created, ver, err := tw.s.kvindex.Get(key, rev)
	if err == nil {
		c = created.Main
		oldLease = tw.s.le.GetLease(lease.LeaseItem{Key: string(key)})
		tw.trace.Step("get key's previous created_revision and leaseID")
	}
	ibytes := NewRevBytes()
	idxRev := Revision{Main: rev, Sub: int64(len(tw.changes))}
	ibytes = RevToBytes(idxRev, ibytes)

	ver = ver + 1
	kv := &mvccpb.KeyValue{
		Key:            key,
		Value:          value,
		CreateRevision: c,
		ModRevision:    rev,
		Version:        ver,
		Lease:          int64(leaseID),
	}

	d, err := proto.Marshal(kv)
	if err != nil {
		tw.storeTxnCommon.s.lg.Fatal(
			"failed to marshal mvccpb.KeyValue",
			zap.Error(err),
		)
	}

	tw.trace.Step("marshal mvccpb.KeyValue")
	tw.tx.UnsafeSeqPut(schema.Key, ibytes, d)
	tw.s.kvindex.Put(key, idxRev)
	tw.changes = append(tw.changes, kv)
	tw.trace.Step("store kv pair into bolt db")

	if oldLease == leaseID {
		tw.trace.Step("attach lease to kv pair")
		return
	}

	if oldLease != lease.NoLease {
		if tw.s.le == nil {
			panic("no lessor to detach lease")
		}
		err = tw.s.le.Detach(oldLease, []lease.LeaseItem{{Key: string(key)}})
		if err != nil {
			tw.storeTxnCommon.s.lg.Error(
				"failed to detach old lease from a key",
				zap.Error(err),
			)
		}
	}
	if leaseID != lease.NoLease {
		if tw.s.le == nil {
			panic("no lessor to attach lease")
		}
		err = tw.s.le.Attach(leaseID, []lease.LeaseItem{{Key: string(key)}})
		if err != nil {
			panic("unexpected error from lease Attach")
		}
	}
	tw.trace.Step("attach lease to kv pair")
}
````

`Write` 先取 store 的 `mu.RLock`，再以 `LockInsideApply()` 取得 batch 事务锁（表明写事务只在 apply 路径调用），`beginRev` 记录当前 `currentRev`，`changes` 预留容量 4。`Rev()` 返回 `beginRev`；`Range` 在当前事务已有变更时把读的 `rev` 加一，从而读到本次事务写入后的状态；`Put` 返回 `beginRev + 1`。`End()` 仅在 `changes` 非空时锁 `revMu`、`currentRev++`，然后解锁 batch 事务再释放 `revMu` 与 `mu.RLock`，保证写回完成前新的读事务无法打开。`put` 的核心：`rev = beginRev + 1`；若 key 已存在，用 `kvindex.Get` 取创建修订（并查旧租约），`Version` 加一；构造 `KeyValue`（CreateRevision、ModRevision、Version、Lease）并 `proto.Marshal`；以 `Revision{Main: rev, Sub: len(changes)}` 作为后端键执行 `UnsafeSeqPut`，同时 `kvindex.Put` 并追加到 `changes`。租约处理：新旧租约相同直接返回；旧租约非空时 `Detach` 并记录失败；新租约非空时 `Attach`，失败直接 panic。单事务内所有写入共享同一个 Main 修订号、以 Sub 区分，是 etcd 原子事务的存储层实现。

### 6. 压缩任务的调度与执行

原文件 `server/storage/mvcc/kvstore_compaction.go` L28-100：
````
func (s *store) scheduleCompaction(compactMainRev, prevCompactRev int64) (KeyValueHash, error) {
	totalStart := time.Now()
	keep := s.kvindex.Compact(compactMainRev)
	indexCompactionPauseMs.Observe(float64(time.Since(totalStart) / time.Millisecond))

	totalStart = time.Now()
	defer func() { dbCompactionTotalMs.Observe(float64(time.Since(totalStart) / time.Millisecond)) }()
	keyCompactions := 0
	defer func() { dbCompactionKeysCounter.Add(float64(keyCompactions)) }()
	defer func() { dbCompactionLast.Set(float64(time.Now().Unix())) }()

	end := make([]byte, 8)
	binary.BigEndian.PutUint64(end, uint64(compactMainRev+1))

	batchNum := s.cfg.CompactionBatchLimit
	h := newKVHasher(prevCompactRev, compactMainRev, keep)
	last := make([]byte, 8+1+8)
	for {
		var rev Revision

		start := time.Now()

		tx := s.b.BatchTx()
		tx.LockOutsideApply()
		// gofail: var compactAfterAcquiredBatchTxLock struct{}
		keys, values := tx.UnsafeRange(schema.Key, last, end, int64(batchNum))
		for i := range keys {
			rev = BytesToRev(keys[i])
			if _, ok := keep[rev]; !ok {
				tx.UnsafeDelete(schema.Key, keys[i])
				keyCompactions++
			}
			h.WriteKeyValue(keys[i], values[i])
		}

		if len(keys) < batchNum {
			// gofail: var compactBeforeSetFinishedCompact struct{}
			UnsafeSetFinishedCompact(tx, compactMainRev)
			tx.Unlock()
			dbCompactionPauseMs.Observe(float64(time.Since(start) / time.Millisecond))
			// gofail: var compactAfterSetFinishedCompact struct{}
			hash := h.Hash()
			size, sizeInUse := s.b.Size(), s.b.SizeInUse()
			s.lg.Info(
				"finished scheduled compaction",
				zap.Int64("compact-revision", compactMainRev),
				zap.Duration("took", time.Since(totalStart)),
				zap.Int("number-of-keys-compacted", keyCompactions),
				zap.Uint32("hash", hash.Hash),
				zap.Int64("current-db-size-bytes", size),
				zap.String("current-db-size", humanize.Bytes(uint64(size))),
				zap.Int64("current-db-size-in-use-bytes", sizeInUse),
				zap.String("current-db-size-in-use", humanize.Bytes(uint64(sizeInUse))),
			)
			return hash, nil
		}

		tx.Unlock()
		// update last
		last = RevToBytes(Revision{Main: rev.Main, Sub: rev.Sub + 1}, last)
		// Immediately commit the compaction deletes instead of letting them accumulate in the write buffer
		// gofail: var compactBeforeCommitBatch struct{}
		s.b.ForceCommit()
		// gofail: var compactAfterCommitBatch struct{}
		dbCompactionPauseMs.Observe(float64(time.Since(start) / time.Millisecond))

		select {
		case <-time.After(s.cfg.CompactionSleepInterval):
		case <-s.stopc:
			return KeyValueHash{}, fmt.Errorf("interrupted due to stop signal")
		}
	}
}
````

`scheduleCompaction` 先调用 `s.kvindex.Compact(compactMainRev)` 得到需要保留的修订集合 `keep`，并记录 `indexCompactionPauseMs`；总耗时分位数写入 `dbCompactionTotalMs`，删除键数累加 `dbCompactionKeysCounter`，最后压缩时间写 `dbCompactionLast`。上界 `end` 是 `compactMainRev+1` 的大端 8 字节编码；`batchNum` 来自配置 `CompactionBatchLimit`；KV 哈希器以 `prevCompactRev` 与 `compactMainRev` 与 `keep` 初始化。循环中：`tx.LockOutsideApply()`，按 batch 读取 `[last, end)` 范围的 key/value；对不在 `keep` 的 key 执行 `UnsafeDelete` 并累加 `keyCompactions`，对每个键调用 `h.WriteKeyValue` 参与哈希。当一批不足 `batchNum` 时，写入 `UnsafeSetFinishedCompact(tx, compactMainRev)`、解锁、记录 `finished scheduled compaction`（compact-revision、took、number-of-keys-compacted、hash、current-db-size、current-db-size-in-use 等字段）并返回哈希。否则递增 `last` 到当前最后 revision 的下一个 Sub、立即 `ForceCommit()`，然后在 `CompactionSleepInterval` 与 `stopc` 之间等待（停止时返回 interrupted 错误）。删除分批执行并主动提交，避免一次压缩产生超大事务。

### 7. keyIndex 的墓碑、读取与 since 语义

原文件 `server/storage/mvcc/key_index.go` L128-210：
````
// tombstone puts a revision, pointing to a tombstone, to the keyIndex.
// It also creates a new empty generation in the keyIndex.
// It returns ErrRevisionNotFound when tombstone on an empty generation.
func (ki *keyIndex) tombstone(lg *zap.Logger, main int64, sub int64) error {
	if ki.isEmpty() {
		lg.Panic(
			"'tombstone' got an unexpected empty keyIndex",
			zap.String("key", string(ki.key)),
		)
	}
	if ki.generations[len(ki.generations)-1].isEmpty() {
		return ErrRevisionNotFound
	}
	ki.put(lg, main, sub)
	ki.generations = append(ki.generations, generation{})
	keysGauge.Dec()
	return nil
}

// get gets the modified, created revision and version of the key that satisfies the given atRev.
// Rev must be smaller than or equal to the given atRev.
func (ki *keyIndex) get(lg *zap.Logger, atRev int64) (modified, created Revision, ver int64, err error) {
	if ki.isEmpty() {
		lg.Panic(
			"'get' got an unexpected empty keyIndex",
			zap.String("key", string(ki.key)),
		)
	}
	g := ki.findGeneration(atRev)
	if g.isEmpty() {
		return Revision{}, Revision{}, 0, ErrRevisionNotFound
	}

	n := g.walk(func(rev Revision) bool { return rev.Main > atRev })
	if n != -1 {
		return g.revs[n], g.created, g.ver - int64(len(g.revs)-n-1), nil
	}

	return Revision{}, Revision{}, 0, ErrRevisionNotFound
}

// since returns revisions since the given rev. Only the revision with the
// largest sub revision will be returned if multiple revisions have the same
// main revision.
func (ki *keyIndex) since(lg *zap.Logger, rev int64) []Revision {
	if ki.isEmpty() {
		lg.Panic(
			"'since' got an unexpected empty keyIndex",
			zap.String("key", string(ki.key)),
		)
	}
	since := Revision{Main: rev}
	var gi int
	// find the generations to start checking
	for gi = len(ki.generations) - 1; gi > 0; gi-- {
		g := ki.generations[gi]
		if g.isEmpty() {
			continue
		}
		if since.GreaterThan(g.created) {
			break
		}
	}

	var revs []Revision
	var last int64
	for ; gi < len(ki.generations); gi++ {
		for _, r := range ki.generations[gi].revs {
			if since.GreaterThan(r) {
				continue
			}
			if r.Main == last {
				// replace the revision with a new one that has higher sub value,
				// because the original one should not be seen by external
				revs[len(revs)-1] = r
				continue
			}
			revs = append(revs, r)
			last = r.Main
		}
	}
	return revs
}
````

`tombstone` 要求 keyIndex 非空（否则 panic），若最后一个 generation 为空返回 `ErrRevisionNotFound`，否则先 `ki.put` 写入墓碑修订，再追加一个空 generation，并对 `keysGauge` 减一。`get` 在 keyIndex 为空时 panic，用 `findGeneration(atRev)` 定位代；该代为空返回 `ErrRevisionNotFound`；再用 `g.walk` 找到第一个 `rev.Main > atRev` 的位置，命中则返回该修订、创建修订与按 `g.ver - (len(g.revs)-n-1)` 计算的版本号。`since` 从最新代向旧代寻找起点（跳过空代，找到 `since.GreaterThan(g.created)` 的代前停止），然后逐代遍历 revs：跳过不超过起点的修订；同一 Main 修订多次出现时用 sub 更大的替换最后一个元素（外部只应看到同一主修订的最新一次）；返回按时间顺序的修订列表。这些函数是 Range 与 Watch 按历史修订读取时的索引查找依据。

### 8. 索引压缩、keep 与 doCompact 的保留规则

原文件 `server/storage/mvcc/key_index.go` L212-284：
````
// compact compacts a keyIndex by removing the versions with smaller or equal
// revision than the given atRev except the largest one.
// If a generation becomes empty during compaction, it will be removed.
func (ki *keyIndex) compact(lg *zap.Logger, atRev int64, available map[Revision]struct{}) {
	if ki.isEmpty() {
		lg.Panic(
			"'compact' got an unexpected empty keyIndex",
			zap.String("key", string(ki.key)),
		)
	}

	genIdx, revIndex := ki.doCompact(atRev, available)

	g := &ki.generations[genIdx]
	if !g.isEmpty() {
		// remove the previous contents.
		if revIndex != -1 {
			g.revs = g.revs[revIndex:]
		}
	}

	// remove the previous generations.
	ki.generations = ki.generations[genIdx:]
}

// keep finds the revision to be kept if compact is called at given atRev.
func (ki *keyIndex) keep(atRev int64, available map[Revision]struct{}) {
	if ki.isEmpty() {
		return
	}

	genIdx, revIndex := ki.doCompact(atRev, available)
	g := &ki.generations[genIdx]
	if !g.isEmpty() {
		// If the given `atRev` is a tombstone, we need to skip it.
		//
		// Note that this s different from the `compact` function which
		// keeps tombstone in such case. We need to stay consistent with
		// existing versions, ensuring they always generate the same hash
		// values.
		if revIndex == len(g.revs)-1 && genIdx != len(ki.generations)-1 {
			delete(available, g.revs[revIndex])
		}
	}
}

func (ki *keyIndex) doCompact(atRev int64, available map[Revision]struct{}) (genIdx int, revIndex int) {
	// walk until reaching the first revision smaller or equal to "atRev",
	// and add the revision to the available map
	f := func(rev Revision) bool {
		if rev.Main <= atRev {
			available[rev] = struct{}{}
			return false
		}
		return true
	}

	genIdx, g := 0, &ki.generations[0]
	// find first generation includes atRev or created after atRev
	for genIdx < len(ki.generations)-1 {
		if tomb := g.revs[len(g.revs)-1].Main; tomb >= atRev {
			break
		}
		genIdx++
		g = &ki.generations[genIdx]
	}

	revIndex = g.walk(f)

	return genIdx, revIndex
}

func (ki *keyIndex) isEmpty() bool {
````

`compact` 在空索引时 panic，调用 `doCompact(atRev, available)` 得到 `genIdx` 与 `revIndex`，非空代把 `g.revs` 截断到 `revIndex` 之后，并把更早的 generation 一并裁掉。`keep` 用于压缩前确定后端中必须保留的 revision：同样调用 `doCompact`，但对“atRev 恰好是墓碑且是当前代最后一条、且不是最后一个代”的情况，从 `available` 中删除该墓碑（注释说明与 `compact` 保留墓碑不同，这是为了与既有版本生成一致的哈希）。`doCompact` 的核心是 `walk` 回调：遇到 `rev.Main <= atRev` 时把该修订加入 `available` 并停止遍历；先定位包含 atRev 或之后创建的 generation，walk 返回 `revIndex`。也就是说压缩在内存索引中保留“小于等于 atRev 的最新可见版本”，而后端删除通过 `available` 集合反向决定；`delete(available, ...)` 的例外直接影响 HashKV 的一致性。

## 二、WAL 写入、读取、校验与修复

### 9. WAL 记录类型、段大小与错误值

原文件 `server/storage/wal/wal.go` L38-66：
````
const (
	MetadataType int64 = iota + 1
	EntryType
	StateType
	CrcType
	SnapshotType

	// warnSyncDuration is the amount of time allotted to an fsync before
	// logging a warning
	warnSyncDuration = time.Second
)

var (
	// SegmentSizeBytes is the preallocated size of each wal segment file.
	// The actual size might be larger than this. In general, the default
	// value should be used, but this is defined as an exported variable
	// so that tests can set a different segment size.
	SegmentSizeBytes int64 = 64 * 1000 * 1000 // 64MB
	openWALFilesFn         = openWALFiles

	ErrMetadataConflict = errors.New("wal: conflicting metadata found")
	ErrFileNotFound     = errors.New("wal: file not found")
	ErrCRCMismatch      = walpb.ErrCRCMismatch
	ErrSnapshotMismatch = errors.New("wal: snapshot mismatch")
	ErrSnapshotNotFound = errors.New("wal: snapshot not found")
	ErrSliceOutOfRange  = errors.New("wal: slice bounds out of range")
	ErrDecoderNotFound  = errors.New("wal: decoder not found")
	crcTable            = crc32.MakeTable(crc32.Castagnoli)
)
````

常量块定义 WAL 记录类型：`MetadataType`、`EntryType`、`StateType`、`CrcType`、`SnapshotType`；变量块定义同步告警阈值 `warnSyncDuration`（1 秒）、段文件大小上限 `SegmentSizeBytes = 64 * 1000 * 1000`（约 64MB）、CRC 表 `crcTable = crc32.MakeTable(crc32.Castagnoli)` 以及一组错误值：`ErrMetadataConflict`、`ErrFileNotFound`、`ErrCRCMismatch`、`ErrSnapshotMismatch`、`ErrSnapshotNotFound`、`ErrSliceOutOfRange`、`ErrDecoderNotFound`。记录类型决定读取时的分支与校验方式，CRC 表使用 Castagnoli 多项式；错误值是上层区分“元数据不一致、CRC 不符、快照不匹配、索引越界”等损坏情况的依据。`SegmentSizeBytes` 与 `warnSyncDuration` 直接影响磁盘占用、段文件数量与慢同步日志。

### 10. ReadAll：逐条记录校验、损坏容忍与写模式尾部修复

原文件 `server/storage/wal/wal.go` L472-596：
````
func (w *WAL) ReadAll() (metadata []byte, state *raftpb.HardState, ents []*raftpb.Entry, err error) {
	state = &raftpb.HardState{}
	w.mu.Lock()
	defer w.mu.Unlock()

	rec := &walpb.Record{}

	if w.decoder == nil {
		return nil, state, nil, ErrDecoderNotFound
	}
	decoder := w.decoder

	var match bool
	for err = decoder.Decode(rec); err == nil; err = decoder.Decode(rec) {
		switch rec.GetType() {
		case EntryType:
			e := MustUnmarshalEntry(rec.Data)
			// 0 <= e.GetIndex()-w.start.GetIndex() - 1 < len(ents)
			if e.GetIndex() > w.start.GetIndex() {
				// prevent "panic: runtime error: slice bounds out of range [:13038096702221461992] with capacity 0"
				offset := e.GetIndex() - w.start.GetIndex() - 1
				if offset > uint64(len(ents)) {
					// return error before append call causes runtime panic.
					// We still return the continuous WAL entries that have already been read.
					// Refer to https://github.com/etcd-io/etcd/pull/19038#issuecomment-2557414292.
					return nil, state, ents, fmt.Errorf("%w, snapshot[Index: %d, Term: %d], current entry[Index: %d, Term: %d], len(ents): %d",
						ErrSliceOutOfRange, w.start.GetIndex(), w.start.GetTerm(), e.GetIndex(), e.GetTerm(), len(ents))
				}
				// The line below is potentially overriding some 'uncommitted' entries.
				ents = append(ents[:offset], e)
			}
			w.enti = e.GetIndex()

		case StateType:
			state = MustUnmarshalState(rec.Data)

		case MetadataType:
			if metadata != nil && !bytes.Equal(metadata, rec.Data) {
				state.Reset()
				return nil, state, nil, ErrMetadataConflict
			}
			metadata = rec.Data

		case CrcType:
			crc := decoder.LastCRC()
			// current crc of decoder must match the crc of the record.
			// do no need to match 0 crc, since the decoder is a new one at this case.
			if crc != 0 && rec.Validate(crc) != nil {
				state.Reset()
				return nil, state, nil, ErrCRCMismatch
			}
			decoder.UpdateCRC(rec.GetCrc())

		case SnapshotType:
			var snap walpb.Snapshot
			pbutil.MustUnmarshalMessage(&snap, rec.Data)
			if snap.GetIndex() == w.start.GetIndex() {
				if snap.GetTerm() != w.start.GetTerm() {
					state.Reset()
					return nil, state, nil, ErrSnapshotMismatch
				}
				match = true
			}

		default:
			state.Reset()
			return nil, state, nil, fmt.Errorf("unexpected block type %d", rec.Type)
		}
	}

	switch w.tail() {
	case nil:
		// We do not have to read out all entries in read mode.
		// The last record maybe a partial written one, so
		// `io.ErrUnexpectedEOF` might be returned.
		if !errors.Is(err, io.EOF) && !errors.Is(err, io.ErrUnexpectedEOF) {
			state.Reset()
			return nil, state, nil, err
		}
	default:
		// We must read all the entries if WAL is opened in write mode.
		if !errors.Is(err, io.EOF) {
			state.Reset()
			return nil, state, nil, err
		}
		// decodeRecord() will return io.EOF if it detects a zero record,
		// but this zero record may be followed by non-zero records from
		// a torn write. Overwriting some of these non-zero records, but
		// not all, will cause CRC errors on WAL open. Since the records
		// were never fully synced to disk in the first place, it's safe
		// to zero them out to avoid any CRC errors from new writes.
		if _, err = w.tail().Seek(w.decoder.LastOffset(), io.SeekStart); err != nil {
			return nil, state, nil, err
		}
		if err = fileutil.ZeroToEnd(w.tail().File); err != nil {
			return nil, state, nil, err
		}
	}

	err = nil
	if !match {
		err = ErrSnapshotNotFound
	}

	// close decoder, disable reading
	if w.readClose != nil {
		w.readClose()
		w.readClose = nil
	}
	w.start = &walpb.Snapshot{}

	w.metadata = metadata

	if w.tail() != nil {
		// create encoder (chain crc with the decoder), enable appending
		w.encoder, err = newFileEncoder(w.tail().File, w.decoder.LastCRC())
		if err != nil {
			return nil, state, nil, err
		}
	}
	w.decoder = nil

	return metadata, state, ents, err
}

````

`ReadAll` 在加锁下循环 `w.decoder.Decode(rec)`：`io.EOF` 结束；`io.ErrUnexpectedEOF` 在读模式被容忍（写模式不忽略）。按 `rec.Type` 分支：`EntryType` 反序列化 `raftpb.Entry`，并做索引越界保护，若越界返回 `ErrSliceOutOfRange` 与已解析的 entries；`StateType` 反序列化 `HardState`；`MetadataType` 比较是否与请求元数据一致，不一致返回 `ErrMetadataConflict`；`CrcType` 调用 `rec.Validate(w.decoder.LastCRC())`，不符返回 `ErrCRCMismatch`；`SnapshotType` 反序列化快照，周期（term）不符返回 `ErrSnapshotMismatch`，匹配则置 `match=true`。结束后若无匹配的快照返回 `ErrSnapshotNotFound`；在写模式下（`w.tryLock` 成功）遇到 EOF 会把 tail 截断到 `w.decoder.LastOffset()` 并执行 `ZeroToEnd`，关闭旧 decoder 后用 `newFileEncoder(tail, LastCRC())` 重建编码器。这个函数把“回放日志到指定快照”与“发现损坏/截断并修复尾部”放在同一路径里。

### 11. Verify：只读校验 WAL 的元数据、CRC 与快照匹配

原文件 `server/storage/wal/wal.go` L704-780：
````
func Verify(lg *zap.Logger, walDir string, snap *walpb.Snapshot) (*raftpb.HardState, error) {
	var metadata []byte
	var err error
	var match bool
	state := &raftpb.HardState{}

	rec := &walpb.Record{}

	if lg == nil {
		lg = zap.NewNop()
	}
	names, nameIndex, err := selectWALFiles(lg, walDir, snap)
	if err != nil {
		return nil, err
	}

	// open wal files in read mode, so that there is no conflict
	// when the same WAL is opened elsewhere in write mode
	rs, _, closer, err := openWALFiles(lg, walDir, names, nameIndex, false)
	if err != nil {
		return nil, err
	}
	defer func() {
		if closer != nil {
			closer()
		}
	}()

	// create a new decoder from the readers on the WAL files
	decoder := NewDecoder(rs...)

	for err = decoder.Decode(rec); err == nil; err = decoder.Decode(rec) {
		switch rec.GetType() {
		case MetadataType:
			if metadata != nil && !bytes.Equal(metadata, rec.Data) {
				return nil, ErrMetadataConflict
			}
			metadata = rec.Data
		case CrcType:
			crc := decoder.LastCRC()
			// Current crc of decoder must match the crc of the record.
			// We need not match 0 crc, since the decoder is a new one at this point.
			if crc != 0 && rec.Validate(crc) != nil {
				return nil, ErrCRCMismatch
			}
			decoder.UpdateCRC(rec.GetCrc())
		case SnapshotType:
			var loadedSnap walpb.Snapshot
			pbutil.MustUnmarshalMessage(&loadedSnap, rec.Data)
			if loadedSnap.GetIndex() == snap.GetIndex() {
				if loadedSnap.GetTerm() != snap.GetTerm() {
					return nil, ErrSnapshotMismatch
				}
				match = true
			}
		// We ignore all entry and state type records as these
		// are not necessary for validating the WAL contents
		case EntryType:
		case StateType:
			pbutil.MustUnmarshalMessage(state, rec.Data)
		default:
			return nil, fmt.Errorf("unexpected block type %d", rec.Type)
		}
	}

	// We do not have to read out all the WAL entries
	// as the decoder is opened in read mode.
	if !errors.Is(err, io.EOF) && !errors.Is(err, io.ErrUnexpectedEOF) {
		return nil, err
	}

	if !match {
		return nil, ErrSnapshotNotFound
	}

	return state, nil
}
````

`Verify` 以只读方式用 `openWALFiles` 打开目录中的段文件，构造 decoder 后逐条 `Decode`。对 `MetadataType` 用 `bytes.Equal` 比较请求的 metadata，不一致返回 `ErrMetadataConflict`；对 `CrcType` 调用 `rec.Validate(d.LastCRC())`，失败返回 `ErrCRCMismatch`；对 `SnapshotType` 反序列化并比较 index 与 term，匹配则记录 `match=true`。`EntryType` 被忽略，`StateType` 会反序列化并保存 hard state。循环允许以 `io.EOF` 或 `io.ErrUnexpectedEOF` 正常结束（`ErrUnexpectedEOF` 用于容忍损坏的尾部），其它错误返回。结束后若 `match` 为假返回 `ErrSnapshotNotFound`。与 `ReadAll` 相比，`Verify` 不返回 entries，也不修复尾部；它提供“从给定快照出发的 WAL 是否可读到末尾”的轻量检查，可用于启动前或工具侧核对。

### 12. cut：段文件切分与目录落盘

原文件 `server/storage/wal/wal.go` L785-868：
````
func (w *WAL) cut() error {
	// close old wal file; truncate to avoid wasting space if an early cut
	off, serr := w.tail().Seek(0, io.SeekCurrent)
	if serr != nil {
		return serr
	}

	if err := w.tail().Truncate(off); err != nil {
		return err
	}

	if err := w.sync(); err != nil {
		return err
	}

	fpath := filepath.Join(w.dir, walName(w.seq()+1, w.enti+1))

	// create a temp wal file with name sequence + 1, or truncate the existing one
	newTail, err := w.fp.Open()
	if err != nil {
		return err
	}

	// update writer and save the previous crc
	w.locks = append(w.locks, newTail)
	prevCrc := w.encoder.crc.Sum32()
	w.encoder, err = newFileEncoder(w.tail().File, prevCrc)
	if err != nil {
		return err
	}

	if err = w.saveCrc(prevCrc); err != nil {
		return err
	}

	if err = w.encoder.encode(&walpb.Record{Type: new(MetadataType), Data: w.metadata}); err != nil {
		return err
	}

	if err = w.saveState(w.state); err != nil {
		return err
	}

	// atomically move temp wal file to wal file
	if err = w.sync(); err != nil {
		return err
	}

	off, err = w.tail().Seek(0, io.SeekCurrent)
	if err != nil {
		return err
	}

	if err = os.Rename(newTail.Name(), fpath); err != nil {
		return err
	}
	start := time.Now()
	if err = fileutil.Fsync(w.dirFile); err != nil {
		return err
	}
	walFsyncSec.Observe(time.Since(start).Seconds())

	// reopen newTail with its new path so calls to Name() match the wal filename format
	newTail.Close()

	if newTail, err = fileutil.LockFile(fpath, os.O_WRONLY, fileutil.PrivateFileMode); err != nil {
		return err
	}
	if _, err = newTail.Seek(off, io.SeekStart); err != nil {
		return err
	}

	w.locks[len(w.locks)-1] = newTail

	prevCrc = w.encoder.crc.Sum32()
	w.encoder, err = newFileEncoder(w.tail().File, prevCrc)
	if err != nil {
		return err
	}

	w.lg.Info("created a new WAL segment", zap.String("path", fpath))
	return nil
}

````

`cut` 在满足切段条件时执行：先对当前 tail 做 `Truncate` 与 `sync` 固定写入位置，然后用 `walName(seq+1, enti+1)` 生成新段文件名，创建新文件并写入 `Crc`、`Metadata` 与 `State` 记录（保证新段自描述且能独立解码），执行 `sync`、关闭旧文件、`os.Rename` 到最终名称，并对所在目录执行 `Fsync` 使目录项落盘；失败路径会清理新建临时文件并返回错误，成功则更新 `w.tail` 与编码器。切分阈值由 `SegmentSizeBytes` 控制，因此段文件按 `seq` 单调递增、文件名编码段序号与首批 entry 索引。`cut` 的多步 `sync`+`rename`+目录 fsync 顺序是掉电后仍能识别完整段文件的关键。

### 13. SaveSnapshot：校验、序列化与单条写入

原文件 `server/storage/wal/wal.go` L1039-1061：
````
func (w *WAL) SaveSnapshot(e *walpb.Snapshot) error {
	if e == nil {
		return errors.New("snapshot is nil")
	}
	if err := walpb.ValidateSnapshotForWrite(e); err != nil {
		return err
	}

	b := pbutil.MustMarshalMessage(e)

	w.mu.Lock()
	defer w.mu.Unlock()

	rec := &walpb.Record{Type: new(SnapshotType), Data: b}
	if err := w.encoder.encode(rec); err != nil {
		return err
	}
	// update enti only when snapshot is ahead of last index
	if w.enti < e.GetIndex() {
		w.enti = e.GetIndex()
	}
	return w.sync()
}
````

`SaveSnapshot(e *walpb.Snapshot)` 在 `e == nil` 时直接返回 nil；否则先 `ValidateSnapshotForWrite(e)` 校验快照字段（如 index 与 term 的合法性），通过后 `e.Marshal()` 序列化，再用 `w.encoder.encode(&walpb.Record{Type: SnapshotType, Data: d})` 写入一条记录；写入成功后更新 `enti`（当前段首 entry 索引）并调用 `w.sync()`。如果编码或同步失败则向上返回错误。该函数只写 WAL 的一行快照标记，不负责保存 raft 快照文件本身（那由 `snapshotter` 完成）；快照文件与 WAL 快照标记、以及后端数据库快照三者需要配套，才能通过 `ReadAll`/`Verify` 的匹配检查。

### 14. Decoder 接口、偏移状态与构造器

原文件 `server/storage/wal/decoder.go` L34-87：
````
const minSectorSize = 512

// frameSizeBytes is frame size in bytes, including record size and padding size.
const frameSizeBytes = 8

type Decoder interface {
	Decode(rec *walpb.Record) error
	LastOffset() int64
	LastCRC() uint32
	UpdateCRC(prevCrc uint32)
}

type decoder struct {
	mu  sync.Mutex
	brs []*fileutil.FileBufReader

	// lastValidOff file offset following the last valid decoded record
	lastValidOff int64
	crc          hash.Hash32

	// continueOnCrcError - causes the decoder to continue working even in case of crc mismatch.
	// This is a desired mode for tools performing inspection of the corrupted WAL logs.
	// See comments on 'Decode' method for semantic.
	continueOnCrcError bool
}

func NewDecoderAdvanced(continueOnCrcError bool, r ...fileutil.FileReader) Decoder {
	readers := make([]*fileutil.FileBufReader, len(r))
	for i := range r {
		readers[i] = fileutil.NewFileBufReader(r[i])
	}
	return &decoder{
		brs:                readers,
		crc:                crc.New(0, crcTable),
		continueOnCrcError: continueOnCrcError,
	}
}

func NewDecoder(r ...fileutil.FileReader) Decoder {
	return NewDecoderAdvanced(false, r...)
}

// Decode reads the next record out of the file.
// In the success path, fills 'rec' and returns nil.
// When it fails, it returns err and usually resets 'rec' to the defaults.
// When continueOnCrcError is set, the method may return ErrUnexpectedEOF or ErrCRCMismatch, but preserve the read
// (potentially corrupted) record content.
func (d *decoder) Decode(rec *walpb.Record) error {
	rec.Reset()
	d.mu.Lock()
	defer d.mu.Unlock()
	return d.decodeRecord(rec)
}

````

`minSectorSize = 512` 与 `frameSizeBytes = 8` 是帧解析的基础常量。`Decoder` 接口暴露 `Decode(*walpb.Record) error`、`LastCRC()`、`LastOffset()` 与 `UpdateCRC(prevCrc)`。`decoder` 结构保存 `lastValidOff`（最后有效偏移）、`crc`、`continueOnCrcError`、文件读取器切片与当前索引；`NewDecoderAdvanced(continueOnCrcError, r...)` 允许调用方选择遇到 CRC 错误是否继续，`NewDecoder` 则以 `continueOnCrcError=false` 调用它。`Decode` 直接转发到 `decodeRecord(rec)`。`lastValidOff` 是后续 `ReadAll` 在写模式截断尾部的依据，`UpdateCRC` 供校验其它记录后恢复 CRC 状态。

### 15. decodeRecord：帧长度、上限检查、损坏判定与 CRC 校验

原文件 `server/storage/wal/decoder.go` L88-155：
````
func (d *decoder) decodeRecord(rec *walpb.Record) error {
	if len(d.brs) == 0 {
		return io.EOF
	}

	fileBufReader := d.brs[0]
	l, err := readInt64(fileBufReader)
	if errors.Is(err, io.EOF) || (err == nil && l == 0) {
		// hit end of file or preallocated space
		d.brs = d.brs[1:]
		if len(d.brs) == 0 {
			return io.EOF
		}
		d.lastValidOff = 0
		return d.decodeRecord(rec)
	}
	if err != nil {
		return err
	}

	recBytes, padBytes := decodeFrameSize(l)
	// The length of current WAL entry must be less than the remaining file size.
	maxEntryLimit := fileBufReader.FileInfo().Size() - d.lastValidOff - padBytes
	if recBytes > maxEntryLimit {
		return fmt.Errorf("%w: [wal] max entry size limit exceeded when reading %q, recBytes: %d, fileSize(%d) - offset(%d) - padBytes(%d) = entryLimit(%d)",
			io.ErrUnexpectedEOF, fileBufReader.FileInfo().Name(), recBytes, fileBufReader.FileInfo().Size(), d.lastValidOff, padBytes, maxEntryLimit)
	}

	data := make([]byte, recBytes+padBytes)
	if _, err = io.ReadFull(fileBufReader, data); err != nil {
		// ReadFull returns io.EOF only if no bytes were read
		// the decoder should treat this as an ErrUnexpectedEOF instead.
		if errors.Is(err, io.EOF) {
			err = io.ErrUnexpectedEOF
		}
		return err
	}
	if err := proto.Unmarshal(data[:recBytes], rec); err != nil {
		if d.isTornEntry(data) {
			return io.ErrUnexpectedEOF
		}
		return err
	}

	// skip crc checking if the record type is CrcType
	if rec.GetType() != CrcType {
		_, err := d.crc.Write(rec.Data)
		if err != nil {
			return err
		}
		if err := rec.Validate(d.crc.Sum32()); err != nil {
			if !d.continueOnCrcError {
				rec.Reset()
			} else {
				// If we continue, we want to update lastValidOff, such that following errors are consistent
				defer func() { d.lastValidOff += frameSizeBytes + recBytes + padBytes }()
			}

			if d.isTornEntry(data) {
				return fmt.Errorf("%w: in file '%s' at position: %d", io.ErrUnexpectedEOF, fileBufReader.FileInfo().Name(), d.lastValidOff)
			}
			return fmt.Errorf("%w: in file '%s' at position: %d", err, fileBufReader.FileInfo().Name(), d.lastValidOff)
		}
	}
	// record decoded as valid; point last valid offset to end of record
	d.lastValidOff += frameSizeBytes + recBytes + padBytes
	return nil
}
````

`decodeRecord` 先从当前文件读取 8 字节长度字段（`readInt64`）：读不到（`EOF`）或长度为 0 时切换到下一个文件；随后 `decodeFrameSize` 把长度拆成记录字节数与填充字节数，若记录字节数超过上限（`maxEntryLimit`，约 10MB），记录 `[wal] max entry size limit exceeded...` 文本并返回 `io.ErrUnexpectedEOF`（表明是撕裂写入）。然后分配缓冲并 `ReadFull` 读满记录体；`proto.Unmarshal` 失败时调用 `isTornEntry` 判断是否为撕裂写：是则返回 `io.ErrUnexpectedEOF`，否则返回 `ErrCRCMismatch`（带文件名与偏移）。对非 `CrcType` 记录调用 `rec.Validate(d.crc)` 校验 CRC：失败时若 `continueOnCrcError` 为真则返回 `io.ErrUnexpectedEOF`（允许继续读后续记录），否则返回带文件名与位置的 `ErrCRCMismatch`。校验通过后更新 `d.lastValidOff` 并跳过填充字节。这种“长度上限 + 撕裂写扇区检查 + CRC”的组合决定了 WAL 尾部损坏时是当作可截断的 EOF 还是硬错误。

### 16. isTornEntry：按 512 字节扇区检查全零块

原文件 `server/storage/wal/decoder.go` L170-203：
````
func (d *decoder) isTornEntry(data []byte) bool {
	if len(d.brs) != 1 {
		return false
	}

	fileOff := d.lastValidOff + frameSizeBytes
	curOff := 0
	var chunks [][]byte
	// split data on sector boundaries
	for curOff < len(data) {
		chunkLen := int(minSectorSize - (fileOff % minSectorSize))
		if chunkLen > len(data)-curOff {
			chunkLen = len(data) - curOff
		}
		chunks = append(chunks, data[curOff:curOff+chunkLen])
		fileOff += int64(chunkLen)
		curOff += chunkLen
	}

	// if any data for a sector chunk is all 0, it's a torn write
	for _, sect := range chunks {
		isZero := true
		for _, v := range sect {
			if v != 0 {
				isZero = false
				break
			}
		}
		if isZero {
			return true
		}
	}
	return false
}
````

`isTornEntry` 收到读取/反序列化失败的数据切片后，按 `minSectorSize`（512 字节）把数据切成扇区逐块检查：如果某个扇区全部字节都是 0，就认为该记录处于一次未完成写入（torn write）的扇区中，返回 true；如果所有扇区都含有非零字节，返回 false。调用方据此区分“尾部撕裂写”（可视为 `io.ErrUnexpectedEOF` 被容忍或修复）与“内容确实损坏”（返回 `ErrCRCMismatch`）。这里的假定是文件系统按扇区写入且未落盘的扇区可能保持零值；对 `wal` 修复工具或解码器行为来说，全零扇区检测是避免把断电导致的半写记录误判为恶意/介质损坏的关键启发式。

## 三、快照持久化与 Raft HTTP 传输

### 17. Snapshotter 常量、错误与目录结构

原文件 `server/etcdserver/api/snap/snapshotter.go` L40-70：
````
const snapSuffix = ".snap"

var (
	ErrNoSnapshot    = errors.New("snap: no available snapshot")
	ErrEmptySnapshot = errors.New("snap: empty snapshot")
	ErrCRCMismatch   = errors.New("snap: crc mismatch")
	crcTable         = crc32.MakeTable(crc32.Castagnoli)

	// A map of valid files that can be present in the snap folder.
	validFiles = map[string]bool{
		"db": true,
	}
)

type Snapshotter struct {
	lg       *zap.Logger
	dir      string
	fsyncDir func(string) error
}

func New(lg *zap.Logger, dir string) *Snapshotter {
	if lg == nil {
		lg = zap.NewNop()
	}
	return &Snapshotter{
		lg:       lg,
		dir:      dir,
		fsyncDir: fsyncSnapDir,
	}
}

````

常量 `snapSuffix = ".snap"` 是快照文件后缀。错误变量包括 `ErrNoSnapshot`、`ErrEmptySnapshot` 与 `ErrCRCMismatch`；`crcTable` 使用 Castagnoli 多项式（与 WAL CRC 表一致）；`validFiles` 只包含 `"db"` 这一合法文件名。`Snapshotter` 结构保存 logger 与快照目录，`New(lg, dir)` 构造实例。快照目录中的 `.snap` 文件通过文件名中的 term 与 index 排序，配套的 `db` 快照数据库文件也受 `validFiles` 与清理逻辑管理。理解这些常量是判断“目录里哪些文件会被当作快照加载、哪些会被清理或告警”的前提。

### 18. SaveSnap 与 save：文件名、双层封装与 CRC 写入

原文件 `server/etcdserver/api/snap/snapshotter.go` L72-109：
````
func (s *Snapshotter) SaveSnap(snapshot *raftpb.Snapshot) error {
	if raft.IsEmptySnap(snapshot) {
		return nil
	}
	return s.save(snapshot)
}

func (s *Snapshotter) save(snapshot *raftpb.Snapshot) error {
	start := time.Now()

	fname := fmt.Sprintf("%016x-%016x%s", snapshot.Metadata.GetTerm(), snapshot.Metadata.GetIndex(), snapSuffix)
	b := pbutil.MustMarshalMessage(snapshot)
	crc := crc32.Update(0, crcTable, b)
	snap := snappb.Snapshot{Crc: &crc, Data: b}
	d, err := proto.Marshal(&snap)
	if err != nil {
		return err
	}
	snapMarshallingSec.Observe(time.Since(start).Seconds())

	spath := filepath.Join(s.dir, fname)

	fsyncStart := time.Now()
	err = pioutil.WriteAndSyncFile(spath, d, 0o666)
	snapFsyncSec.Observe(time.Since(fsyncStart).Seconds())

	if err != nil {
		s.lg.Warn("failed to write a snap file", zap.String("path", spath), zap.Error(err))
		rerr := os.Remove(spath)
		if rerr != nil {
			s.lg.Warn("failed to remove a broken snap file", zap.String("path", spath), zap.Error(rerr))
		}
		return err
	}

	snapSaveSec.Observe(time.Since(start).Seconds())
	return nil
}
````

`SaveSnap` 对空快照（`snapshot == nil` 或 `snapshot.Metadata == nil` 一类空值）直接忽略，否则调用 `save`。`save` 用 `fmt.Sprintf("%016x-%016x%s", term, index, snapSuffix)` 生成 `%016x-%016x.snap` 形式的文件名；先把 `raftpb.Snapshot` 序列化，计算 `crc32.Checksum(data, crcTable)`，再把 `snappb.Snapshot{Data: data, Crc: crc}` 序列化；随后通过临时文件 + `WriteAndSyncFile` + rename 的方式落盘（失败时 warn `failed to write a snap file`，清理临时文件失败时 warn `failed to remove a broken snap file`），成功后把文件名加入内存缓存。文件名把 term 与 index 直接编码进文件，目录按字典序倒排即可得到“最新快照”；load 时的 CRC 校验依赖这里写入的 `snappb.Snapshot` 外层封装。

### 19. Read：两层反序列化、空快照与 CRC 不符

原文件 `server/etcdserver/api/snap/snapshotter.go` L160-200：
````
func Read(lg *zap.Logger, snapname string) (*raftpb.Snapshot, error) {
	verify.Assert(lg != nil, "the logger should not be nil")
	b, err := os.ReadFile(snapname)
	if err != nil {
		lg.Warn("failed to read a snap file", zap.String("path", snapname), zap.Error(err))
		return nil, err
	}

	if len(b) == 0 {
		lg.Warn("failed to read empty snapshot file", zap.String("path", snapname))
		return nil, ErrEmptySnapshot
	}

	var serializedSnap snappb.Snapshot
	if err = proto.Unmarshal(b, &serializedSnap); err != nil {
		lg.Warn("failed to unmarshal snappb.Snapshot", zap.String("path", snapname), zap.Error(err))
		return nil, err
	}

	if len(serializedSnap.Data) == 0 || serializedSnap.GetCrc() == 0 {
		lg.Warn("failed to read empty snapshot data", zap.String("path", snapname))
		return nil, ErrEmptySnapshot
	}

	crc := crc32.Update(0, crcTable, serializedSnap.Data)
	if crc != serializedSnap.GetCrc() {
		lg.Warn("snap file is corrupt",
			zap.String("path", snapname),
			zap.Uint32("prev-crc", serializedSnap.GetCrc()),
			zap.Uint32("new-crc", crc),
		)
		return nil, ErrCRCMismatch
	}

	var snap raftpb.Snapshot
	if err = proto.Unmarshal(serializedSnap.Data, &snap); err != nil {
		lg.Warn("failed to unmarshal raftpb.Snapshot", zap.String("path", snapname), zap.Error(err))
		return nil, err
	}
	return &snap, nil
}
````

`Read(lg, snapname)` 读取整个 `.snap` 文件字节；长度为 0 返回 `ErrEmptySnapshot`。先把数据反序列化为 `snappb.Snapshot`，失败记录 warn `failed to read a snap file` 并返回错误；若内层 `Data` 为空或 `Crc == 0` 返回 `ErrEmptySnapshot`；然后用 Castagnoli 表计算 `crc32.Checksum(snapshot.Data, crcTable)`，与 `snapshot.Crc` 比较，不等时记录 warn `snap file is corrupt`（携带文件名、期望 CRC 与实际 CRC）并返回 `ErrCRCMismatch`；最后把 `snapshot.Data` 反序列化为 `raftpb.Snapshot`，失败记录 warn `failed to unmarshal raftpb.Snapshot` 并返回错误。这个顺序把“空文件、外层格式坏、空载荷/缺 CRC、CRC 不符、内层 raft 快照坏”分别映射到不同的错误与日志。

### 20. 快照目录扫描、后缀过滤与清理

原文件 `server/etcdserver/api/snap/snapshotter.go` L202-257：
````
// snapNames returns the filename of the snapshots in logical time order (from newest to oldest).
// If there is no available snapshots, an ErrNoSnapshot will be returned.
func (s *Snapshotter) snapNames() ([]string, error) {
	dir, err := os.Open(s.dir)
	if err != nil {
		return nil, err
	}
	defer dir.Close()
	names, err := dir.Readdirnames(-1)
	if err != nil {
		return nil, err
	}
	filenames, err := s.cleanupSnapdir(names)
	if err != nil {
		return nil, err
	}
	snaps := s.checkSuffix(filenames)
	if len(snaps) == 0 {
		return nil, ErrNoSnapshot
	}
	sort.Sort(sort.Reverse(sort.StringSlice(snaps)))
	return snaps, nil
}

func (s *Snapshotter) checkSuffix(names []string) []string {
	var snaps []string
	for i := range names {
		if strings.HasSuffix(names[i], snapSuffix) {
			snaps = append(snaps, names[i])
		} else {
			// If we find a file which is not a snapshot then check if it's
			// a valid file. If not throw out a warning.
			if _, ok := validFiles[names[i]]; !ok {
				s.lg.Warn("found unexpected non-snap file; skipping", zap.String("path", names[i]))
			}
		}
	}
	return snaps
}

// cleanupSnapdir removes any files that should not be in the snapshot directory:
// - db.tmp prefixed files that can be orphaned by defragmentation
func (s *Snapshotter) cleanupSnapdir(filenames []string) (names []string, err error) {
	names = make([]string, 0, len(filenames))
	for _, filename := range filenames {
		if strings.HasPrefix(filename, "db.tmp") {
			s.lg.Info("found orphaned defragmentation file; deleting", zap.String("path", filename))
			if rmErr := os.Remove(filepath.Join(s.dir, filename)); rmErr != nil && !os.IsNotExist(rmErr) {
				return names, fmt.Errorf("failed to remove orphaned .snap.db file %s: %w", filename, rmErr)
			}
		} else {
			names = append(names, filename)
		}
	}
	return names, nil
}
````

`snapNames` 打开快照目录并读取目录项，调用 `checkSuffix` 过滤文件名；`checkSuffix` 对不以 `.snap` 结尾的文件记录 warn `found unexpected non-snap file; skipping` 并跳过，只保留 `.snap` 文件；随后按文件名排序（文件名以十六进制 term-index 补零，字典序即时间序）。`cleanupSnapdir` 会删除遗留的 `db.tmp*` 临时快照数据库文件（只清理临时前缀），并返回剩余有效名称。这些函数共同保证 `Load` 只会加载完整 `.snap` 文件，坏文件或临时文件不会干扰“最新快照”的选择；同时目录中出现异常后缀文件会在日志中留下 `found unexpected non-snap file; skipping` 记录。

### 21. raft HTTP 传输常量、路径前缀与限制字节

原文件 `server/etcdserver/api/rafthttp/http.go` L38-66：
````
const (
	// connReadLimitByte limits the number of bytes
	// a single read can read out.
	//
	// 64KB should be large enough for not causing
	// throughput bottleneck as well as small enough
	// for not causing a read timeout.
	connReadLimitByte = 64 * 1024

	// snapshotLimitByte limits the size of the raft snapshot *message*
	// (metadata plus the small membership blob embedded in
	// raftpb.Snapshot.Data). It does NOT bound the actual database
	// snapshot, which is streamed separately as the rest of the request
	// body (see snapshotHandler.ServeHTTP and SaveDBFrom) and can be
	// arbitrarily large. 64MB leaves generous headroom over realistic
	// envelope sizes while avoiding a huge allocation from a corrupt or
	// malicious length prefix.
	snapshotLimitByte = 64 * 1024 * 1024
)

var (
	RaftPrefix         = "/raft"
	ProbingPrefix      = path.Join(RaftPrefix, "probing")
	RaftStreamPrefix   = path.Join(RaftPrefix, "stream")
	RaftSnapshotPrefix = path.Join(RaftPrefix, "snapshot")

	errIncompatibleVersion = errors.New("incompatible version")
	ErrClusterIDMismatch   = errors.New("cluster ID mismatch")
)
````

常量定义：`connReadLimitByte = 64 * 1024` 是普通 Raft 消息请求体的读取上限，`snapshotLimitByte = 64 * 1024 * 1024` 是快照消息外层消息（envelope）的解析上限（注释明确它不限制后续数据库流大小）。变量定义路径前缀 `RaftPrefix = "/raft"`、`ProbingPrefix`、`RaftStreamPrefix`、`RaftSnapshotPrefix`，以及错误 `errIncompatibleVersion`（`incompatible version`）与 `ErrClusterIDMismatch`。这些上限与路径是识别成员间流量类型的基础：`/raft` 下的 pipeline 消息受 64KB 限制，快照接收的消息解码头受 64MB 限制，但数据库本体通过流式方式写入磁盘，不受 `snapshotLimitByte` 限制。

### 22. pipelineHandler：方法、集群 ID、兼容性与 64KB 限读

原文件 `server/etcdserver/api/rafthttp/http.go` L103-147：
````
func (h *pipelineHandler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		w.Header().Set("Allow", "POST")
		http.Error(w, "Method Not Allowed", http.StatusMethodNotAllowed)
		return
	}

	w.Header().Set("X-Etcd-Cluster-ID", h.cid.String())

	if err := checkClusterCompatibilityFromHeader(h.lg, h.localID, r.Header, h.cid); err != nil {
		http.Error(w, err.Error(), http.StatusPreconditionFailed)
		return
	}

	addRemoteFromRequest(h.tr, r)

	// Limit the data size that could be read from the request body, which ensures that read from
	// connection will not time out accidentally due to possible blocking in underlying implementation.
	limitedr := pioutil.NewLimitedBufferReader(r.Body, connReadLimitByte)
	b, err := io.ReadAll(limitedr)
	if err != nil {
		h.lg.Warn(
			"failed to read Raft message",
			zap.String("local-member-id", h.localID.String()),
			zap.Error(err),
		)
		http.Error(w, "error reading raft message", http.StatusBadRequest)
		recvFailures.WithLabelValues(r.RemoteAddr).Inc()
		return
	}

	var m raftpb.Message
	if err := proto.Unmarshal(b, &m); err != nil {
		h.lg.Warn(
			"failed to unmarshal Raft message",
			zap.String("local-member-id", h.localID.String()),
			zap.Error(err),
		)
		http.Error(w, "error unmarshalling raft message", http.StatusBadRequest)
		recvFailures.WithLabelValues(r.RemoteAddr).Inc()
		return
	}

	receivedBytes.WithLabelValues(types.ID(m.GetFrom()).String()).Add(float64(len(b)))

````

`pipelineHandler.ServeHTTP` 首先拒绝非 `POST` 请求（返回 405）；然后校验 `X-Etcd-Cluster-ID` 请求头，调用 `checkClusterCompatibilityFromHeader` 检查集群 ID 与版本兼容性，不通过时返回 412；通过后 `addRemoteFromRequest` 记录对端信息。读取请求体时用 `NewLimitedBufferReader(r.Body, connReadLimitByte)` 将读取限制在 64KB，`ReadAll` 失败记录 warn `failed to read Raft message` 并递增 `recvFailures` 指标后返回。随后 `proto.Unmarshal` 为 `raftpb.Message`，失败记录 warn `failed to unmarshal Raft message` 并再次递增 `recvFailures`。成功后上报 `receivedBytes` 指标并把消息交给 Raft 处理。两条 warn 日志与 `recvFailures` 是节点收到畸形或超限 Raft 消息的直接证据；具体解析细节在 `server/etcdserver/api/rafthttp/http.go` 的后续行与 `stream.go` 中。

### 23. snapshotHandler：外层消息解码、类型校验与数据库流式保存

原文件 `server/etcdserver/api/rafthttp/http.go` L208-306：
````
func (h *snapshotHandler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	start := time.Now()

	if r.Method != http.MethodPost {
		w.Header().Set("Allow", "POST")
		http.Error(w, "Method Not Allowed", http.StatusMethodNotAllowed)
		snapshotReceiveFailures.WithLabelValues(unknownSnapshotSender).Inc()
		return
	}

	w.Header().Set("X-Etcd-Cluster-ID", h.cid.String())

	if err := checkClusterCompatibilityFromHeader(h.lg, h.localID, r.Header, h.cid); err != nil {
		http.Error(w, err.Error(), http.StatusPreconditionFailed)
		snapshotReceiveFailures.WithLabelValues(unknownSnapshotSender).Inc()
		return
	}

	addRemoteFromRequest(h.tr, r)

	dec := &messageDecoder{r: r.Body}
	// This only decodes the raft message envelope; the actual database
	// snapshot bytes that follow in the body are read separately below
	// via h.snapshotter.SaveDBFrom and are not subject to this limit.
	m, err := dec.decodeLimit(snapshotLimitByte)
	from := types.ID(m.GetFrom()).String()
	if err != nil {
		msg := fmt.Sprintf("failed to decode raft message (%v)", err)
		h.lg.Warn(
			"failed to decode Raft message",
			zap.String("local-member-id", h.localID.String()),
			zap.String("remote-snapshot-sender-id", from),
			zap.Error(err),
		)
		http.Error(w, msg, http.StatusBadRequest)
		recvFailures.WithLabelValues(r.RemoteAddr).Inc()
		snapshotReceiveFailures.WithLabelValues(from).Inc()
		return
	}

	msgSize := proto.Size(m)
	receivedBytes.WithLabelValues(from).Add(float64(msgSize))

	if m.GetType() != raftpb.MsgSnap {
		h.lg.Warn(
			"unexpected Raft message type",
			zap.String("local-member-id", h.localID.String()),
			zap.String("remote-snapshot-sender-id", from),
			zap.String("message-type", m.GetType().String()),
		)
		http.Error(w, "wrong raft message type", http.StatusBadRequest)
		snapshotReceiveFailures.WithLabelValues(from).Inc()
		return
	}

	snapshotReceiveInflights.WithLabelValues(from).Inc()
	defer func() {
		snapshotReceiveInflights.WithLabelValues(from).Dec()
	}()

	h.lg.Info(
		"receiving database snapshot",
		zap.String("local-member-id", h.localID.String()),
		zap.String("remote-snapshot-sender-id", from),
		zap.Uint64("incoming-snapshot-index", m.Snapshot.Metadata.GetIndex()),
		zap.Int("incoming-snapshot-message-size-bytes", msgSize),
		zap.String("incoming-snapshot-message-size", humanize.Bytes(uint64(msgSize))),
	)

	// save incoming database snapshot.

	n, err := h.snapshotter.SaveDBFrom(r.Body, m.Snapshot.Metadata.GetIndex())
	if err != nil {
		msg := fmt.Sprintf("failed to save KV snapshot (%v)", err)
		h.lg.Warn(
			"failed to save incoming database snapshot",
			zap.String("local-member-id", h.localID.String()),
			zap.String("remote-snapshot-sender-id", from),
			zap.Uint64("incoming-snapshot-index", m.Snapshot.Metadata.GetIndex()),
			zap.Error(err),
		)
		http.Error(w, msg, http.StatusInternalServerError)
		snapshotReceiveFailures.WithLabelValues(from).Inc()
		return
	}

	receivedBytes.WithLabelValues(from).Add(float64(n))

	downloadTook := time.Since(start)
	h.lg.Info(
		"received and saved database snapshot",
		zap.String("local-member-id", h.localID.String()),
		zap.String("remote-snapshot-sender-id", from),
		zap.Uint64("incoming-snapshot-index", m.Snapshot.Metadata.GetIndex()),
		zap.Int64("incoming-snapshot-size-bytes", n),
		zap.String("incoming-snapshot-size", humanize.Bytes(uint64(n))),
		zap.String("download-took", downloadTook.String()),
	)

````

`snapshotHandler.ServeHTTP` 要求 `POST`，校验集群 ID 与协议兼容性，并记录对端。随后创建 `messageDecoder` 并调用 `decodeLimit(snapshotLimitByte)`，只解码消息头部（即外层 envelope），失败记录 warn `failed to decode Raft message` 返回 400；若 `m.Type != raftpb.MsgSnap` 则记录 warn `unexpected Raft message type` 返回 400。接着递增 `snapshotReceiveInflights` 指标，记录 info `receiving database snapshot`，调用 `SaveDBFrom(r.Body, m.Snapshot.Metadata.Index)` 把请求体剩余字节作为数据库快照直接落盘；失败记录 warn `failed to save incoming database snapshot` 并返回 500。成功时记录 info `received and saved database snapshot`（带 download-took 与大小字段），随后把消息交给 Raft 并返回 204。这里的 `decodeLimit` 只限制外层消息；数据库流由 `SaveDBFrom` 按流接收，正是前一节选注释所说的边界。

### 24. streamHandler：流式路径、版本头与 from 成员 ID 解析

原文件 `server/etcdserver/api/rafthttp/http.go` L360-402：
````
func (h *streamHandler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		w.Header().Set("Allow", "GET")
		http.Error(w, "Method Not Allowed", http.StatusMethodNotAllowed)
		return
	}

	w.Header().Set("X-Server-Version", version.Version)
	w.Header().Set("X-Etcd-Cluster-ID", h.cid.String())

	if err := checkClusterCompatibilityFromHeader(h.lg, h.tr.ID, r.Header, h.cid); err != nil {
		http.Error(w, err.Error(), http.StatusPreconditionFailed)
		return
	}

	var t streamType
	switch path.Dir(r.URL.Path) {
	case streamTypeMsgAppV2.endpoint(h.lg):
		t = streamTypeMsgAppV2
	case streamTypeMessage.endpoint(h.lg):
		t = streamTypeMessage
	default:
		h.lg.Debug(
			"ignored unexpected streaming request path",
			zap.String("local-member-id", h.tr.ID.String()),
			zap.String("remote-peer-id-stream-handler", h.id.String()),
			zap.String("path", r.URL.Path),
		)
		http.Error(w, "invalid path", http.StatusNotFound)
		return
	}

	fromStr := path.Base(r.URL.Path)
	from, err := types.IDFromString(fromStr)
	if err != nil {
		h.lg.Warn(
			"failed to parse path into ID",
			zap.String("local-member-id", h.tr.ID.String()),
			zap.String("remote-peer-id-stream-handler", h.id.String()),
			zap.String("path", fromStr),
			zap.Error(err),
		)
		http.Error(w, "invalid from", http.StatusNotFound)
````

`streamHandler.ServeHTTP` 只接受 `GET`（其它方法返回 405）；设置 `X-Server-Version` 与 `X-Etcd-Cluster-ID` 等响应/请求头信息并执行集群兼容性检查；随后解析 URL 路径，要求路径是 `msgapp` 或 `message` 两种 stream endpoint 之一，否则返回 404。路径中携带的 `from` 字段需能解析成成员 ID，解析失败时记录 warn `failed to parse path into ID` 并返回 404。这里的 endpoint 与 `stream.go` 中的 `streamTypeMsgAppV2 = "msgappv2"`、`streamTypeMessage = "message"` 对应：前者传输 MsgApp 流，后者传输普通消息流。长连接建立后双方通过 `linkHeartbeatMessage` 保活；`streamHandler` 的严格路径与 ID 校验使伪造或错配的流请求无法建立。
