# RBAC 角色管理与域条件逐段注释

边界声明：本文仅基于固定提交的静态阅读与源码文本分析；未安装 Casbin 或其依赖，未编译、未启动上游程序，未执行任何命令、求值、测试或网络访问，所有结论均未实测。

本文围绕 角色管理器接口、普通与条件角色图、域模式传播、RBAC API 与约束错误，对 `rbac/`、`rbac_api.go`、`rbac_api_with_domains.go` 与 `errors/` 下节选 26 处上游源码并逐段说明；按主题分为 6 个二级小节，每处节选使用从 1 连续编号的三级标题，标题下先给出原文标记行与代码围栏，再以中文段落讲解。所示为固定提交对象库中的原始行，节选范围已避开上游含占位标记的行；行号均按归档文件从 1 开始计数。

每个主题使用 `## 一、…` 形式的二级标题；每处节选使用 `### N. …` 三级标题并全篇连续编号，标题下为 `原文件` 加反引号包围的仓库相对路径与行号闭区间，下一行紧接代码围栏与原文，围栏后空一行附中文注释。围栏长度按节选内容中可能出现的反引号串自动加长，保证原文中的反引号不被误判为围栏结束。

返回 [专题 README](../README.md) 与 [拆解注释索引](README.md)。

## 一、RBAC 接口、角色节点与遍历

### 1. RoleManager 与 ConditionalRoleManager 接口

原文件 `rbac/role_manager.go` L20-82：
```go
type MatchingFunc func(arg1 string, arg2 string) bool

type LinkConditionFunc = func(args ...string) (bool, error)

// RoleManager provides interface to define the operations for managing roles.
type RoleManager interface {
	// Clear clears all stored data and resets the role manager to the initial state.
	Clear() error
	// AddLink adds the inheritance link between two roles. role: name1 and role: name2.
	// domain is a prefix to the roles (can be used for other purposes).
	AddLink(name1 string, name2 string, domain ...string) error
	// Deprecated: BuildRelationship is no longer required
	BuildRelationship(name1 string, name2 string, domain ...string) error
	// DeleteLink deletes the inheritance link between two roles. role: name1 and role: name2.
	// domain is a prefix to the roles (can be used for other purposes).
	DeleteLink(name1 string, name2 string, domain ...string) error
	// HasLink determines whether a link exists between two roles. role: name1 inherits role: name2.
	// domain is a prefix to the roles (can be used for other purposes).
	HasLink(name1 string, name2 string, domain ...string) (bool, error)
	// GetRoles gets the roles that a user inherits.
	// domain is a prefix to the roles (can be used for other purposes).
	GetRoles(name string, domain ...string) ([]string, error)
	// GetUsers gets the users that inherits a role.
	// domain is a prefix to the users (can be used for other purposes).
	GetUsers(name string, domain ...string) ([]string, error)
	// GetImplicitRoles gets the implicit roles that a user inherits, respecting maxHierarchyLevel.
	// domain is a prefix to the roles (can be used for other purposes).
	GetImplicitRoles(name string, domain ...string) ([]string, error)
	// GetImplicitUsers gets the implicit users that inherits a role, respecting maxHierarchyLevel.
	// domain is a prefix to the users (can be used for other purposes).
	GetImplicitUsers(name string, domain ...string) ([]string, error)
	// GetDomains gets domains that a user has
	GetDomains(name string) ([]string, error)
	// GetAllDomains gets all domains
	GetAllDomains() ([]string, error)
	// PrintRoles prints all the roles to log.
	PrintRoles() error
	// Match matches the domain with the pattern
	Match(str string, pattern string) bool
	// AddMatchingFunc adds the matching function
	AddMatchingFunc(name string, fn MatchingFunc)
	// AddDomainMatchingFunc adds the domain matching function
	AddDomainMatchingFunc(name string, fn MatchingFunc)
	// DeleteDomain deletes all data of a domain in the role manager.
	DeleteDomain(domain string) error
}

// ConditionalRoleManager provides interface to define the operations for managing roles.
// Link with conditions is supported.
type ConditionalRoleManager interface {
	RoleManager

	// AddLinkConditionFunc Add condition function fn for Link userName->roleName,
	// when fn returns true, Link is valid, otherwise invalid
	AddLinkConditionFunc(userName, roleName string, fn LinkConditionFunc)
	// SetLinkConditionFuncParams Sets the parameters of the condition function fn for Link userName->roleName
	SetLinkConditionFuncParams(userName, roleName string, params ...string)
	// AddDomainLinkConditionFunc Add condition function fn for Link userName-> {roleName, domain},
	// when fn returns true, Link is valid, otherwise invalid
	AddDomainLinkConditionFunc(user string, role string, domain string, fn LinkConditionFunc)
	// SetDomainLinkConditionFuncParams Sets the parameters of the condition function fn
	// for Link userName->{roleName, domain}
	SetDomainLinkConditionFuncParams(user string, role string, domain string, params ...string)
```

接口文件把匹配函数定义为 `func(arg1, arg2 string) bool`，把链接条件函数定义为可变字符串参数并返回布尔与错误的别名。`RoleManager` 涵盖清空、增删链接、判链、查角色/用户/隐式集合、查域、打印、匹配与域删除；`ConditionalRoleManager` 内嵌前者并增加普通与域两套链接条件函数及参数设置方法。

### 2. ContextRoleManager 的带上下文扩展

原文件 `rbac/context_role_manager.go` L22-49：
```go
// ContextRoleManager provides a context-aware interface to define the operations for managing roles.
// Prefer this over RoleManager interface for context propagation, which is useful for things like handling
// request timeouts.
type ContextRoleManager interface {
	RoleManager

	// ClearCtx clears all stored data and resets the role manager to the initial state with context.
	ClearCtx(ctx context.Context) error
	// AddLinkCtx adds the inheritance link between two roles. role: name1 and role: name2 with context.
	// domain is a prefix to the roles (can be used for other purposes).
	AddLinkCtx(ctx context.Context, name1 string, name2 string, domain ...string) error
	// DeleteLinkCtx deletes the inheritance link between two roles. role: name1 and role: name2 with context.
	// domain is a prefix to the roles (can be used for other purposes).
	DeleteLinkCtx(ctx context.Context, name1 string, name2 string, domain ...string) error
	// HasLinkCtx determines whether a link exists between two roles. role: name1 inherits role: name2 with context.
	// domain is a prefix to the roles (can be used for other purposes).
	HasLinkCtx(ctx context.Context, name1 string, name2 string, domain ...string) (bool, error)
	// GetRolesCtx gets the roles that a user inherits with context.
	// domain is a prefix to the roles (can be used for other purposes).
	GetRolesCtx(ctx context.Context, name string, domain ...string) ([]string, error)
	// GetUsersCtx gets the users that inherits a role with context.
	// domain is a prefix to the users (can be used for other purposes).
	GetUsersCtx(ctx context.Context, name string, domain ...string) ([]string, error)
	// GetDomainsCtx gets domains that a user has with context.
	GetDomainsCtx(ctx context.Context, name string) ([]string, error)
	// GetAllDomainsCtx gets all domains with context.
	GetAllDomainsCtx(ctx context.Context) ([]string, error)
}
```

`ContextRoleManager` 内嵌 `RoleManager` 并补充带 `context.Context` 的 `ClearCtx`、`AddLinkCtx`、`DeleteLinkCtx`、`HasLinkCtx` 及查询方法，接口本身不规定取消或超时的具体处理方式，由实现决定如何把上下文传给外部存储或计算。

### 3. Role 节点结构与双向链接字段

