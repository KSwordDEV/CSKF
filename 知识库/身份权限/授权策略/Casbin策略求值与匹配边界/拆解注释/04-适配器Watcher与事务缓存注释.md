# 适配器、Watcher 与事务缓存逐段注释

边界声明：本文仅基于固定提交的静态阅读与源码文本分析；未安装 Casbin 或其依赖，未编译、未启动上游程序，未执行任何命令、求值、测试或网络访问，所有结论均未实测。

本文围绕 策略序列化、文件/字符串适配器、决策缓存、同步封装、事务缓冲与日志，对 `persist/`、`enforcer_cached.go`、`enforcer_synced.go`、事务文件与 `log/`、`util_log.go`、`typed_name.go` 下节选 27 处上游源码并逐段说明；按主题分为 4 个二级小节，每处节选使用从 1 连续编号的三级标题，标题下先给出原文标记行与代码围栏，再以中文段落讲解。所示为固定提交对象库中的原始行，节选范围已避开上游含占位标记的行；行号均按归档文件从 1 开始计数。

每个主题使用 `## 一、…` 形式的二级标题；每处节选使用 `### N. …` 三级标题并全篇连续编号，标题下为 `原文件` 加反引号包围的仓库相对路径与行号闭区间，下一行紧接代码围栏与原文，围栏后空一行附中文注释。围栏长度按节选内容中可能出现的反引号串自动加长，保证原文中的反引号不被误判为围栏结束。

返回 [专题 README](../README.md) 与 [拆解注释索引](README.md)。

## 一、持久化接口、适配器与 Watcher

### 1. LoadPolicyLine 与 PolicyLineToCsv 的 CSV 往返

原文件 `persist/adapter.go` L30-80：
```go
// LoadPolicyLine loads a text line as a policy rule to model.
func LoadPolicyLine(line string, m model.Model) error {
	if line == "" || strings.HasPrefix(line, "#") {
		return nil
	}

	r := csv.NewReader(strings.NewReader(line))
	r.Comma = ','
	r.Comment = '#'
	r.TrimLeadingSpace = true

	tokens, err := r.Read()
	if err != nil {
		return err
	}

	return LoadPolicyArray(tokens, m)
}

// PolicyLineToCsv serializes a policy type and its rule fields into a CSV-safe line.
// Fields are separated by ", " to match the conventional layout of Casbin policy
// files, which LoadPolicyLine accepts because its reader trims leading spaces.
// Fields containing commas are properly quoted so the line can be round-tripped
// through LoadPolicyLine without corruption. Fields containing a line break are
// rejected, because policy lines are loaded one physical line at a time.
func PolicyLineToCsv(ptype string, rule []string) (string, error) {
	record := append([]string{ptype}, rule...)

	// Each field is written as its own single-field record so that the standard
	// library decides on quoting, then the fields are joined with ", ".
	var buf bytes.Buffer
	w := csv.NewWriter(&buf)
	fields := make([]string, 0, len(record))
	for _, field := range record {
		if strings.Contains(field, "\n") {
			return "", fmt.Errorf("invalid policy field %q: line breaks are not allowed", field)
		}

		buf.Reset()
		if err := w.Write([]string{field}); err != nil {
			return "", err
		}
		w.Flush()
		if err := w.Error(); err != nil {
			return "", err
		}
		fields = append(fields, strings.TrimRight(buf.String(), "\r\n"))
	}

	return strings.Join(fields, ", "), nil
}
```

`LoadPolicyLine` 跳过空行与 `#` 开头行，用标准 CSV 读取器按逗号切分并允许行首空白，随后交给数组加载函数；`PolicyLineToCsv` 对每个字段单独写一个 CSV 记录并去掉换行，再以 `", "` 拼接，从而自动为含逗号的字段加引号；字段含有换行符时返回 `line breaks are not allowed`。

### 2. LoadPolicyArray 去重与 Adapter 接口

原文件 `persist/adapter.go` L82-121：
```go
// LoadPolicyArray loads a policy rule to model.
func LoadPolicyArray(rule []string, m model.Model) error {
	if len(rule) == 0 || rule[0] == "" {
		return errors.New("invalid policy rule: missing policy type")
	}

	key := rule[0]
	sec := key[:1]
	ok, err := m.HasPolicyEx(sec, key, rule[1:])
	if err != nil {
		return err
	}
	if ok {
		return nil // skip duplicated policy
	}

	err = m.AddPolicy(sec, key, rule[1:])
	if err != nil {
		return err
	}

	return nil
}

// Adapter is the interface for Casbin adapters.
type Adapter interface {
	// LoadPolicy loads all policy rules from the storage.
	LoadPolicy(model model.Model) error
	// SavePolicy saves all policy rules to the storage.
	SavePolicy(model model.Model) error

	// AddPolicy adds a policy rule to the storage.
	// This is part of the Auto-Save feature.
	AddPolicy(sec string, ptype string, rule []string) error
	// RemovePolicy removes a policy rule from the storage.
	// This is part of the Auto-Save feature.
	RemovePolicy(sec string, ptype string, rule []string) error
	// RemoveFilteredPolicy removes policy rules that match the filter from the storage.
	// This is part of the Auto-Save feature.
	RemoveFilteredPolicy(sec string, ptype string, fieldIndex int, fieldValues ...string) error
```

`LoadPolicyArray` 要求首列非空，把首列作为策略类型键、首字符作为节名，先以 `HasPolicyEx` 校验长度并跳过重复规则，再添加进模型。`Adapter` 接口规定加载、保存、单条增删与过滤删除五个方法，适配器可以选择对未实现方法返回 `not implemented`，由 Enforcer 在内部 API 层忽略该错误文本。

### 3. FilteredAdapter 接口与过滤状态

原文件 `persist/adapter_filtered.go` L24-32：
```go
// FilteredAdapter is the interface for Casbin adapters supporting filtered policies.
type FilteredAdapter interface {
	Adapter

	// LoadFilteredPolicy loads only policy rules that match the filter.
	LoadFilteredPolicy(model model.Model, filter interface{}) error
	// IsFiltered returns true if the loaded policy has been filtered.
	IsFiltered() bool
}
```

`FilteredAdapter` 在基础 `Adapter` 之上增加 `LoadFilteredPolicy(model, filter interface{})` 与 `IsFiltered() bool`，允许适配器只加载满足过滤条件的子集并报告当前是否处于过滤状态；Enforcer 在初始化时据此跳过全量加载，并拒绝直接保存过滤后的策略。

### 4. WatcherEx 操作级通知接口

原文件 `persist/watcher_ex.go` L22-43：
```go
// WatcherEx is the strengthened Casbin watchers.
type WatcherEx interface {
	Watcher
	// UpdateForAddPolicy calls the update callback of other instances to synchronize their policy.
	// It is called after Enforcer.AddPolicy()
	UpdateForAddPolicy(sec, ptype string, params ...string) error
	// UpdateForRemovePolicy calls the update callback of other instances to synchronize their policy.
	// It is called after Enforcer.RemovePolicy()
	UpdateForRemovePolicy(sec, ptype string, params ...string) error
	// UpdateForRemoveFilteredPolicy calls the update callback of other instances to synchronize their policy.
	// It is called after Enforcer.RemoveFilteredNamedGroupingPolicy()
	UpdateForRemoveFilteredPolicy(sec, ptype string, fieldIndex int, fieldValues ...string) error
	// UpdateForSavePolicy calls the update callback of other instances to synchronize their policy.
	// It is called after Enforcer.RemoveFilteredNamedGroupingPolicy()
	UpdateForSavePolicy(model model.Model) error
	// UpdateForAddPolicies calls the update callback of other instances to synchronize their policy.
	// It is called after Enforcer.AddPolicies()
	UpdateForAddPolicies(sec string, ptype string, rules ...[]string) error
	// UpdateForRemovePolicies calls the update callback of other instances to synchronize their policy.
	// It is called after Enforcer.RemovePolicies()
	UpdateForRemovePolicies(sec string, ptype string, rules ...[]string) error
}
```