原文件 `rbac/default-role-manager/role_manager.go` L28-51：
```go
const defaultDomain string = ""

// Role represents the data structure for a role in RBAC.
type Role struct {
	name                       string
	roles                      *sync.Map
	users                      *sync.Map
	matched                    *sync.Map
	matchedBy                  *sync.Map
	linkConditionFuncMap       *sync.Map
	linkConditionFuncParamsMap *sync.Map
}

func newRole(name string) *Role {
	r := Role{}
	r.name = name
	r.roles = &sync.Map{}
	r.users = &sync.Map{}
	r.matched = &sync.Map{}
	r.matchedBy = &sync.Map{}
	r.linkConditionFuncMap = &sync.Map{}
	r.linkConditionFuncParamsMap = &sync.Map{}
	return &r
}
```

`defaultDomain` 固定为空串，`Role` 节点用六个 `sync.Map` 分别保存直接角色、直接用户、匹配到的角色、反向匹配来源、链接条件函数与条件参数，所有集合在构造时即分配。节点之间的链接是双向维护的：`addRole` 同时写入对方的用户集合，为正向与反向遍历提供基础。

### 4. 角色与用户遍历及匹配关系展开

原文件 `rbac/default-role-manager/role_manager.go` L94-139：
```go
func (r *Role) rangeRoles(fn func(key, value interface{}) bool) {
	r.roles.Range(fn)
	r.roles.Range(func(key, value interface{}) bool {
		role := value.(*Role)
		role.matched.Range(fn)
		return true
	})
	r.matchedBy.Range(func(key, value interface{}) bool {
		role := value.(*Role)
		role.roles.Range(fn)
		return true
	})
}

func (r *Role) rangeUsers(fn func(key, value interface{}) bool) {
	r.users.Range(fn)
	r.users.Range(func(key, value interface{}) bool {
		role := value.(*Role)
		role.matched.Range(fn)
		return true
	})
	r.matchedBy.Range(func(key, value interface{}) bool {
		role := value.(*Role)
		role.users.Range(fn)
		return true
	})
}

func (r *Role) getRoles() []string {
	var names []string
	r.rangeRoles(func(key, value interface{}) bool {
		names = append(names, key.(string))
		return true
	})
	return util.RemoveDuplicateElement(names)
}

func (r *Role) getUsers() []string {
	var names []string
	r.rangeUsers(func(key, value interface{}) bool {
		names = append(names, key.(string))
		return true
	})
	return names
}

```

`rangeRoles` 合并三类边：当前节点的直接角色、每个直接角色通过 `matched` 关联的模式角色、以及通过 `matchedBy` 反查到的来源角色所拥有的直接角色；`rangeUsers` 对用户集合做对称展开。`getRoles` 与 `getUsers` 把遍历结果键名收集成字符串切片，因而模式匹配关系会参与直接查询结果。

## 二、默认角色管理器：匹配、链接与隐式查询

### 5. RoleManagerImpl 结构、重建与 Match

原文件 `rbac/default-role-manager/role_manager.go` L184-242：
```go
// RoleManagerImpl provides a default implementation for the RoleManager interface.
type RoleManagerImpl struct {
	allRoles           *sync.Map
	maxHierarchyLevel  int
	matchingFunc       rbac.MatchingFunc
	domainMatchingFunc rbac.MatchingFunc
	matchingFuncCache  *util.SyncLRUCache
	mutex              sync.Mutex
}

// NewRoleManagerImpl is the constructor for creating an instance of the
// default RoleManager implementation.
func NewRoleManagerImpl(maxHierarchyLevel int) *RoleManagerImpl {
	rm := RoleManagerImpl{}
	_ = rm.Clear() // init allRoles and matchingFuncCache
	rm.maxHierarchyLevel = maxHierarchyLevel
	return &rm
}

// use this constructor to avoid rebuild of AddMatchingFunc.
func newRoleManagerWithMatchingFunc(maxHierarchyLevel int, fn rbac.MatchingFunc) *RoleManagerImpl {
	rm := NewRoleManagerImpl(maxHierarchyLevel)
	rm.matchingFunc = fn
	return rm
}

// rebuilds role cache.
func (rm *RoleManagerImpl) rebuild() {
	roles := rm.allRoles
	_ = rm.Clear()
	rangeLinks(roles, func(name1, name2 string, domain ...string) bool {
		_ = rm.AddLink(name1, name2, domain...)
		return true
	})
}

func (rm *RoleManagerImpl) Match(str string, pattern string) bool {
	if str == pattern {
		return true
	}

	if rm.matchingFunc != nil {
		return rm.matchingFunc(str, pattern)
	} else {
		return false
	}
}

func (rm *RoleManagerImpl) rangeMatchingRoles(name string, isPattern bool, fn func(role *Role) bool) {
	rm.allRoles.Range(func(key, value interface{}) bool {
		name2 := key.(string)
		if isPattern && name != name2 && rm.Match(name2, name) {
			fn(value.(*Role))
		} else if !isPattern && name != name2 && rm.Match(name, name2) {
			fn(value.(*Role))
		}
		return true
	})
}
```

`RoleManagerImpl` 保存全部角色、最大层级、角色与域匹配函数、容量 100 的同步 LRU 匹配缓存以及互斥锁；构造函数先 `Clear` 初始化 `allRoles` 与缓存，再设置层级。`rebuild` 先取出旧节点集合、清空结构、按旧链接逐条重新添加；`Match` 先判字符串相等，再调用角色匹配函数；`rangeMatchingRoles` 双向枚举模式匹配节点。

### 6. getRole 创建节点与模式匹配登记

原文件 `rbac/default-role-manager/role_manager.go` L252-274：
```go
func (rm *RoleManagerImpl) getRole(name string) (r *Role, created bool) {
	var role *Role
	var ok bool

	if role, ok = rm.load(name); !ok {
		role = newRole(name)
		rm.allRoles.Store(name, role)

		if rm.matchingFunc != nil {
			rm.rangeMatchingRoles(name, false, func(r *Role) bool {
				r.addMatch(role)
				return true
			})

			rm.rangeMatchingRoles(name, true, func(r *Role) bool {
				role.addMatch(r)
				return true
			})
		}
	}

	return role, !ok
}
```

`getRole` 在不存在时创建新节点并写入 `allRoles`；若配置了角色匹配函数，会分别调用 `rangeMatchingRoles` 的两种方向，把新角色与既有匹配节点互记到 `matched` 与 `matchedBy`。返回值中的 `created` 标记让 `HasLink` 等查询可以在结束后删除临时节点，避免未知名称污染角色图。

### 7. 匹配函数设置、重建与清空语义

原文件 `rbac/default-role-manager/role_manager.go` L290-306：
```go
// AddMatchingFunc support use pattern in g.
func (rm *RoleManagerImpl) AddMatchingFunc(name string, fn rbac.MatchingFunc) {
	rm.matchingFunc = fn
	rm.rebuild()
}

// AddDomainMatchingFunc support use domain pattern in g.
func (rm *RoleManagerImpl) AddDomainMatchingFunc(name string, fn rbac.MatchingFunc) {
	rm.domainMatchingFunc = fn
}

// Clear clears all stored data and resets the role manager to the initial state.
func (rm *RoleManagerImpl) Clear() error {
	rm.matchingFuncCache = util.NewSyncLRUCache(100)
	rm.allRoles = &sync.Map{}
	return nil
}
```

`AddMatchingFunc` 设置角色匹配函数后会立即调用 `rebuild` 重建匹配关系；`AddDomainMatchingFunc` 仅保存域匹配函数，不重建域图。`Clear` 重新创建容量 100 的匹配缓存并清空 `allRoles`，但不重置 `maxHierarchyLevel` 与已设置的匹配函数。

### 8. 普通链接增删、HasLink 与 BFS 层级

原文件 `rbac/default-role-manager/role_manager.go` L308-366：
```go
// AddLink adds the inheritance link between role: name1 and role: name2.
// aka role: name1 inherits role: name2.
func (rm *RoleManagerImpl) AddLink(name1 string, name2 string, domains ...string) error {
	user, _ := rm.getRole(name1)
	role, _ := rm.getRole(name2)
	user.addRole(role)
	return nil
}

// DeleteLink deletes the inheritance link between role: name1 and role: name2.
// aka role: name1 does not inherit role: name2 any more.
func (rm *RoleManagerImpl) DeleteLink(name1 string, name2 string, domains ...string) error {
	user, _ := rm.getRole(name1)
	role, _ := rm.getRole(name2)
	user.removeRole(role)
	return nil
}

// HasLink determines whether role: name1 inherits role: name2.
func (rm *RoleManagerImpl) HasLink(name1 string, name2 string, domains ...string) (bool, error) {
	if name1 == name2 || (rm.matchingFunc != nil && rm.Match(name1, name2)) {
		return true, nil
	}

	// Lock to prevent race conditions between getRole and removeRole
	rm.mutex.Lock()
	defer rm.mutex.Unlock()

	user, userCreated := rm.getRole(name1)
	role, roleCreated := rm.getRole(name2)

	if userCreated {
		defer rm.removeRole(user.name)
	}
	if roleCreated {
		defer rm.removeRole(role.name)
	}

	return rm.hasLinkHelper(role.name, map[string]*Role{user.name: user}, rm.maxHierarchyLevel), nil
}

func (rm *RoleManagerImpl) hasLinkHelper(targetName string, roles map[string]*Role, level int) bool {
	if level < 0 || len(roles) == 0 {
		return false
	}

	nextRoles := map[string]*Role{}
	for _, role := range roles {
		if targetName == role.name || (rm.matchingFunc != nil && rm.Match(role.name, targetName)) {
			return true
		}
		role.rangeRoles(func(key, value interface{}) bool {
			nextRoles[key.(string)] = value.(*Role)
			return true
		})
	}

	return rm.hasLinkHelper(targetName, nextRoles, level-1)
}
```

普通管理器的 `AddLink`/`DeleteLink` 忽略 `domains` 参数，只是取得两节点并增删直接链接。`HasLink` 先做相等或角色匹配的快速判断，再持有互斥锁取得节点并对临时创建节点延迟删除；`hasLinkHelper` 以广度优先逐层展开，先检查当前层角色名是否等于目标或匹配目标，再把所有后继角色送入下一层，`level < 0` 或集合为空时返回假。

### 9. 隐式角色与用户查询的层级约束

原文件 `rbac/default-role-manager/role_manager.go` L387-415：
```go
// GetImplicitRoles gets the implicit roles that a user inherits, respecting maxHierarchyLevel.
func (rm *RoleManagerImpl) GetImplicitRoles(name string, domain ...string) ([]string, error) {
	user, created := rm.getRole(name)
	if created {
		defer rm.removeRole(user.name)
	}

	var res []string
	roleSet := make(map[string]bool)
	roleSet[name] = true
	roles := map[string]*Role{user.name: user}

	return rm.getImplicitRolesHelper(roles, roleSet, res, 0), nil
}

// GetImplicitUsers gets the implicit users that inherits a role, respecting maxHierarchyLevel.
func (rm *RoleManagerImpl) GetImplicitUsers(name string, domain ...string) ([]string, error) {
	role, created := rm.getRole(name)
	if created {
		defer rm.removeRole(role.name)
	}

	var res []string
	userSet := make(map[string]bool)
	userSet[name] = true
	users := map[string]*Role{role.name: role}

	return rm.getImplicitUsersHelper(users, userSet, res, 0), nil
}
```

`GetImplicitRoles` 与 `GetImplicitUsers` 都以起点名称初始化已访问集合，并调用带层级参数的辅助函数收集间接节点；由此可见隐式查询不是 Unlimited 遍历，而是受构造时的 `maxHierarchyLevel` 约束，且临时创建的起点节点会在返回前清理。

### 10. 普通管理器的域占位与链接复制

原文件 `rbac/default-role-manager/role_manager.go` L468-505：
```go
func (rm *RoleManagerImpl) GetDomains(name string) ([]string, error) {
	domains := []string{defaultDomain}
	return domains, nil
}

// GetAllDomains gets all domains.
func (rm *RoleManagerImpl) GetAllDomains() ([]string, error) {
	domains := []string{defaultDomain}
	return domains, nil
}

func (rm *RoleManagerImpl) copyFrom(other *RoleManagerImpl) {
	other.Range(func(name1, name2 string, domain ...string) bool {
		_ = rm.AddLink(name1, name2, domain...)
		return true
	})
}

func rangeLinks(users *sync.Map, fn func(name1, name2 string, domain ...string) bool) {
	users.Range(func(_, value interface{}) bool {
		user := value.(*Role)
		user.roles.Range(func(key, _ interface{}) bool {
			roleName := key.(string)
			return fn(user.name, roleName, defaultDomain)
		})
		return true
	})
}

func (rm *RoleManagerImpl) Range(fn func(name1, name2 string, domain ...string) bool) {
	rangeLinks(rm.allRoles, fn)
}

// Deprecated: BuildRelationship is no longer required.
func (rm *RoleManagerImpl) BuildRelationship(name1 string, name2 string, domain ...string) error {
	return nil
}

```

`RoleManagerImpl.GetDomains` 固定返回包含空字符串的单元素切片，`GetAllDomains` 固定返回 `[""]`，因为普通管理器没有域概念。`copyFrom` 通过 `Range` 把另一管理器的链接逐条复制过来；`rangeLinks` 只遍历每个节点的 `roles` 直接边并使用默认空域作为回调域参数，`BuildRelationship` 是空实现。

## 三、域管理器与域模式链接传播

### 11. DomainManager 结构、匹配函数转发与重建

原文件 `rbac/default-role-manager/role_manager.go` L506-560：
```go
type DomainManager struct {
	rmMap              *sync.Map
	maxHierarchyLevel  int
	matchingFunc       rbac.MatchingFunc
	domainMatchingFunc rbac.MatchingFunc
	matchingFuncCache  *util.SyncLRUCache

	// domains each link is added in, the role managers also hold links inherited from domain patterns
	links   map[roleLink][]string
	linksMu sync.Mutex
}

type roleLink struct {
	name1 string
	name2 string
}

// NewDomainManager is the constructor for creating an instance of the
// default DomainManager implementation.
func NewDomainManager(maxHierarchyLevel int) *DomainManager {
	dm := &DomainManager{}
	_ = dm.Clear() // init rmMap and rmCache
	dm.maxHierarchyLevel = maxHierarchyLevel
	return dm
}

// AddMatchingFunc support use pattern in g.
func (dm *DomainManager) AddMatchingFunc(name string, fn rbac.MatchingFunc) {
	dm.matchingFunc = fn
	dm.rmMap.Range(func(key, value interface{}) bool {
		value.(*RoleManagerImpl).AddMatchingFunc(name, fn)
		return true
	})
}

// AddDomainMatchingFunc support use domain pattern in g.
func (dm *DomainManager) AddDomainMatchingFunc(name string, fn rbac.MatchingFunc) {
	dm.domainMatchingFunc = fn
	dm.rmMap.Range(func(key, value interface{}) bool {
		value.(*RoleManagerImpl).AddDomainMatchingFunc(name, fn)
		return true
	})
	dm.rebuild()
}

// rebuilds the map of RoleManagers from the added links.
func (dm *DomainManager) rebuild() {
	links := dm.takeLinks()
	_ = dm.Clear()
	for link, domains := range links {
		for _, domain := range domains {
			_ = dm.AddLink(link.name1, link.name2, domain)
		}
	}
}
```