`WatcherEx` 在普通 `Watcher` 之上把通知细化为按操作通知：新增单条、删除单条、过滤删除、整表保存、批量新增与批量删除。Enforcer 只有在 watcher 实现此接口时才发送操作级通知，否则退化为无参 `Update()` 通知全量刷新。

### 5. 事务适配器与 PolicyOperation 结构

原文件 `persist/transaction.go` L22-61：
```go
// TransactionalAdapter defines the interface for adapters that support transactions.
// Adapters implementing this interface can participate in Casbin transactions.
type TransactionalAdapter interface {
	Adapter
	// BeginTransaction starts a new transaction and returns a transaction context.
	BeginTransaction(ctx context.Context) (TransactionContext, error)
}

// TransactionContext represents a database transaction context.
// It provides methods to commit or rollback the transaction and get an adapter
// that operates within this transaction.
type TransactionContext interface {
	// Commit commits the transaction.
	Commit() error
	// Rollback rolls back the transaction.
	Rollback() error
	// GetAdapter returns an adapter that operates within this transaction.
	GetAdapter() Adapter
}

// PolicyOperation represents a policy operation that can be buffered in a transaction.
type PolicyOperation struct {
	Type       OperationType // The type of operation (add, remove, update)
	Section    string        // The section of the policy (p, g)
	PolicyType string        // The policy type (p, p2, g, g2, etc.)
	Rules      [][]string    // The policy rules to operate on
	OldRules   [][]string    // For update operations, the old rules to replace
}

// OperationType represents the type of policy operation.
type OperationType int

const (
	// OperationAdd represents adding policy rules.
	OperationAdd OperationType = iota
	// OperationRemove represents removing policy rules.
	OperationRemove
	// OperationUpdate represents updating policy rules.
	OperationUpdate
)
```

事务适配器接口要求返回实现 `Commit`、`Rollback` 与 `GetAdapter` 的 `TransactionContext`；`PolicyOperation` 记录操作类型、节名、策略类型、规则与更新旧规则，`OperationType` 定义新增、删除、更新三个枚举值。该结构同时用于事务缓冲、数据库应用与冲突检测。

### 6. 文件适配器加载、保存与空路径错误

原文件 `persist/file-adapter/adapter.go` L54-132：
```go
// LoadPolicy loads all policy rules from the storage.
func (a *Adapter) LoadPolicy(model model.Model) error {
	if a.filePath == "" {
		return errors.New("invalid file path, file path cannot be empty")
	}

	return a.loadPolicyFile(model, persist.LoadPolicyLine)
}

// SavePolicy saves all policy rules to the storage.
func (a *Adapter) SavePolicy(model model.Model) error {
	if a.filePath == "" {
		return errors.New("invalid file path, file path cannot be empty")
	}

	var tmp bytes.Buffer

	for ptype, ast := range model["p"] {
		for _, rule := range ast.Policy {
			line, err := persist.PolicyLineToCsv(ptype, rule)
			if err != nil {
				return err
			}
			tmp.WriteString(line)
			tmp.WriteString("\n")
		}
	}

	for ptype, ast := range model["g"] {
		for _, rule := range ast.Policy {
			line, err := persist.PolicyLineToCsv(ptype, rule)
			if err != nil {
				return err
			}
			tmp.WriteString(line)
			tmp.WriteString("\n")
		}
	}

	return a.savePolicyFile(strings.TrimRight(tmp.String(), "\n"))
}

func (a *Adapter) loadPolicyFile(model model.Model, handler func(string, model.Model) error) error {
	f, err := os.Open(a.filePath)
	if err != nil {
		return err
	}
	defer f.Close()

	scanner := bufio.NewScanner(f)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		err = handler(line, model)
		if err != nil {
			return err
		}
	}
	return scanner.Err()
}

func (a *Adapter) savePolicyFile(text string) error {
	f, err := os.Create(a.filePath)
	if err != nil {
		return err
	}
	w := bufio.NewWriter(f)

	_, err = w.WriteString(text)
	if err != nil {
		return err
	}

	err = w.Flush()
	if err != nil {
		return err
	}

	return f.Close()
}
```

文件适配器 `LoadPolicy` 与 `SavePolicy` 在路径为空时都返回 `invalid file path, file path cannot be empty`；加载用 `bufio.Scanner` 逐行去除首尾空白后调用 `LoadPolicyLine`；保存遍历 `p` 与 `g` 节，把每条规则转成 CSV 行写入缓冲并去掉末尾换行后写文件。

### 7. 过滤文件适配器的过滤加载与拒绝保存

原文件 `persist/file-adapter/adapter_filtered.go` L63-117：
```go
// LoadFilteredPolicy loads only policy rules that match the filter.
func (a *FilteredAdapter) LoadFilteredPolicy(model model.Model, filter interface{}) error {
	if filter == nil {
		return a.LoadPolicy(model)
	}
	if a.filePath == "" {
		return errors.New("invalid file path, file path cannot be empty")
	}

	filterValue, ok := filter.(*Filter)
	if !ok {
		return errors.New("invalid filter type")
	}
	err := a.loadFilteredPolicyFile(model, filterValue, persist.LoadPolicyLine)
	if err == nil {
		a.filtered = true
	}
	return err
}

func (a *FilteredAdapter) loadFilteredPolicyFile(model model.Model, filter *Filter, handler func(string, model.Model) error) error {
	f, err := os.Open(a.filePath)
	if err != nil {
		return err
	}
	defer f.Close()

	scanner := bufio.NewScanner(f)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())

		if filterLine(line, filter) {
			continue
		}

		err = handler(line, model)
		if err != nil {
			return err
		}
	}
	return scanner.Err()
}

// IsFiltered returns true if the loaded policy has been filtered.
func (a *FilteredAdapter) IsFiltered() bool {
	return a.filtered
}

// SavePolicy saves all policy rules to the storage.
func (a *FilteredAdapter) SavePolicy(model model.Model) error {
	if a.filtered {
		return errors.New("cannot save a filtered policy")
	}
	return a.Adapter.SavePolicy(model)
}
```

过滤文件适配器的 `LoadFilteredPolicy` 在过滤参数为空时回退全量加载，校验路径且要求过滤器类型为 `*Filter`，成功后才把 `filtered` 置真；加载时逐行调用 `filterLine` 跳过被过滤行。`SavePolicy` 在过滤状态返回 `cannot save a filtered policy`；`LoadPolicy` 会先把过滤标记复位。

### 8. 字符串适配器与粗粒度 RemovePolicy

原文件 `persist/string-adapter/adapter.go` L42-102：
```go
// LoadPolicy loads all policy rules from the storage.
func (a *Adapter) LoadPolicy(model model.Model) error {
	if a.Line == "" {
		return errors.New("invalid line, line cannot be empty")
	}
	strs := strings.Split(a.Line, "\n")
	for _, str := range strs {
		str = strings.TrimSpace(str)
		if str == "" {
			continue
		}
		if err := persist.LoadPolicyLine(str, model); err != nil {
			return err
		}
	}

	return nil
}

// SavePolicy saves all policy rules to the storage.
func (a *Adapter) SavePolicy(model model.Model) error {
	var tmp bytes.Buffer
	for ptype, ast := range model["p"] {
		for _, rule := range ast.Policy {
			line, err := persist.PolicyLineToCsv(ptype, rule)
			if err != nil {
				return err
			}
			tmp.WriteString(line)
			tmp.WriteString("\n")
		}
	}

	for ptype, ast := range model["g"] {
		for _, rule := range ast.Policy {
			line, err := persist.PolicyLineToCsv(ptype, rule)
			if err != nil {
				return err
			}
			tmp.WriteString(line)
			tmp.WriteString("\n")
		}
	}
	a.Line = strings.TrimRight(tmp.String(), "\n")
	return nil
}

// AddPolicy adds a policy rule to the storage.
func (a *Adapter) AddPolicy(sec string, ptype string, rule []string) error {
	return errors.New("not implemented")
}

// RemovePolicy removes a policy rule from the storage.
func (a *Adapter) RemovePolicy(sec string, ptype string, rule []string) error {
	a.Line = ""
	return nil
}

// RemoveFilteredPolicy removes policy rules that match the filter from the storage.
func (a *Adapter) RemoveFilteredPolicy(sec string, ptype string, fieldIndex int, fieldValues ...string) error {
	return errors.New("not implemented")
```