`DomainManager` 用 `rmMap` 按域保存独立的 `RoleManagerImpl`，并用 `links map[roleLink][]string` 记录每条链接被显式加入过的域，以支持域模式传播后的精确删除。`AddMatchingFunc` 向已有域管理器逐个转发；`AddDomainMatchingFunc` 除转发外还调用 `rebuild`，从原始链接记录重建全部域图。

### 12. 链接域记录、linkGranted 与受影响域遍历

原文件 `rbac/default-role-manager/role_manager.go` L578-655：
```go
func (dm *DomainManager) addLinkRecord(name1, name2, domain string) {
	dm.linksMu.Lock()
	defer dm.linksMu.Unlock()
	link := roleLink{name1, name2}
	for _, domain2 := range dm.links[link] {
		if domain2 == domain {
			return
		}
	}
	dm.links[link] = append(dm.links[link], domain)
}

// deleteLinkRecord returns the domains in which the link is still added.
func (dm *DomainManager) deleteLinkRecord(name1, name2, domain string) []string {
	dm.linksMu.Lock()
	defer dm.linksMu.Unlock()
	link := roleLink{name1, name2}
	domains := removeDomain(dm.links[link], domain)
	if len(domains) == 0 {
		delete(dm.links, link)
		return nil
	}
	dm.links[link] = domains
	return append([]string(nil), domains...)
}

func removeDomain(domains []string, domain string) []string {
	for i, domain2 := range domains {
		if domain2 == domain {
			last := len(domains) - 1
			domains[i] = domains[last]
			domains[last] = ""
			return domains[:last]
		}
	}
	return domains
}

func (dm *DomainManager) linkGranted(domain string, grantDomains []string) bool {
	for _, grantDomain := range grantDomains {
		if dm.Match(domain, grantDomain) {
			return true
		}
	}
	return false
}

func (dm *DomainManager) getDomain(domains ...string) (domain string, err error) {
	switch len(domains) {
	case 0:
		return defaultDomain, nil
	default:
		return domains[0], nil
	}
}

func (dm *DomainManager) Match(str string, pattern string) bool {
	if str == pattern {
		return true
	}

	if dm.domainMatchingFunc != nil {
		return dm.domainMatchingFunc(str, pattern)
	} else {
		return false
	}
}

func (dm *DomainManager) rangeAffectedRoleManagers(domain string, fn func(domain2 string, rm *RoleManagerImpl)) {
	if dm.domainMatchingFunc != nil {
		dm.rmMap.Range(func(key, value interface{}) bool {
			domain2 := key.(string)
			if domain != domain2 && dm.Match(domain2, domain) {
				fn(domain2, value.(*RoleManagerImpl))
			}
			return true
		})
	}
```

`addLinkRecord` 对同一链接的同一域去重；`deleteLinkRecord` 删除一个域记录并返回该链接仍被授予的其他域，供上层判断是否真正删除边。`linkGranted` 用域匹配函数判断某域是否仍被任一授权域模式覆盖；`rangeAffectedRoleManagers` 只枚举被传入域作为模式所匹配的其他域管理器。

### 13. 域管理器创建、链接传播与延迟删除

原文件 `rbac/default-role-manager/role_manager.go` L666-735：
```go
func (dm *DomainManager) getRoleManager(domain string, store bool) *RoleManagerImpl {
	var rm *RoleManagerImpl
	var ok bool

	if rm, ok = dm.load(domain); !ok {
		rm = newRoleManagerWithMatchingFunc(dm.maxHierarchyLevel, dm.matchingFunc)
		if store {
			dm.rmMap.Store(domain, rm)
		}
		if dm.domainMatchingFunc != nil {
			dm.rmMap.Range(func(key, value interface{}) bool {
				domain2 := key.(string)
				rm2 := value.(*RoleManagerImpl)
				if domain != domain2 && dm.Match(domain, domain2) {
					rm.copyFrom(rm2)
				}
				return true
			})
		}
	}
	return rm
}

// AddLink adds the inheritance link between role: name1 and role: name2.
// aka role: name1 inherits role: name2.
func (dm *DomainManager) AddLink(name1 string, name2 string, domains ...string) error {
	domain, err := dm.getDomain(domains...)
	if err != nil {
		return err
	}
	dm.addLinkRecord(name1, name2, domain)
	roleManager := dm.getRoleManager(domain, true) // create role manager if it does not exist
	_ = roleManager.AddLink(name1, name2, domains...)

	dm.rangeAffectedRoleManagers(domain, func(_ string, rm *RoleManagerImpl) {
		_ = rm.AddLink(name1, name2, domains...)
	})
	return nil
}

// DeleteLink deletes the inheritance link between role: name1 and role: name2.
// aka role: name1 does not inherit role: name2 any more.
func (dm *DomainManager) DeleteLink(name1 string, name2 string, domains ...string) error {
	domain, err := dm.getDomain(domains...)
	if err != nil {
		return err
	}
	grantDomains := dm.deleteLinkRecord(name1, name2, domain)
	roleManager := dm.getRoleManager(domain, true) // create role manager if it does not exist
	if !dm.linkGranted(domain, grantDomains) {
		_ = roleManager.DeleteLink(name1, name2, domains...)
	}

	dm.rangeAffectedRoleManagers(domain, func(domain2 string, rm *RoleManagerImpl) {
		if !dm.linkGranted(domain2, grantDomains) {
			_ = rm.DeleteLink(name1, name2, domains...)
		}
	})
	return nil
}

// HasLink determines whether role: name1 inherits role: name2.
func (dm *DomainManager) HasLink(name1 string, name2 string, domains ...string) (bool, error) {
	domain, err := dm.getDomain(domains...)
	if err != nil {
		return false, err
	}
	rm := dm.getRoleManager(domain, false)
	return rm.HasLink(name1, name2, domains...)
}
```

`getRoleManager` 在按需创建域管理器时，如果存在域匹配函数，会遍历现有域并把被新模式覆盖的域图复制到新管理器；`AddLink` 记录链接、向本域添加，并传播到受影响的模式匹配域。`DeleteLink` 只有在某域不再被其他授权域覆盖时才实际删边；`HasLink` 不存储新管理器，直接在对应域实例上查询。

### 14. 域查询、域删除与基础包装类型

原文件 `rbac/default-role-manager/role_manager.go` L784-844：
```go
func (dm *DomainManager) GetDomains(name string) ([]string, error) {
	var domains []string
	dm.rmMap.Range(func(key, value interface{}) bool {
		domain := key.(string)
		rm := value.(*RoleManagerImpl)
		role, created := rm.getRole(name)
		if created {
			defer rm.removeRole(role.name)
		}
		if len(role.getUsers()) > 0 || len(role.getRoles()) > 0 {
			domains = append(domains, domain)
		}
		return true
	})
	return domains, nil
}

// GetAllDomains gets all domains.
func (dm *DomainManager) GetAllDomains() ([]string, error) {
	var domains []string
	dm.rmMap.Range(func(key, value interface{}) bool {
		domains = append(domains, key.(string))
		return true
	})
	return domains, nil
}

// Deprecated: BuildRelationship is no longer required.
func (dm *DomainManager) BuildRelationship(name1 string, name2 string, domain ...string) error {
	return nil
}

// DeleteDomain deletes the specified domain from DomainManager.
func (dm *DomainManager) DeleteDomain(domain string) error {
	dm.rmMap.Delete(domain)
	dm.linksMu.Lock()
	for link, domains := range dm.links {
		if domains = removeDomain(domains, domain); len(domains) == 0 {
			delete(dm.links, link)
		} else {
			dm.links[link] = domains
		}
	}
	dm.linksMu.Unlock()
	return nil
}

type RoleManager struct {
	*DomainManager
}

func NewRoleManager(maxHierarchyLevel int) *RoleManager {
	rm := &RoleManager{}
	rm.DomainManager = NewDomainManager(maxHierarchyLevel)
	return rm
}

// DeleteDomain does nothing for RoleManagerImpl (no domain concept).
func (rm *RoleManagerImpl) DeleteDomain(domain string) error {
	return errors.New("DeleteDomain is not supported by RoleManagerImpl (no domain concept)")
}
```