字符串适配器把内嵌文本按换行拆分、去空白并跳过空行后逐行加载；`SavePolicy` 用与文件适配器相同的序列化方式重新拼接文本并去掉末尾换行，赋回 `Line` 字段。`AddPolicy` 与 `RemoveFilteredPolicy` 返回 `not implemented`，而 `RemovePolicy` 直接把整个 `Line` 清空并返回成功，这是该示例适配器的粗粒度行为。

## 二、决策缓存与同步封装

### 9. Cache 接口、ErrNoSuchKey 与 extra 断言差异

原文件 `persist/cache/cache.go` L22-42：
```go
var ErrNoSuchKey = errors.New("there's no such key existing in cache")

type Cache interface {
	// Set puts key and value into cache.
	// First parameter for extra should be time.Time object denoting expected survival time.
	// If survival time equals 0 or less, the key will always be survival.
	Set(key string, value bool, extra ...interface{}) error

	// Get returns result for key,
	// If there's no such key existing in cache,
	// ErrNoSuchKey will be returned.
	Get(key string) (bool, error)

	// Delete will remove the specific key in cache.
	// If there's no such key existing in cache,
	// ErrNoSuchKey will be returned.
	Delete(key string) error

	// Clear deletes all the items stored in cache.
	Clear() error
}
```

缓存接口定义 `ErrNoSuchKey`，以及 `Set`、`Get`、`Delete`、`Clear` 四个方法；接口注释称 `extra` 首元素应为 `time.Time` 对象表示存活时间，但默认实现与并发实现实际按 `time.Duration` 断言。`Get` 与 `Delete` 在键不存在时约定返回 `ErrNoSuchKey`。

### 10. DefaultCache 过期判断与删除

原文件 `persist/cache/default-cache.go` L22-72：
```go
type cacheItem struct {
	value     bool
	expiresAt time.Time
	ttl       time.Duration
}

type DefaultCache map[string]cacheItem

func (c *DefaultCache) Set(key string, value bool, extra ...interface{}) error {
	ttl := time.Duration(-1)
	if len(extra) > 0 {
		ttl = extra[0].(time.Duration)
	}
	(*c)[key] = cacheItem{
		value:     value,
		expiresAt: time.Now().Add(ttl),
		ttl:       ttl,
	}
	return nil
}

func (c *DefaultCache) Get(key string) (bool, error) {
	if res, ok := (*c)[key]; !ok {
		return false, ErrNoSuchKey
	} else {
		if res.ttl > 0 && time.Now().After(res.expiresAt) {
			delete(*c, key)
			return false, ErrNoSuchKey
		}
		return res.value, nil
	}
}

func (c *DefaultCache) Delete(key string) error {
	if _, ok := (*c)[key]; !ok {
		return ErrNoSuchKey
	} else {
		delete(*c, key)
		return nil
	}
}

func (c *DefaultCache) Clear() error {
	*c = make(DefaultCache)
	return nil
}

func NewDefaultCache() (Cache, error) {
	cache := make(DefaultCache)
	return &cache, nil
}
```

`DefaultCache` 直接以映射保存带过期时间与 ttl 的条目；`Set` 未传额外参数时默认 ttl 为 `-1`，意味着永不过期，有参数时直接断言为 `time.Duration`。`Get` 只对 `ttl > 0` 的条目判断过期并删除，`Delete` 在键不存在时返回 `ErrNoSuchKey`，`Clear` 用新映射替换旧表。

### 11. SyncCache 读写锁与过期删除窗口

原文件 `persist/cache/cache_sync.go` L25-89：
```go
type SyncCache struct {
	cache DefaultCache
	sync.RWMutex
}

func (c *SyncCache) Set(key string, value bool, extra ...interface{}) error {
	ttl := time.Duration(-1)
	if len(extra) > 0 {
		ttl = extra[0].(time.Duration)
	}
	c.Lock()
	defer c.Unlock()
	c.cache[key] = cacheItem{
		value:     value,
		expiresAt: time.Now().Add(ttl),
		ttl:       ttl,
	}
	return nil
}

func (c *SyncCache) Get(key string) (bool, error) {
	c.RLock()
	res, ok := c.cache[key]
	c.RUnlock()
	if !ok {
		return false, ErrNoSuchKey
	} else {
		if res.ttl > 0 && time.Now().After(res.expiresAt) {
			c.Lock()
			defer c.Unlock()
			delete(c.cache, key)
			return false, ErrNoSuchKey
		}
		return res.value, nil
	}
}

func (c *SyncCache) Delete(key string) error {
	c.RLock()
	_, ok := c.cache[key]
	c.RUnlock()
	if !ok {
		return ErrNoSuchKey
	} else {
		c.Lock()
		defer c.Unlock()
		delete(c.cache, key)
		return nil
	}
}

func (c *SyncCache) Clear() error {
	c.Lock()
	c.cache = make(DefaultCache)
	c.Unlock()
	return nil
}

func NewSyncCache() (Cache, error) {
	cache := SyncCache{
		make(DefaultCache),
		sync.RWMutex{},
	}
	return &cache, nil
}
```

`SyncCache` 在 `DefaultCache` 外包一层读写锁：`Set`、`Clear` 取写锁，`Get` 先在读锁下端复制条目、释放后判断过期，过期时再取写锁删除。它适合并发访问非并发安全的 `DefaultCache`，但过期检查与删除之间存在时间窗口，期间其他读者也可能看到已过期条目并各自进入删除分支。

### 12. ConcurrentCache 无锁读取与整表淘汰

原文件 `persist/cache/cache_concurrent.go` L25-112：
```go
// DefaultConcurrentCacheSize is the number of decisions a cached enforcer keeps by default.
const DefaultConcurrentCacheSize = 100000

// ConcurrentCache is a bounded Cache that is safe for concurrent use. Get does not
// take a lock, so concurrent lookups of cached decisions do not wait on each other.
//
// There is no access order to evict by: when the cache is full, adding a new key
// empties it first. An expired item stays until it is overwritten or the cache is
// emptied.
type ConcurrentCache struct {
	items      sync.Map // string -> cacheItem
	mu         sync.Mutex
	size       int
	maxEntries int
}

// NewConcurrentCache creates a ConcurrentCache that holds at most maxEntries keys.
// A maxEntries of zero or less means no limit.
func NewConcurrentCache(maxEntries int) (Cache, error) {
	return &ConcurrentCache{maxEntries: maxEntries}, nil
}

func (c *ConcurrentCache) Set(key string, value bool, extra ...interface{}) error {
	ttl := time.Duration(-1)
	if len(extra) > 0 {
		ttl = extra[0].(time.Duration)
	}
	item := cacheItem{
		value:     value,
		expiresAt: time.Now().Add(ttl),
		ttl:       ttl,
	}

	c.mu.Lock()
	defer c.mu.Unlock()
	if _, ok := c.items.Load(key); !ok {
		if c.maxEntries > 0 && c.size >= c.maxEntries {
			c.clearLocked()
		}
		c.size++
	}
	c.items.Store(key, item)
	return nil
}

func (c *ConcurrentCache) Get(key string) (bool, error) {
	v, ok := c.items.Load(key)
	if !ok {
		return false, ErrNoSuchKey
	}
	item := v.(cacheItem)
	if item.ttl > 0 && time.Now().After(item.expiresAt) {
		return false, ErrNoSuchKey
	}
	return item.value, nil
}

func (c *ConcurrentCache) Delete(key string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if _, ok := c.items.Load(key); !ok {
		return ErrNoSuchKey
	}
	c.items.Delete(key)
	c.size--
	return nil
}

func (c *ConcurrentCache) Clear() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.clearLocked()
	return nil
}

func (c *ConcurrentCache) clearLocked() {
	c.items.Range(func(key, _ interface{}) bool {
		c.items.Delete(key)
		return true
	})
	c.size = 0
}

// Len returns the number of keys in the cache, including expired ones not yet removed.
func (c *ConcurrentCache) Len() int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.size
```