`DomainManager.GetDomains` 遍历各域管理器，返回该名称在其中拥有用户或角色节点的域；`GetAllDomains` 返回 `rmMap` 的全部键。`DeleteDomain` 删除域管理器并同步清理链接记录中的该域；`RoleManager` 只是内嵌 `*DomainManager` 的包装，而 `RoleManagerImpl.DeleteDomain` 明确返回不支持错误。

## 四、条件角色管理器与条件域管理器

### 15. ConditionalRoleManager 与条件感知 HasLink

原文件 `rbac/default-role-manager/role_manager.go` L846-898：
```go
type ConditionalRoleManager struct {
	RoleManagerImpl
}

func (crm *ConditionalRoleManager) copyFrom(other *ConditionalRoleManager) {
	other.Range(func(name1, name2 string, domain ...string) bool {
		_ = crm.AddLink(name1, name2, domain...)
		if src, ok := other.load(name1); ok {
			dst, _ := crm.getRole(name1)
			dst.copyLinkConditions(src, name2)
		}
		return true
	})
}

// use this constructor to avoid rebuild of AddMatchingFunc.
func newConditionalRoleManagerWithMatchingFunc(maxHierarchyLevel int, fn rbac.MatchingFunc) *ConditionalRoleManager {
	rm := NewConditionalRoleManager(maxHierarchyLevel)
	rm.matchingFunc = fn
	return rm
}

// NewConditionalRoleManager is the constructor for creating an instance of the
// ConditionalRoleManager implementation.
func NewConditionalRoleManager(maxHierarchyLevel int) *ConditionalRoleManager {
	rm := ConditionalRoleManager{}
	_ = rm.Clear() // init allRoles and matchingFuncCache
	rm.maxHierarchyLevel = maxHierarchyLevel
	return &rm
}

// HasLink determines whether role: name1 inherits role: name2.
func (crm *ConditionalRoleManager) HasLink(name1 string, name2 string, domains ...string) (bool, error) {
	if name1 == name2 || (crm.matchingFunc != nil && crm.Match(name1, name2)) {
		return true, nil
	}

	// Lock to prevent race conditions between getRole and removeRole
	crm.mutex.Lock()
	defer crm.mutex.Unlock()

	user, userCreated := crm.getRole(name1)
	role, roleCreated := crm.getRole(name2)

	if userCreated {
		defer crm.removeRole(user.name)
	}
	if roleCreated {
		defer crm.removeRole(role.name)
	}

	return crm.hasLinkHelper(role.name, map[string]*Role{user.name: user}, crm.maxHierarchyLevel, domains...), nil
}
```

`ConditionalRoleManager` 内嵌普通管理器并扩展条件复制与条件感知的 `HasLink`；`copyFrom` 在复制链接时一并复制该链接对应角色的条件函数与参数。`HasLink` 同样先做相等/模式匹配短路，再在锁内临时建节点并调用带域参数的条件 BFS；与普通管理器不同，搜索过程会逐边检查条件函数。

### 16. 条件 BFS、链接条件函数与错误吞并

原文件 `rbac/default-role-manager/role_manager.go` L900-976：
```go
// hasLinkHelper use the Breadth First Search algorithm to traverse the Role tree
// Judging whether the user has a role (has link) is to judge whether the role node can be reached from the user node.
func (crm *ConditionalRoleManager) hasLinkHelper(targetName string, roles map[string]*Role, level int, domains ...string) bool {
	if level < 0 || len(roles) == 0 {
		return false
	}
	nextRoles := map[string]*Role{}
	for _, role := range roles {
		if targetName == role.name || (crm.matchingFunc != nil && crm.Match(role.name, targetName)) {
			return true
		}
		role.rangeRoles(func(key, value interface{}) bool {
			nextRole := value.(*Role)
			return crm.getNextRoles(role, nextRole, domains, nextRoles)
		})
	}

	return crm.hasLinkHelper(targetName, nextRoles, level-1, domains...)
}

func (crm *ConditionalRoleManager) getNextRoles(currentRole, nextRole *Role, domains []string, nextRoles map[string]*Role) bool {
	passLinkConditionFunc, err := crm.checkLinkCondition(currentRole.name, nextRole.name, domains)
	if err != nil {
		// Logger has been removed - error is ignored
		return false
	}

	if passLinkConditionFunc {
		nextRoles[nextRole.name] = nextRole
	}

	return true
}

func (crm *ConditionalRoleManager) checkLinkCondition(name1, name2 string, domain []string) (bool, error) {
	passLinkConditionFunc := true
	var err error

	if len(domain) == 0 {
		if linkConditionFunc, existLinkCondition := crm.GetLinkConditionFunc(name1, name2); existLinkCondition {
			params, _ := crm.GetLinkConditionFuncParams(name1, name2)
			passLinkConditionFunc, err = linkConditionFunc(params...)
		}
	} else {
		if linkConditionFunc, existLinkCondition := crm.GetDomainLinkConditionFunc(name1, name2, domain[0]); existLinkCondition {
			params, _ := crm.GetLinkConditionFuncParams(name1, name2, domain[0])
			passLinkConditionFunc, err = linkConditionFunc(params...)
		} else if crm.domainMatchingFunc != nil {
			return crm.checkPatternLinkCondition(name1, name2, domain[0])
		}
	}

	return passLinkConditionFunc, err
}

// checkPatternLinkCondition checks the conditions of the links inherited from the domain patterns matching domain.
func (crm *ConditionalRoleManager) checkPatternLinkCondition(name1, name2, domain string) (bool, error) {
	passLinkConditionFunc := true
	var err error

	user, ok := crm.load(name1)
	if !ok {
		return passLinkConditionFunc, nil
	}

	user.linkConditionFuncMap.Range(func(key, value interface{}) bool {
		k := key.(linkConditionFuncKey)
		if k.roleName != name2 || k.domainName == domain || !crm.domainMatchingFunc(domain, k.domainName) {
			return true
		}
		params, _ := crm.GetLinkConditionFuncParams(name1, name2, k.domainName)
		passLinkConditionFunc, err = value.(rbac.LinkConditionFunc)(params...)
		return err == nil && !passLinkConditionFunc
	})

	return passLinkConditionFunc, err
}
```

条件版 `hasLinkHelper` 对每条可达边调用 `getNextRoles`，只有 `checkLinkCondition` 返回真才把目标节点放入下一层，条件函数返回错误时该边被直接丢弃。`checkLinkCondition` 无域时查 `defaultDomain` 条件，有域时先查精确域条件；若无精确条件且存在域匹配函数，则进入 `checkPatternLinkCondition` 遍历所有匹配域的条件并在首个失败处停止。

### 17. ConditionalDomainManager 组合与域条件查询范围