`ConcurrentCache` 默认容量为 100000，用 `sync.Map` 保存条目、互斥锁维护新键写入与计数；`Get` 完全无锁，发现 `ttl > 0` 的过期条目只返回 `ErrNoSuchKey` 而不删除。`Set` 在新键导致容量达到上限时先清空整表再插入，属于整表淘汰而非按访问顺序淘汰；`Delete` 递减计数，`Len` 包含尚未清理的过期键。

### 13. CachedEnforcer 结构、默认缓存与 Enforce

原文件 `enforcer_cached.go` L30-103：
```go
// CachedEnforcer wraps Enforcer and provides decision cache.
type CachedEnforcer struct {
	// cacheVersion is accessed atomically, so it stays first to be 64-bit aligned on 32-bit platforms.
	cacheVersion uint64
	*Enforcer
	expireTime  time.Duration
	cache       cache.Cache
	enableCache int32
	locker      *sync.RWMutex
	// concurrentCache reports whether cache is safe for concurrent use, so reading it needs no lock.
	concurrentCache bool
}

type CacheableParam interface {
	GetCacheKey() string
}

// NewCachedEnforcer creates a cached enforcer via file or DB.
func NewCachedEnforcer(params ...interface{}) (*CachedEnforcer, error) {
	e := &CachedEnforcer{}
	var err error
	e.Enforcer, err = NewEnforcer(params...)
	if err != nil {
		return nil, err
	}

	e.enableCache = 1
	e.cache, _ = cache.NewConcurrentCache(cache.DefaultConcurrentCacheSize)
	e.concurrentCache = true
	e.locker = new(sync.RWMutex)
	e.cacheVersion = e.getPolicyVersion()
	return e, nil
}

// EnableCache determines whether to enable cache on Enforce(). When enableCache is enabled, cached result (true | false) will be returned for previous decisions.
func (e *CachedEnforcer) EnableCache(enableCache bool) {
	var enabled int32
	if enableCache {
		enabled = 1
	}
	atomic.StoreInt32(&e.enableCache, enabled)
}

// Enforce decides whether a "subject" can access a "object" with the operation "action", input parameters are usually: (sub, obj, act).
// if rvals is not string , ignore the cache.
func (e *CachedEnforcer) Enforce(rvals ...interface{}) (bool, error) {
	if atomic.LoadInt32(&e.enableCache) == 0 || !e.enabled {
		return e.Enforcer.Enforce(rvals...)
	}

	key, ok := e.getKey(rvals...)
	if !ok {
		return e.Enforcer.Enforce(rvals...)
	}

	version := e.getPolicyVersion()
	if err := e.syncCacheVersion(version); err != nil {
		return false, err
	}

	if res, err := e.getCachedResult(key); err == nil {
		return res, nil
	} else if err != cache.ErrNoSuchKey {
		return res, err
	}

	res, err := e.Enforcer.Enforce(rvals...)
	if err != nil {
		return false, err
	}

	err = e.setCachedResult(version, key, res, e.expireTime)
	return res, err
}
```

`CachedEnforcer` 把 64 位 `cacheVersion` 放在结构体首位以保证 32 位平台原子访问对齐；构造时开启缓存、使用默认十万容量的并发缓存并记录当前策略版本。`Enforce` 在缓存关闭或 Enforcer 禁用时直接透传；参数不能生成键时也透传；否则先按策略版本同步刷新缓存，再查缓存，未命中才执行求值并把结果连同版本写回。

### 14. 缓存键构造、版本清理与结果写回

原文件 `enforcer_cached.go` L183-267：
```go
type cacheKeyPart struct {
	kind  byte
	value string
}

// GetCacheKey length-prefixes each part so that different requests never share a key.
func GetCacheKey(params ...interface{}) (string, bool) {
	var partsBuf [8]cacheKeyPart
	parts := partsBuf[:0]
	size := 0
	for _, param := range params {
		var part cacheKeyPart
		switch typedParam := param.(type) {
		case string:
			part = cacheKeyPart{kind: 's', value: typedParam}
		case CacheableParam:
			part = cacheKeyPart{kind: 'c', value: typedParam.GetCacheKey()}
		default:
			return "", false
		}
		parts = append(parts, part)
		size += len(part.value) + decimalLen(len(part.value)) + 2
	}

	key := strings.Builder{}
	key.Grow(size)
	var lengthBuf [20]byte
	for _, part := range parts {
		key.WriteByte(part.kind)
		key.Write(strconv.AppendInt(lengthBuf[:0], int64(len(part.value)), 10))
		key.WriteByte(':')
		key.WriteString(part.value)
	}
	return key.String(), true
}

func decimalLen(n int) int {
	length := 1
	for ; n >= 10; n /= 10 {
		length++
	}
	return length
}

// ClearPolicy clears all policy.
func (e *CachedEnforcer) ClearPolicy() {
	if atomic.LoadInt32(&e.enableCache) != 0 {
		if err := e.cache.Clear(); err != nil {
			// Logger has been removed - error is ignored
			return
		}
	}
	e.Enforcer.ClearPolicy()
}

// syncCacheVersion drops all cached decisions when the policy has changed since they were cached.
func (e *CachedEnforcer) syncCacheVersion(version uint64) error {
	if version <= atomic.LoadUint64(&e.cacheVersion) {
		return nil
	}

	e.locker.Lock()
	defer e.locker.Unlock()
	if version <= e.cacheVersion {
		return nil
	}
	if err := e.cache.Clear(); err != nil {
		return err
	}
	atomic.StoreUint64(&e.cacheVersion, version)
	return nil
}

func (e *CachedEnforcer) setCachedResult(version uint64, key string, res bool, extra ...interface{}) error {
	if e.concurrentCache {
		e.locker.RLock()
		defer e.locker.RUnlock()
	} else {
		e.locker.Lock()
		defer e.locker.Unlock()
	}
	if version != e.cacheVersion {
		return nil
	}
	return e.cache.Set(key, res, extra...)
```

`GetCacheKey` 对字符串与实现 `CacheableParam` 的参数分别加 `s`/`c` 类型字节和十进制长度前缀，拼成无歧义键；其他类型返回失败。`ClearPolicy` 先按开关清缓存；`syncCacheVersion` 在版本更新时加锁二次检查并清表；`setCachedResult` 在写回前核对版本，若期间策略已变更则放弃写入，避免旧结果覆盖新缓存。

### 15. SyncedEnforcer 锁与自动加载循环