原文件 `rbac/default-role-manager/role_manager.go` L1192-1257：
```go
type ConditionalDomainManager struct {
	ConditionalRoleManager
	DomainManager
}

// NewConditionalDomainManager is the constructor for creating an instance of the
// ConditionalDomainManager implementation.
func NewConditionalDomainManager(maxHierarchyLevel int) *ConditionalDomainManager {
	rm := ConditionalDomainManager{}
	_ = rm.Clear() // init allRoles and matchingFuncCache
	rm.maxHierarchyLevel = maxHierarchyLevel
	return &rm
}

func (cdm *ConditionalDomainManager) load(name interface{}) (value *ConditionalRoleManager, ok bool) {
	if r, ok := cdm.rmMap.Load(name); ok {
		return r.(*ConditionalRoleManager), true
	}
	return nil, false
}

func (cdm *ConditionalDomainManager) rangeAffectedConditionalRoleManagers(domain string, fn func(domain2 string, rm *ConditionalRoleManager)) {
	if cdm.domainMatchingFunc != nil {
		cdm.rmMap.Range(func(key, value interface{}) bool {
			domain2 := key.(string)
			if domain != domain2 && cdm.Match(domain2, domain) {
				fn(domain2, value.(*ConditionalRoleManager))
			}
			return true
		})
	}
}

// rangeLinkConditionalRoleManagers calls fn on the role managers that check the links of domain:
// the role manager of domain and those of the domains matched by domain as a pattern.
func (cdm *ConditionalDomainManager) rangeLinkConditionalRoleManagers(domain string, fn func(rm *ConditionalRoleManager)) {
	fn(cdm.getConditionalRoleManager(domain, true))
	cdm.rangeAffectedConditionalRoleManagers(domain, func(_ string, rm *ConditionalRoleManager) {
		fn(rm)
	})
}

// load or create a ConditionalRoleManager instance of domain.
func (cdm *ConditionalDomainManager) getConditionalRoleManager(domain string, store bool) *ConditionalRoleManager {
	var rm *ConditionalRoleManager
	var ok bool

	if rm, ok = cdm.load(domain); !ok {
		rm = newConditionalRoleManagerWithMatchingFunc(cdm.maxHierarchyLevel, cdm.matchingFunc)
		rm.domainMatchingFunc = cdm.domainMatchingFunc
		if store {
			cdm.rmMap.Store(domain, rm)
		}
		if cdm.domainMatchingFunc != nil {
			cdm.rmMap.Range(func(key, value interface{}) bool {
				domain2 := key.(string)
				rm2 := value.(*ConditionalRoleManager)
				if domain != domain2 && cdm.Match(domain, domain2) {
					rm.copyFrom(rm2)
				}
				return true
			})
		}
	}
	return rm
}
```

`ConditionalDomainManager` 同时组合条件管理器与域管理器，按域保存 `ConditionalRoleManager`。`rangeLinkConditionalRoleManagers` 覆盖当前域以及被当前域模式匹配的其他域；`getConditionalRoleManager` 创建新域实例时复制域匹配函数，并在域匹配启用时把已有匹配域的角色与条件边复制过来。

### 18. 条件域链接的传播与条件复制

原文件 `rbac/default-role-manager/role_manager.go` L1305-1346：
```go
// AddLink adds the inheritance link between role: name1 and role: name2.
// aka role: name1 inherits role: name2.
func (cdm *ConditionalDomainManager) AddLink(name1 string, name2 string, domains ...string) error {
	domain, err := cdm.getDomain(domains...)
	if err != nil {
		return err
	}
	cdm.addLinkRecord(name1, name2, domain)
	conditionalRoleManager := cdm.getConditionalRoleManager(domain, true) // create role manager if it does not exist
	_ = conditionalRoleManager.AddLink(name1, name2, domain)

	src, srcOk := conditionalRoleManager.load(name1)
	cdm.rangeAffectedConditionalRoleManagers(domain, func(_ string, rm *ConditionalRoleManager) {
		_ = rm.AddLink(name1, name2, domain)
		if srcOk {
			dst, _ := rm.getRole(name1)
			dst.copyLinkConditions(src, name2)
		}
	})
	return nil
}

// DeleteLink deletes the inheritance link between role: name1 and role: name2.
// aka role: name1 does not inherit role: name2 any more.
func (cdm *ConditionalDomainManager) DeleteLink(name1 string, name2 string, domains ...string) error {
	domain, err := cdm.getDomain(domains...)
	if err != nil {
		return err
	}
	grantDomains := cdm.deleteLinkRecord(name1, name2, domain)
	conditionalRoleManager := cdm.getConditionalRoleManager(domain, true) // create role manager if it does not exist
	if !cdm.linkGranted(domain, grantDomains) {
		_ = conditionalRoleManager.DeleteLink(name1, name2, domain)
	}

	cdm.rangeAffectedConditionalRoleManagers(domain, func(domain2 string, rm *ConditionalRoleManager) {
		if !cdm.linkGranted(domain2, grantDomains) {
			_ = rm.DeleteLink(name1, name2, domain)
		}
	})
	return nil
}
```

条件域版本的 `AddLink` 在记录链接并向本域添加后，遍历受影响的模式域添加同一链接，并把源域中起点角色的条件函数与参数复制到目标域，使模式域继承条件语义；`DeleteLink` 同样先更新链接记录，再依据 `linkGranted` 判断是否删除本域及受影响域的边。

## 五、RBAC API 与按域查询

### 19. RBAC API 角色增删、查询与 Domain 参数

原文件 `rbac_api.go` L31-109：
```go
// GetRolesForUser gets the roles that a user has.
func (e *Enforcer) GetRolesForUser(name string, domain ...string) ([]string, error) {
	rm := e.GetRoleManager()
	if rm == nil {
		return nil, fmt.Errorf("role manager is not initialized")
	}
	res, err := rm.GetRoles(name, domain...)
	return res, err
}

// GetUsersForRole gets the users that has a role.
func (e *Enforcer) GetUsersForRole(name string, domain ...string) ([]string, error) {
	rm := e.GetRoleManager()
	if rm == nil {
		return nil, fmt.Errorf("role manager is not initialized")
	}
	res, err := rm.GetUsers(name, domain...)
	return res, err
}

// HasRoleForUser determines whether a user has a role.
func (e *Enforcer) HasRoleForUser(name string, role string, domain ...string) (bool, error) {
	roles, err := e.GetRolesForUser(name, domain...)
	if err != nil {
		return false, err
	}
	hasRole := false
	for _, r := range roles {
		if r == role {
			hasRole = true
			break
		}
	}

	return hasRole, nil
}

// AddRoleForUser adds a role for a user.
// Returns false if the user already has the role (aka not affected).
func (e *Enforcer) AddRoleForUser(user string, role string, domain ...string) (bool, error) {
	args := []string{user, role}
	args = append(args, domain...)
	return e.AddGroupingPolicy(args)
}

// AddRolesForUser adds roles for a user.
// Returns false if the user already has the roles (aka not affected).
func (e *Enforcer) AddRolesForUser(user string, roles []string, domain ...string) (bool, error) {
	var rules [][]string
	for _, role := range roles {
		rule := []string{user, role}
		rule = append(rule, domain...)
		rules = append(rules, rule)
	}
	return e.AddGroupingPolicies(rules)
}

// DeleteRoleForUser deletes a role for a user.
// Returns false if the user does not have the role (aka not affected).
func (e *Enforcer) DeleteRoleForUser(user string, role string, domain ...string) (bool, error) {
	args := []string{user, role}
	args = append(args, domain...)
	return e.RemoveGroupingPolicy(args)
}

// DeleteRolesForUser deletes all roles for a user.
// Returns false if the user does not have any roles (aka not affected).
func (e *Enforcer) DeleteRolesForUser(user string, domain ...string) (bool, error) {
	var args []string
	if len(domain) == 0 {
		args = []string{user}
	} else if len(domain) > 1 {
		return false, errors.ErrDomainParameter
	} else {
		args = []string{user, "", domain[0]}
	}
	return e.RemoveFilteredGroupingPolicy(0, args...)
}

```