原文件 `enforcer_synced.go` L31-125：
```go
// SyncedEnforcer wraps Enforcer and provides synchronized access.
type SyncedEnforcer struct {
	*Enforcer
	m               sync.RWMutex
	stopAutoLoad    chan struct{}
	autoLoadRunning int32
}

// NewSyncedEnforcer creates a synchronized enforcer via file or DB.
func NewSyncedEnforcer(params ...interface{}) (*SyncedEnforcer, error) {
	e := &SyncedEnforcer{}
	var err error
	e.Enforcer, err = NewEnforcer(params...)
	if err != nil {
		return nil, err
	}

	e.stopAutoLoad = make(chan struct{}, 1)
	e.autoLoadRunning = 0
	return e, nil
}

// GetLock return the private RWMutex lock.
func (e *SyncedEnforcer) GetLock() *sync.RWMutex {
	return &e.m
}

// GetRoleManager gets the current role manager with synchronization.
func (e *SyncedEnforcer) GetRoleManager() rbac.RoleManager {
	e.m.RLock()
	defer e.m.RUnlock()
	return e.Enforcer.GetRoleManager()
}

// GetNamedRoleManager gets the role manager for the named policy with synchronization.
func (e *SyncedEnforcer) GetNamedRoleManager(ptype string) rbac.RoleManager {
	e.m.RLock()
	defer e.m.RUnlock()
	return e.Enforcer.GetNamedRoleManager(ptype)
}

// SetRoleManager sets the current role manager with synchronization.
func (e *SyncedEnforcer) SetRoleManager(rm rbac.RoleManager) {
	e.m.Lock()
	defer e.m.Unlock()
	e.Enforcer.SetRoleManager(rm)
}

// SetNamedRoleManager sets the role manager for the named policy with synchronization.
func (e *SyncedEnforcer) SetNamedRoleManager(ptype string, rm rbac.RoleManager) {
	e.m.Lock()
	defer e.m.Unlock()
	e.Enforcer.SetNamedRoleManager(ptype, rm)
}

// IsAutoLoadingRunning check if SyncedEnforcer is auto loading policies.
func (e *SyncedEnforcer) IsAutoLoadingRunning() bool {
	return atomic.LoadInt32(&(e.autoLoadRunning)) != 0
}

// StartAutoLoadPolicy starts a go routine that will every specified duration call LoadPolicy.
func (e *SyncedEnforcer) StartAutoLoadPolicy(d time.Duration) {
	// Don't start another goroutine if there is already one running
	if !atomic.CompareAndSwapInt32(&e.autoLoadRunning, 0, 1) {
		return
	}

	ticker := time.NewTicker(d)
	go func() {
		defer func() {
			ticker.Stop()
			atomic.StoreInt32(&(e.autoLoadRunning), int32(0))
		}()
		n := 1
		for {
			select {
			case <-ticker.C:
				// error intentionally ignored
				_ = e.LoadPolicy()
				// Uncomment this line to see when the policy is loaded.
				// log.Print("Load policy for time: ", n)
				n++
			case <-e.stopAutoLoad:
				return
			}
		}
	}()
}

// StopAutoLoadPolicy causes the go routine to exit.
func (e *SyncedEnforcer) StopAutoLoadPolicy() {
	if e.IsAutoLoadingRunning() {
		e.stopAutoLoad <- struct{}{}
	}
}
```

`SyncedEnforcer` 内嵌 Enforcer 并用读写锁保护访问，`stopAutoLoad` 为容量 1 的通道；`StartAutoLoadPolicy` 用原子比较交换防止重复启动，定时器 goroutine 周期调用 `LoadPolicy` 且忽略错误，停止时写入通道退出并把运行标记清零。`GetLock` 暴露私有锁以支持跨操作组合加锁。

### 16. 同步加载的两段加锁与未检测边界

原文件 `enforcer_synced.go` L148-163：
```go
// LoadPolicy reloads the policy from file/database.
func (e *SyncedEnforcer) LoadPolicy() error {
	e.m.RLock()
	newModel, err := e.loadPolicyFromAdapter(e.model)
	e.m.RUnlock()
	if err != nil {
		return err
	}
	e.m.Lock()
	err = e.applyModifiedModel(newModel)
	e.m.Unlock()
	if err != nil {
		return err
	}
	return nil
}
```

同步版 `LoadPolicy` 把加载分成两段：先在读锁下调用 `loadPolicyFromAdapter` 构建新模型，释放读锁后再取写锁调用 `applyModifiedModel` 提交替换。这样适配器读取阶段允许并发求值，而模型和角色链接替换阶段独占锁；该方法未调用探测器，和普通 Enforcer 的加载流程存在差异。

## 三、事务缓冲、两阶段提交与冲突检测

### 17. 事务缓冲的新增与删除及快照重放

原文件 `transaction.go` L109-195：
```go
// bufferAdd buffers an add operation for the rules that are not present yet.
// Rules that already exist in the buffered model are skipped, and false is
// returned when nothing is left to add.
func (tx *Transaction) bufferAdd(sec string, ptype string, rules [][]string) (bool, error) {
	tx.mutex.Lock()
	defer tx.mutex.Unlock()

	if len(rules) == 0 {
		if err := tx.checkTransactionStatus(); err != nil {
			return false, err
		}
		return false, nil
	}

	bufferedModel, err := tx.getBufferedModel()
	if err != nil {
		return false, err
	}

	var validRules [][]string
	for _, rule := range rules {
		hasPolicy, err := bufferedModel.HasPolicy(sec, ptype, rule)
		if err != nil {
			return false, err
		}
		if !hasPolicy {
			validRules = append(validRules, rule)
		}
	}

	if len(validRules) == 0 {
		return false, nil
	}

	tx.buffer.AddOperation(persist.PolicyOperation{
		Type:       persist.OperationAdd,
		Section:    sec,
		PolicyType: ptype,
		Rules:      validRules,
	})

	return true, nil
}

// bufferRemove buffers a remove operation for the rules that are present.
// Rules that are missing from the buffered model are skipped, and false is
// returned when nothing is left to remove.
func (tx *Transaction) bufferRemove(sec string, ptype string, rules [][]string) (bool, error) {
	tx.mutex.Lock()
	defer tx.mutex.Unlock()

	if len(rules) == 0 {
		if err := tx.checkTransactionStatus(); err != nil {
			return false, err
		}
		return false, nil
	}

	bufferedModel, err := tx.getBufferedModel()
	if err != nil {
		return false, err
	}

	var validRules [][]string
	for _, rule := range rules {
		hasPolicy, err := bufferedModel.HasPolicy(sec, ptype, rule)
		if err != nil {
			return false, err
		}
		if hasPolicy {
			validRules = append(validRules, rule)
		}
	}

	if len(validRules) == 0 {
		return false, nil
	}

	tx.buffer.AddOperation(persist.PolicyOperation{
		Type:       persist.OperationRemove,
		Section:    sec,
		PolicyType: ptype,
		Rules:      validRules,
	})

	return true, nil
}
```

事务缓冲的新增与删除都先在 `tx.mutex` 保护下检查事务仍活跃，再通过把已缓冲操作套用到起始快照得到“缓冲后模型”；只有尚未存在的新增规则或仍存在的删除规则会写入缓冲，过滤后为空时返回假。这样后续操作能看到事务内前序操作的效果。

### 18. TransactionBuffer 快照与操作重放

原文件 `transaction_buffer.go` L38-121：
```go
func NewTransactionBuffer(baseModel model.Model) *TransactionBuffer {
	return &TransactionBuffer{
		operations:    make([]persist.PolicyOperation, 0),
		modelSnapshot: baseModel.Copy(),
	}
}

// AddOperation adds a policy operation to the buffer.
// This operation will be applied when the transaction is committed.
func (tb *TransactionBuffer) AddOperation(op persist.PolicyOperation) {
	tb.mutex.Lock()
	defer tb.mutex.Unlock()
	tb.operations = append(tb.operations, op)
}

// GetOperations returns all buffered operations.
// Returns a copy to prevent external modifications.
func (tb *TransactionBuffer) GetOperations() []persist.PolicyOperation {
	tb.mutex.RLock()
	defer tb.mutex.RUnlock()

	// Return a copy to prevent external modifications.
	result := make([]persist.PolicyOperation, len(tb.operations))
	copy(result, tb.operations)
	return result
}

// Clear removes all buffered operations.
// This is typically called after a successful commit or rollback.
func (tb *TransactionBuffer) Clear() {
	tb.mutex.Lock()
	defer tb.mutex.Unlock()
	tb.operations = tb.operations[:0]
}

// GetModelSnapshot returns the model snapshot taken at transaction start.
// This represents the original state before any transaction operations.
func (tb *TransactionBuffer) GetModelSnapshot() model.Model {
	tb.mutex.RLock()
	defer tb.mutex.RUnlock()
	return tb.modelSnapshot.Copy()
}

// ApplyOperationsToModel applies all buffered operations to a model and returns the result.
// This simulates what the model would look like after all operations are applied.
// It's used for validation and preview purposes within the transaction.
func (tb *TransactionBuffer) ApplyOperationsToModel(baseModel model.Model) (model.Model, error) {
	tb.mutex.RLock()
	defer tb.mutex.RUnlock()

	resultModel := baseModel.Copy()

	for _, op := range tb.operations {
		switch op.Type {
		case persist.OperationAdd:
			for _, rule := range op.Rules {
				if err := resultModel.AddPolicy(op.Section, op.PolicyType, rule); err != nil {
					return nil, err
				}
			}
		case persist.OperationRemove:
			for _, rule := range op.Rules {
				if _, err := resultModel.RemovePolicy(op.Section, op.PolicyType, rule); err != nil {
					return nil, err
				}
			}
		case persist.OperationUpdate:
			// For update operations, remove old rules and add new ones.
			for i, oldRule := range op.OldRules {
				if i < len(op.Rules) {
					if _, err := resultModel.RemovePolicy(op.Section, op.PolicyType, oldRule); err != nil {
						return nil, err
					}
					if err := resultModel.AddPolicy(op.Section, op.PolicyType, op.Rules[i]); err != nil {
						return nil, err
					}
				}
			}
		}
	}

	return resultModel, nil
}

```

`TransactionBuffer` 在创建时深拷贝基准模型作为快照；`AddOperation` 加锁追加操作，`GetOperations` 返回浅拷贝切片；`GetModelSnapshot` 每次返回新的模型深拷贝以避免调用方改动内部快照。`ApplyOperationsToModel` 对传入模型再复制后按顺序重放新增、删除与更新操作，更新操作通过删除旧规则再添加新规则模拟。

### 19. 两阶段 Commit、冲突检测与关键错误

原文件 `transaction_commit.go` L27-104：
```go
// Commit commits the transaction using a two-phase commit protocol.
// Phase 1: Apply all operations to the database
// Phase 2: Apply changes to the in-memory model and rebuild role links.
func (tx *Transaction) Commit() error {
	// Try to acquire the commit lock with timeout.
	if !tryLockWithTimeout(&tx.enforcer.commitLock, tx.startTime, defaultLockTimeout) {
		_ = tx.txContext.Rollback()
		tx.enforcer.activeTransactions.Delete(tx.id)
		return errors.New("transaction timeout: failed to acquire lock")
	}
	defer tx.enforcer.commitLock.Unlock()

	tx.mutex.Lock()
	defer tx.mutex.Unlock()

	if tx.committed {
		return errors.New("transaction already committed")
	}
	if tx.rolledBack {
		return errors.New("transaction already rolled back")
	}

	// First check if model version has changed.
	currentVersion := atomic.LoadInt64(&tx.enforcer.modelVersion)
	if currentVersion != tx.baseVersion {
		// Model has been modified, need to check for conflicts.
		detector := NewConflictDetector(
			tx.buffer.GetModelSnapshot(),
			tx.enforcer.model,
			tx.buffer.GetOperations(),
		)
		if err := detector.DetectConflicts(); err != nil {
			_ = tx.txContext.Rollback()
			tx.enforcer.activeTransactions.Delete(tx.id)
			return err
		}
	}

	// If no operations, just commit the database transaction and clear state.
	if !tx.buffer.HasOperations() {
		if err := tx.txContext.Commit(); err != nil {
			return err
		}
		tx.committed = true
		tx.enforcer.activeTransactions.Delete(tx.id)
		return nil
	}

	// Phase 1: Apply all buffered operations to the database
	if err := tx.applyOperationsToDatabase(); err != nil {
		// Rollback database transaction on failure.
		_ = tx.txContext.Rollback()
		tx.enforcer.activeTransactions.Delete(tx.id)
		return err
	}

	// Commit database transaction.
	if err := tx.txContext.Commit(); err != nil {
		tx.enforcer.activeTransactions.Delete(tx.id)
		return err
	}

	// Phase 2: Apply changes to the in-memory model
	if err := tx.applyOperationsToModel(); err != nil {
		// At this point, database is committed but model update failed.
		// This is a critical error that should not happen in normal circumstances.
		tx.enforcer.activeTransactions.Delete(tx.id)
		return errors.New("critical error: database committed but model update failed: " + err.Error())
	}

	// Increment model version number.
	atomic.AddInt64(&tx.enforcer.modelVersion, 1)

	tx.committed = true
	tx.enforcer.activeTransactions.Delete(tx.id)

	return tx.notifyWatcher()
}
```

`Commit` 先带超时尝试获取 Enforcer 的提交锁，超时则回滚数据库上下文、移出活跃事务表并报 `transaction timeout`；取得锁并检查未提交、未回滚后，若模型版本与事务基准版本不同则运行冲突检测器，有冲突即回滚。无操作时只提交数据库上下文；有操作时先 Phase 1 把操作应用到数据库并提交，再 Phase 2 更新内存模型，模型阶段失败返回 `critical error: database committed but model update failed`，成功则递增模型版本并通知 watcher。

### 20. Rollback 锁超时与状态复位

原文件 `transaction_commit.go` L140-169：
```go
// Rollback rolls back the transaction.
// This will rollback the database transaction and clear the transaction state.
func (tx *Transaction) Rollback() error {
	// Try to acquire the commit lock with timeout.
	if !tryLockWithTimeout(&tx.enforcer.commitLock, tx.startTime, defaultLockTimeout) {
		tx.enforcer.activeTransactions.Delete(tx.id)
		return errors.New("transaction timeout: failed to acquire lock for rollback")
	}
	defer tx.enforcer.commitLock.Unlock()

	tx.mutex.Lock()
	defer tx.mutex.Unlock()

	if tx.committed {
		return errors.New("transaction already committed")
	}
	if tx.rolledBack {
		return errors.New("transaction already rolled back")
	}

	// Rollback database transaction.
	if err := tx.txContext.Rollback(); err != nil {
		return err
	}

	tx.rolledBack = true
	tx.enforcer.activeTransactions.Delete(tx.id)

	return nil
}
```

`Rollback` 同样先带超时获取提交锁，超时后只移出活跃事务并返回不会自动重试的错误；随后在事务写锁下检查未提交、未回滚状态，调用 `txContext.Rollback()`，成功后设置回滚标记并从活跃事务表删除。

### 21. applyOperationsToModel 与事务状态方法

原文件 `transaction_commit.go` L248-300：
```go
func (tx *Transaction) applyOperationsToModel() error {
	// Create new model with all operations applied.
	newModel, err := tx.buffer.ApplyOperationsToModel(tx.buffer.GetModelSnapshot())
	if err != nil {
		return err
	}

	// Replace the enforcer's model.
	tx.enforcer.model = newModel
	tx.enforcer.invalidateMatcherMap()

	// Rebuild role links if necessary.
	if tx.enforcer.autoBuildRoleLinks {
		// Check if any operations involved grouping policies.
		operations := tx.buffer.GetOperations()
		needRoleRebuild := false

		for _, op := range operations {
			if op.Section == "g" {
				needRoleRebuild = true
				break
			}
		}

		if needRoleRebuild {
			if err := tx.enforcer.BuildRoleLinks(); err != nil {
				return err
			}
		}
	}

	return nil
}

// IsCommitted returns true if the transaction has been committed.
func (tx *Transaction) IsCommitted() bool {
	tx.mutex.RLock()
	defer tx.mutex.RUnlock()
	return tx.committed
}

// IsRolledBack returns true if the transaction has been rolled back.
func (tx *Transaction) IsRolledBack() bool {
	tx.mutex.RLock()
	defer tx.mutex.RUnlock()
	return tx.rolledBack
}

// IsActive returns true if the transaction is still active (not committed or rolled back).
func (tx *Transaction) IsActive() bool {
	tx.mutex.RLock()
	defer tx.mutex.RUnlock()
	return !tx.committed && !tx.rolledBack
```