角色 API 在角色管理器为空时报 `role manager is not initialized`；`HasRoleForUser` 对 `GetRolesForUser` 结果线性扫描。新增和删除角色直接转换为分组策略增删；`DeleteRolesForUser` 根据域参数个数构造过滤条件，无域时只过滤第 0 列，有域时过滤 `user, "", domain`，多于一个域参数返回 `ErrDomainParameter`。

### 20. 命名权限过滤与隐式角色查询

原文件 `rbac_api.go` L192-275：
```go
// GetNamedPermissionsForUser gets permissions for a user or role by named policy.
func (e *Enforcer) GetNamedPermissionsForUser(ptype string, user string, domain ...string) ([][]string, error) {
	permission := make([][]string, 0)
	for pType, assertion := range e.model["p"] {
		if pType != ptype {
			continue
		}
		args := make([]string, len(assertion.Tokens))
		subIndex, err := e.GetFieldIndex(ptype, constant.SubjectIndex)
		if err != nil {
			subIndex = 0
		}
		args[subIndex] = user

		if len(domain) > 0 {
			var index int
			index, err = e.GetFieldIndex(ptype, constant.DomainIndex)
			if err != nil {
				return permission, err
			}
			args[index] = domain[0]
		}
		perm, err := e.GetFilteredNamedPolicy(ptype, 0, args...)
		if err != nil {
			return permission, err
		}
		permission = append(permission, perm...)
	}
	return permission, nil
}

// HasPermissionForUser determines whether a user has a permission.
func (e *Enforcer) HasPermissionForUser(user string, permission ...string) (bool, error) {
	return e.HasPolicy(util.JoinSlice(user, permission...))
}

// GetImplicitRolesForUser gets implicit roles that a user has.
// Compared to GetRolesForUser(), this function retrieves indirect roles besides direct roles.
// For example:
// g, alice, role:admin
// g, role:admin, role:user
//
// GetRolesForUser("alice") can only get: ["role:admin"].
// But GetImplicitRolesForUser("alice") will get: ["role:admin", "role:user"].
func (e *Enforcer) GetImplicitRolesForUser(name string, domain ...string) ([]string, error) {
	var res []string

	for rm := range e.rmMap {
		roles, err := e.GetNamedImplicitRolesForUser(rm, name, domain...)
		if err != nil {
			return nil, err
		}
		res = append(res, roles...)
	}

	for crm := range e.condRmMap {
		roles, err := e.GetNamedImplicitRolesForUser(crm, name, domain...)
		if err != nil {
			return nil, err
		}
		res = append(res, roles...)
	}

	return res, nil
}

// GetNamedImplicitRolesForUser gets implicit roles that a user has by named role definition.
// Compared to GetImplicitRolesForUser(), this function retrieves indirect roles besides direct roles.
// For example:
// g, alice, role:admin
// g, role:admin, role:user
// g2, alice, role:admin2
//
// GetImplicitRolesForUser("alice") can only get: ["role:admin", "role:user"].
// But GetNamedImplicitRolesForUser("g2", "alice") will get: ["role:admin2"].
func (e *Enforcer) GetNamedImplicitRolesForUser(ptype string, name string, domain ...string) ([]string, error) {
	rm := e.GetNamedRoleManager(ptype)
	if rm == nil {
		return nil, fmt.Errorf("role manager %s is not initialized", ptype)
	}

	// Use the role manager's GetImplicitRoles method which respects maxHierarchyLevel
	return rm.GetImplicitRoles(name, domain...)
}
```

`GetNamedPermissionsForUser` 对指定 `ptype` 构造与 token 等长的过滤参数，`sub` 列填用户，可选域列填第一个域参数，再调用 `GetFilteredNamedPolicy`；缺字段索引时 `sub` 回退 0，但域索引缺失会直接报错。`GetImplicitRolesForUser` 汇总普通 `rmMap` 与条件 `condRmMap` 中所有命名管理器的隐式角色，`GetNamedImplicitRolesForUser` 则直接委托指定管理器并保留其层级限制。

### 21. 隐式权限的域匹配与域列改写

原文件 `rbac_api.go` L323-365：
```go
func (e *Enforcer) GetNamedImplicitPermissionsForUser(ptype string, gtype string, user string, domain ...string) ([][]string, error) {
	permission := make([][]string, 0)
	rm := e.GetNamedRoleManager(gtype)
	if rm == nil {
		return nil, fmt.Errorf("role manager %s is not initialized", gtype)
	}

	roles, err := e.GetNamedImplicitRolesForUser(gtype, user, domain...)
	if err != nil {
		return nil, err
	}
	policyRoles := make(map[string]struct{}, len(roles)+1)
	policyRoles[user] = struct{}{}
	for _, r := range roles {
		policyRoles[r] = struct{}{}
	}

	domainIndex, err := e.GetFieldIndex(ptype, constant.DomainIndex)
	for _, rule := range e.model["p"][ptype].Policy {
		if len(domain) == 0 {
			if _, ok := policyRoles[rule[0]]; ok {
				permission = append(permission, deepCopyPolicy(rule))
			}
			continue
		}
		if len(domain) > 1 {
			return nil, errors.ErrDomainParameter
		}
		if err != nil {
			return nil, err
		}
		d := domain[0]
		matched := rm.Match(d, rule[domainIndex])
		if !matched {
			continue
		}
		if _, ok := policyRoles[rule[0]]; ok {
			newRule := deepCopyPolicy(rule)
			newRule[domainIndex] = d
			permission = append(permission, newRule)
		}
	}
	return permission, nil
```

`GetNamedImplicitPermissionsForUser` 先取隐式角色集合，把用户自身和全部隐式角色放入集合，再遍历指定策略规则：无域时按首列匹配并深拷贝整条规则；有域时要求恰好一个域参数、取域索引并先用角色管理器的 `Match` 判断域模式，再把输出规则中的域列改写为请求域。由此把域模式策略投影为请求域下的具体权限。

### 22. GetAllowedObjectConditions 前缀与空条件

原文件 `rbac_api.go` L477-511：
```go
// GetAllowedObjectConditions returns a string array of object conditions that the user can access.
// For example: conditions, err := e.GetAllowedObjectConditions("alice", "read", "r.obj.")
// Note:
//
// 0. prefix: You can customize the prefix of the object conditions, and "r.obj." is commonly used as a prefix.
// After removing the prefix, the remaining part is the condition of the object.
// If there is an obj policy that does not meet the prefix requirement, an errors.ERR_OBJ_CONDITION will be returned.
//
// 1. If the 'objectConditions' array is empty, return errors.ERR_EMPTY_CONDITION
// This error is returned because some data adapters' ORM return full table data by default
// when they receive an empty condition, which tends to behave contrary to expectations.(e.g. GORM)
// If you are using an adapter that does not behave like this, you can choose to ignore this error.
func (e *Enforcer) GetAllowedObjectConditions(user string, action string, prefix string) ([]string, error) {
	permissions, err := e.GetImplicitPermissionsForUser(user)
	if err != nil {
		return nil, err
	}

	var objectConditions []string
	for _, policy := range permissions {
		// policy {sub, obj, act}
		if policy[2] == action {
			if !strings.HasPrefix(policy[1], prefix) {
				return nil, errors.ErrObjCondition
			}
			objectConditions = append(objectConditions, strings.TrimPrefix(policy[1], prefix))
		}
	}

	if len(objectConditions) == 0 {
		return nil, errors.ErrEmptyCondition
	}

	return objectConditions, nil
}
```