`applyOperationsToModel` 从起始快照重放全部缓冲操作得到新模型，直接替换 Enforcer 的模型并使 matcher 缓存失效；若自动建模开启且存在 `g` 节操作，则重建角色链接。方法末尾给出 `IsCommitted`、`IsRolledBack` 与 `IsActive` 的读锁实现，用于事务状态查询。

### 22. 乐观冲突检测：删除与更新规则

原文件 `transaction_conflict.go` L53-136：
```go
// DetectConflicts checks for conflicts between the transaction operations and current model state.
// Returns nil if no conflicts are found, otherwise returns a ConflictError describing the conflict.
func (cd *ConflictDetector) DetectConflicts() error {
	for _, op := range cd.operations {
		var err error
		switch op.Type {
		case persist.OperationAdd:
			// Add operations never conflict
			continue

		case persist.OperationRemove:
			err = cd.detectRemoveConflict(op)

		case persist.OperationUpdate:
			err = cd.detectUpdateConflict(op)
		}

		if err != nil {
			return err
		}
	}
	return nil
}

// detectRemoveConflict checks for conflicts in remove operations.
func (cd *ConflictDetector) detectRemoveConflict(op persist.PolicyOperation) error {
	for _, rule := range op.Rules {
		// Check if policy existed in base model
		baseHasPolicy, err := cd.baseModel.HasPolicy(op.Section, op.PolicyType, rule)
		if err != nil {
			return err
		}
		if !baseHasPolicy {
			continue // Policy didn't exist when transaction started
		}

		// Check if policy still exists in current model
		currentHasPolicy, err := cd.currentModel.HasPolicy(op.Section, op.PolicyType, rule)
		if err != nil {
			return err
		}
		if !currentHasPolicy {
			return &ConflictError{
				Operation: op,
				Reason:    "policy has been removed by another transaction",
			}
		}
	}
	return nil
}

// detectUpdateConflict checks for conflicts in update operations.
func (cd *ConflictDetector) detectUpdateConflict(op persist.PolicyOperation) error {
	for i, oldRule := range op.OldRules {
		if i >= len(op.Rules) {
			break
		}
		newRule := op.Rules[i]

		// Check if old policy still exists
		oldExists, err := cd.currentModel.HasPolicy(op.Section, op.PolicyType, oldRule)
		if err != nil {
			return err
		}
		if !oldExists {
			return &ConflictError{
				Operation: op,
				Reason:    "policy to be updated no longer exists",
			}
		}

		// Check if new policy already exists
		newExists, err := cd.currentModel.HasPolicy(op.Section, op.PolicyType, newRule)
		if err != nil {
			return err
		}
		if newExists {
			return &ConflictError{
				Operation: op,
				Reason:    "target policy already exists",
			}
		}
	}
	return nil
```

冲突检测按操作依次分派：新增操作直接跳过；删除操作只对“基准模型中存在但当前模型已不存在”的规则报冲突；更新操作要求旧规则仍存在且新规则尚不存在，否则分别返回 `policy to be updated no longer exists` 或 `target policy already exists`。冲突错误包装为 `transaction conflict: reason for operation ...`。

### 23. BeginTransaction、WithTransaction 与适配器要求

原文件 `enforcer_transactional.go` L55-124：
```go
func (te *TransactionalEnforcer) BeginTransaction(ctx context.Context) (*Transaction, error) {
	// Check if adapter supports transactions.
	txAdapter, ok := te.adapter.(persist.TransactionalAdapter)
	if !ok {
		return nil, errors.New("adapter does not support transactions")
	}

	// Start database transaction.
	txContext, err := txAdapter.BeginTransaction(ctx)
	if err != nil {
		return nil, err
	}

	// Create transaction buffer with current model snapshot.
	buffer := NewTransactionBuffer(te.model)

	tx := &Transaction{
		id:          uuid.New().String(),
		enforcer:    te,
		buffer:      buffer,
		txContext:   txContext,
		ctx:         ctx,
		baseVersion: atomic.LoadInt64(&te.modelVersion),
		startTime:   time.Now(),
	}

	te.activeTransactions.Store(tx.id, tx)
	return tx, nil
}

// GetTransaction returns a transaction by its ID, or nil if not found.
func (te *TransactionalEnforcer) GetTransaction(id string) *Transaction {
	if tx, ok := te.activeTransactions.Load(id); ok {
		return tx.(*Transaction)
	}
	return nil
}

// IsTransactionActive returns true if the transaction with the given ID is active.
func (te *TransactionalEnforcer) IsTransactionActive(id string) bool {
	if tx := te.GetTransaction(id); tx != nil {
		return tx.IsActive()
	}
	return false
}

// WithTransaction executes a function within a transaction.
// If the function returns an error, the transaction is rolled back.
// Otherwise, it's committed automatically.
func (te *TransactionalEnforcer) WithTransaction(ctx context.Context, fn func(*Transaction) error) error {
	tx, err := te.BeginTransaction(ctx)
	if err != nil {
		return err
	}

	defer func() {
		if r := recover(); r != nil {
			_ = tx.Rollback()
			panic(r)
		}
	}()

	err = fn(tx)
	if err != nil {
		_ = tx.Rollback()
		return err
	}

	return tx.Commit()
}
```

`BeginTransaction` 要求底层适配器实现 `persist.TransactionalAdapter`，否则返回 `adapter does not support transactions`；成功时启动数据库事务、以当前模型构造缓冲、生成 UUID、记录基准版本与开始时间并存入活跃事务表。`WithTransaction` 在回调发生 panic 时回滚并重新抛出，回调返回错误时回滚并返回该错误，正常返回则提交事务。

## 四、日志事件与 TypedName

### 24. 日志事件类型与 LogEntry 字段

原文件 `log/types.go` L22-62：
```go
// EventType represents the type of logging event.
type EventType string

// Event type constants.
const (
	EventEnforce      EventType = "enforce"
	EventAddPolicy    EventType = "addPolicy"
	EventRemovePolicy EventType = "removePolicy"
	EventLoadPolicy   EventType = "loadPolicy"
	EventSavePolicy   EventType = "savePolicy"
)

// LogEntry represents a complete log entry for a Casbin event.
type LogEntry struct {
	IsActive bool
	// EventType is the type of the event being logged.
	EventType EventType

	StartTime time.Time
	EndTime   time.Time
	Duration  time.Duration

	// Enforce parameters.
	// Subject is the user or entity requesting access.
	Subject string
	// Object is the resource being accessed.
	Object string
	// Action is the operation being performed.
	Action string
	// Domain is the domain/tenant for multi-tenant scenarios.
	Domain string
	// Allowed indicates whether the enforcement request was allowed.
	Allowed bool

	// Rules contains the policy rules involved in the operation.
	Rules [][]string
	// RuleCount is the number of rules affected by the operation.
	RuleCount int

	// Error contains any error that occurred during the event.
	Error error
```

日志事件类型定义求值、新增策略、删除策略、加载策略、保存策略五类；`LogEntry` 记录是否激活、事件类型、起止时间与耗时、请求的 subject/object/action/domain、允许结果、规则集合、规则数量与错误。该结构是默认日志器与自定义回调共享的统一载体。

### 25. DefaultLogger.OnAfterEvent 与固定输出格式

原文件 `log/default_logger.go` L82-141：
```go
// OnAfterEvent is called after an event completes.
// It calculates the duration, logs the entry if active, and calls the user callback if set.
func (l *DefaultLogger) OnAfterEvent(entry *LogEntry) error {
	if entry == nil {
		return fmt.Errorf("log entry is nil")
	}

	entry.EndTime = time.Now()
	entry.Duration = entry.EndTime.Sub(entry.StartTime)

	// Only log if the event is active
	if entry.IsActive && l.output != nil {
		if err := l.writeLog(entry); err != nil {
			return err
		}
	}

	// Call user-provided callback if set
	if l.logCallback != nil {
		if err := l.logCallback(entry); err != nil {
			return err
		}
	}

	return nil
}

// SetLogCallback sets a user-provided callback function.
// The callback is called at the end of OnAfterEvent.
func (l *DefaultLogger) SetLogCallback(callback func(entry *LogEntry) error) error {
	l.logCallback = callback
	return nil
}

// writeLog writes the log entry to the configured output.
func (l *DefaultLogger) writeLog(entry *LogEntry) error {
	var logMessage string

	switch entry.EventType {
	case EventEnforce:
		logMessage = fmt.Sprintf("[%s] Enforce: subject=%s, object=%s, action=%s, domain=%s, allowed=%v, duration=%v\n",
			entry.EventType, entry.Subject, entry.Object, entry.Action, entry.Domain, entry.Allowed, entry.Duration)
	case EventAddPolicy, EventRemovePolicy:
		logMessage = fmt.Sprintf("[%s] RuleCount=%d, duration=%v\n",
			entry.EventType, entry.RuleCount, entry.Duration)
	case EventLoadPolicy, EventSavePolicy:
		logMessage = fmt.Sprintf("[%s] RuleCount=%d, duration=%v\n",
			entry.EventType, entry.RuleCount, entry.Duration)
	default:
		logMessage = fmt.Sprintf("[%s] duration=%v\n",
			entry.EventType, entry.Duration)
	}

	if entry.Error != nil {
		logMessage = strings.TrimSuffix(logMessage, "\n")
		logMessage = fmt.Sprintf("%s Error: %v\n", logMessage, entry.Error)
	}

	_, err := l.output.Write([]byte(logMessage))
	return err
```

`DefaultLogger.OnAfterEvent` 计算耗时，只有在事件被判定为激活且输出非空时写日志，然后调用可选回调。`writeLog` 对求值事件输出 subject、object、action、domain、allowed 与 duration，对策略增删和加载保存事件输出规则数与耗时，有错误时在行尾追加 `Error:`。默认输出目标在构造时为标准输出。

### 26. Enforce 日志字段填充与策略操作日志

原文件 `util_log.go` L100-168：
```go
func (e *Enforcer) createEnforceLogEntry(rvals []interface{}) *log.LogEntry {
	entry := &log.LogEntry{
		EventType: log.EventEnforce,
	}
	if len(rvals) > 0 {
		if s, isString := rvals[0].(string); isString {
			entry.Subject = s
		}
	}
	if len(rvals) > 1 {
		if o, isString := rvals[1].(string); isString {
			entry.Object = o
		}
	}
	if len(rvals) > 2 {
		if a, isString := rvals[2].(string); isString {
			entry.Action = a
		}
	}
	if len(rvals) > 3 {
		if d, isString := rvals[3].(string); isString {
			entry.Domain = d
		}
	}
	return entry
}

// onLogBeforeEventInEnforce initializes logging for Enforce operation.
func (e *Enforcer) onLogBeforeEventInEnforce(rvals []interface{}) *log.LogEntry {
	if e.logger == nil {
		return nil
	}
	logEntry := e.createEnforceLogEntry(rvals)
	_ = e.logger.OnBeforeEvent(logEntry)
	return logEntry
}

// onLogAfterEventInEnforce finalizes logging for Enforce operation.
func (e *Enforcer) onLogAfterEventInEnforce(logEntry *log.LogEntry, allowed bool) {
	if e.logger != nil && logEntry != nil {
		logEntry.Allowed = allowed
		_ = e.logger.OnAfterEvent(logEntry)
	}
}

// logPolicyOperation logs a policy operation (add or remove) with before and after events.
func (e *Enforcer) logPolicyOperation(eventType log.EventType, sec string, rule []string, operation func() (bool, error)) (bool, error) {
	var logEntry *log.LogEntry
	if e.logger != nil && sec == "p" {
		logEntry = &log.LogEntry{
			EventType: eventType,
			Rules:     [][]string{rule},
		}
		_ = e.logger.OnBeforeEvent(logEntry)
	}

	ok, err := operation()

	if e.logger != nil && logEntry != nil {
		if ok && err == nil {
			logEntry.RuleCount = 1
		} else {
			logEntry.RuleCount = 0
			logEntry.Error = err
		}
		_ = e.logger.OnAfterEvent(logEntry)
	}

	return ok, err
```

`createEnforceLogEntry` 只把请求参数前四个字符串依次填入 subject、object、action、domain，非字符串位置保持空串；`onLogBeforeEventInEnforce` 与 `onLogAfterEventInEnforce` 在 logger 为空时跳过，所有 logger 返回错误都用 `_ =` 忽略。`logPolicyOperation` 仅在节为 `p` 时创建日志条目，按操作结果记录规则数为 1 或 0 并把错误写入条目。

### 27. TypedName 转义、解析与过滤

原文件 `typed_name.go` L25-84：
```go
// ErrInvalidTypedName is returned by ParseTypedName for a string that TypedName cannot produce.
var ErrInvalidTypedName = errors.New("invalid typed name")

var typedNameEscaper = strings.NewReplacer("%", "%25", ":", "%3A", "/", "%2F")

// TypedName returns the name of an entity of the given type, such as a user, group or team,
// for use in policies and requests. A name made of several parts, such as a team inside an
// organization, is passed as several parts.
//
// Different types or parts always give different names, whatever characters they contain,
// so a user named "admins" never matches the group "admins", and the organization
// "acme_t_dev" never matches the team "dev" of "acme":
//
//	TypedName("user", "admins")      // user:admins
//	TypedName("group", "admins")     // group:admins
//	TypedName("team", "acme", "dev") // team:acme/dev
//	TypedName("org", "acme/dev")     // org:acme%2Fdev
func TypedName(typ string, name string, parts ...string) string {
	var b strings.Builder
	b.WriteString(typedNameEscaper.Replace(typ))
	b.WriteByte(':')
	b.WriteString(typedNameEscaper.Replace(name))
	for _, part := range parts {
		b.WriteByte('/')
		b.WriteString(typedNameEscaper.Replace(part))
	}
	return b.String()
}

// ParseTypedName returns the type and parts of a name made by TypedName.
// It returns ErrInvalidTypedName for any other string.
func ParseTypedName(s string) (string, []string, error) {
	i := strings.IndexByte(s, ':')
	if i < 0 {
		return "", nil, ErrInvalidTypedName
	}
	typ, ok := unescapeTypedName(s[:i])
	if !ok {
		return "", nil, ErrInvalidTypedName
	}
	parts := strings.Split(s[i+1:], "/")
	for j, part := range parts {
		if parts[j], ok = unescapeTypedName(part); !ok {
			return "", nil, ErrInvalidTypedName
		}
	}
	return typ, parts, nil
}

// FilterTypedNames returns the names of the given type, for example the teams among
// the roles returned by GetImplicitRolesForUser.
func FilterTypedNames(names []string, typ string) []string {
	res := []string{}
	for _, name := range names {
		if t, _, err := ParseTypedName(name); err == nil && t == typ {
			res = append(res, name)
		}
	}
	return res
}
```

`TypedName` 用 `%25`、`%3A`、`%2F` 分别转义百分号、冒号与斜杠，再由类型、冒号、名称和以斜杠分隔的附加部分拼成带类型的名字，使同名不同类实体不互相匹配。`ParseTypedName` 按首个冒号拆出类型、按斜杠拆出部分并逐个反转义，任何保留字符或未知百分号序列都返回 `ErrInvalidTypedName`；`FilterTypedNames` 仅保留指定类型。