`GetAllowedObjectConditions` 依赖隐式权限，筛选动作等于入参的规则，并要求对象列带指定前缀；任一条对象不符合前缀就返回 `ErrObjCondition`，没有任何匹配对象条件则返回 `ErrEmptyCondition`。注释解释空条件报错是为了避免某些 ORM 在空条件时返回整表数据，但适配器行为不同可自行忽略该错误。

### 23. 域内角色增删与权限查询

原文件 `rbac_api_with_domains.go` L50-79：
```go
// AddRoleForUserInDomain adds a role for a user inside a domain.
// Returns false if the user already has the role (aka not affected).
func (e *Enforcer) AddRoleForUserInDomain(user string, role string, domain string) (bool, error) {
	return e.AddGroupingPolicy(user, role, domain)
}

// DeleteRoleForUserInDomain deletes a role for a user inside a domain.
// Returns false if the user does not have the role (aka not affected).
func (e *Enforcer) DeleteRoleForUserInDomain(user string, role string, domain string) (bool, error) {
	return e.RemoveGroupingPolicy(user, role, domain)
}

// DeleteRolesForUserInDomain deletes all roles for a user inside a domain.
// Returns false if the user does not have any roles (aka not affected).
func (e *Enforcer) DeleteRolesForUserInDomain(user string, domain string) (bool, error) {
	if e.GetRoleManager() == nil {
		return false, fmt.Errorf("role manager is not initialized")
	}
	roles, err := e.GetRoleManager().GetRoles(user, domain)
	if err != nil {
		return false, err
	}

	var rules [][]string
	for _, role := range roles {
		rules = append(rules, []string{user, role, domain})
	}

	return e.RemoveGroupingPolicies(rules)
}
```

域内角色增删直接读写三列分组策略；`GetUsersForRoleInDomain` 与 `GetRolesForUserInDomain` 在角色管理器为空时返回空或 nil，并忽略底层错误；`GetPermissionsForUserInDomain` 返回隐式权限结果。`DeleteRolesForUserInDomain` 先查询该用户在该域的直接角色并构造分组规则批量删除，角色管理器未初始化时返回错误。

### 24. 按域用户查询、批量删除与 DeleteDomains

原文件 `rbac_api_with_domains.go` L81-172：
```go
// GetAllUsersByDomain would get all users associated with the domain.
func (e *Enforcer) GetAllUsersByDomain(domain string) ([]string, error) {
	m := make(map[string]struct{})
	g, err := e.model.GetAssertion("g", "g")
	if err != nil {
		return []string{}, err
	}
	p := e.model["p"]["p"]
	users := make([]string, 0)
	index, err := e.GetFieldIndex("p", constant.DomainIndex)
	if err != nil {
		return []string{}, err
	}

	getUser := func(index int, policies [][]string, domain string, m map[string]struct{}) []string {
		if len(policies) == 0 || len(policies[0]) <= index {
			return []string{}
		}
		res := make([]string, 0)
		for _, policy := range policies {
			if _, ok := m[policy[0]]; policy[index] == domain && !ok {
				res = append(res, policy[0])
				m[policy[0]] = struct{}{}
			}
		}
		return res
	}

	users = append(users, getUser(2, g.Policy, domain, m)...)
	users = append(users, getUser(index, p.Policy, domain, m)...)
	return users, nil
}

// DeleteAllUsersByDomain would delete all users associated with the domain.
func (e *Enforcer) DeleteAllUsersByDomain(domain string) (bool, error) {
	g, err := e.model.GetAssertion("g", "g")
	if err != nil {
		return false, err
	}
	p := e.model["p"]["p"]
	index, err := e.GetFieldIndex("p", constant.DomainIndex)
	if err != nil {
		return false, err
	}

	getUser := func(index int, policies [][]string, domain string) [][]string {
		if len(policies) == 0 || len(policies[0]) <= index {
			return [][]string{}
		}
		res := make([][]string, 0)
		for _, policy := range policies {
			if policy[index] == domain {
				res = append(res, policy)
			}
		}
		return res
	}

	users := getUser(2, g.Policy, domain)
	if _, err = e.RemoveGroupingPolicies(users); err != nil {
		return false, err
	}
	users = getUser(index, p.Policy, domain)
	if _, err = e.RemovePolicies(users); err != nil {
		return false, err
	}
	return true, nil
}

// DeleteDomains would delete all associated policies.
// It would delete all domains if parameter is not provided.
func (e *Enforcer) DeleteDomains(domains ...string) (bool, error) {
	if len(domains) == 0 {
		var err error
		domains, err = e.GetAllDomains()
		if err != nil {
			return false, err
		}
	}
	for _, domain := range domains {
		if _, err := e.DeleteAllUsersByDomain(domain); err != nil {
			return false, err
		}
		// remove the domain from the RoleManager.
		if e.GetRoleManager() != nil {
			if err := e.GetRoleManager().DeleteDomain(domain); err != nil {
				return false, err
			}
		}
	}
	return true, nil
}
```

`GetAllUsersByDomain` 用去重映射合并两类来源：分组策略第 3 列等于域的行的首列，以及策略规则中 `dom` 字段等于域的行首列。`DeleteAllUsersByDomain` 对应收集并批量删除这两类规则；`DeleteDomains` 未给参数时先取全部域，逐个删除用户关联并调用角色管理器的 `DeleteDomain`，最后返回成功。

## 六、RBAC 与约束错误文本

### 25. RBAC 错误变量与稳定文本

原文件 `errors/rbac_errors.go` L22-33：
```go
// Global errors for rbac defined here.
var (
	ErrNameNotFound                = errors.New("error: name does not exist")
	ErrDomainParameter             = errors.New("error: domain should be 1 parameter")
	ErrLinkNotFound                = errors.New("error: link between name1 and name2 does not exist")
	ErrUseDomainParameter          = errors.New("error: useDomain should be 1 parameter")
	ErrInvalidFieldValuesParameter = errors.New("fieldValues requires at least one parameter")

	// GetAllowedObjectConditions errors.
	ErrObjCondition   = errors.New("need to meet the prefix required by the object condition")
	ErrEmptyCondition = errors.New("GetAllowedObjectConditions have an empty condition")
)
```

RBAC 错误变量集中定义名称不存在、域参数数量、链接不存在、`useDomain` 参数数量、过滤字段值至少一个，以及对象条件前缀不符和空条件两类错误。这些变量的英文文本是 Enforcer 与 API 对外返回错误的稳定锚点。

### 26. 约束错误变量与 ConstraintViolationError

原文件 `errors/constraint_errors.go` L25-49：
```go
// Global errors for constraints defined here.
var (
	ErrConstraintViolation         = errors.New("constraint violation")
	ErrConstraintParsingError      = errors.New("constraint parsing error")
	ErrConstraintRequiresRBAC      = errors.New("constraints require RBAC to be enabled (role_definition section must exist)")
	ErrInvalidConstraintDefinition = errors.New("invalid constraint definition")
)

// ConstraintViolationError represents a specific constraint violation.
type ConstraintViolationError struct {
	ConstraintName string
	Message        string
}

func (e *ConstraintViolationError) Error() string {
	return fmt.Sprintf("constraint violation [%s]: %s", e.ConstraintName, e.Message)
}

// NewConstraintViolationError creates a new constraint violation error.
func NewConstraintViolationError(constraintName, message string) error {
	return &ConstraintViolationError{
		ConstraintName: constraintName,
		Message:        message,
	}
}
```

约束错误变量包含一般违规、解析错误、缺少 RBAC 提示与非法定义；`ConstraintViolationError` 保存约束名与消息，`Error()` 输出 `constraint violation [name]: message` 格式。模型加载与分组策略变更中的约束检查都通过 `NewConstraintViolationError` 生成该类型错误。
