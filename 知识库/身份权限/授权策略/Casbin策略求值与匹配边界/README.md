# Casbin 策略求值与匹配边界

本专题以 Casbin 开源仓库（标签 `v3.12.0`，提交 `4cd4e353ad9b4040d98aa58dd541a4fa5fec60a3`，提交日期 2026-11-22，取得日期 2026-12-22）为样本，拆解其策略求值与匹配边界：PERM 模型与断言解析、策略 CSV 加载与 `PolicyMap`/排序、约束定义与校验、角色链接与条件/域模式、`Enforcer.Enforce` 求值主链、matcher 表达式编译/缓存与 `eval()`、内置匹配函数与错误分叉、Effector 五种效果表达式、RBAC API 与 `TypedName`、适配器/Watcher/Dispatcher/缓存/日志、事务与并发。重点不在“如何编写业务模型”，而在“一次授权请求从模型与策略进入 Casbin 到返回布尔结果、命中规则或错误之间，经过哪些数据结构、默认值、匹配边界、静默失败与观测面”。

内容全部来自公开仓库固定提交的源码、文档与元数据的静态阅读和文本分析。未安装、未编译、未启动或执行 Casbin、Go 工具链、任何策略求值、RBAC 查询、`go test`、conformance、适配器读写、Watcher 回调、日志采集或事务；没有运行任何命令或网络请求（仅从 GitHub 克隆固定标签并读取 Git 对象）。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：定位与固定版本、仓库结构与归档分组、端到端机制链路、核心数据结构与所有权、PERM 模型文件与 `model.Model` 解析、断言/策略 CSV 加载与 `PolicyMap`/排序、角色链接/条件与约束的构建及断言校验、适配器/Watcher 与 Dispatcher 边界、角色管理器（默认/域/模式/条件）、`Enforcer.Enforce` 求值链路、matcher 表达式编译/缓存与 `eval()`、内置函数与自定义注入、Effector（allow/deny/priority/subjectPriority）、RBAC API/域/通配与 typed name、缓存/并发/事务与策略变更、错误/恐慌边界/测试文本/观测盲区与未执行声明 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-模型与PERM解析注释.md](拆解注释/01-模型与PERM解析注释.md) | PERM 节名映射与必需节、`AddDef`/断言转义、模型加载与 `PolicyMap`、断言构建与复制、策略增删改与过滤删除、约束语法与校验、默认函数表、配置解析、常量索引与模型测试（26 处节选） |
| [拆解注释/02-强制求值与内置函数注释.md](拆解注释/02-强制求值与内置函数注释.md) | `Enforcer` 结构、构造与初始化、策略装载/过滤加载/保存、角色管理器初始化、策略版本与 deny 缓存、`effectiveEffectExpr`、`enforce` 主循环、matcher 编译缓存、内部写路径与过滤更新、策略索引、内置匹配与模式缓存、`g` 函数缓存、转义/注释/`eval`、Effector 五分支（27 处节选） |
| [拆解注释/03-RBAC角色管理与域条件注释.md](拆解注释/03-RBAC角色管理与域条件注释.md) | RBAC 接口与上下文接口、默认角色管理器 BFS、域管理器与域模式复制、`linkGranted` 延迟删链、条件角色/域管理器与链接条件、RBAC API 域参数与隐式权限、按域用户/角色查询、RBAC 与约束错误文本（26 处节选） |
| [拆解注释/04-适配器Watcher与事务缓存注释.md](拆解注释/04-适配器Watcher与事务缓存注释.md) | 适配器接口与 CSV 行格式、过滤适配器、WatcherEx、Dispatcher、文件/字符串适配器、缓存接口与三种缓存、`CachedEnforcer` 键构造与版本清理、`SyncedEnforcer` 自动加载与加载路径、事务缓冲/两阶段提交/冲突检测、日志事件与默认 Logger、`TypedName` 转义（27 处节选） |
| [拆解注释/05-测试夹具与错误边界注释.md](拆解注释/05-测试夹具与错误边界注释.md) | 示例模型与策略 CSV、错误文本断言、mock 适配器与无效模式/IP、反斜杠转义测试、matcher 注释标记与并发、约束失败与回滚、角色管理器层级与条件域链接、内置函数边界、工具函数、conformance 清单与用例入口（28 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、强制求值主链证据位点、C1～C9 九条行为链、日志/指标/审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v3.12.0`、提交与许可、选取与排除、6 个分组体量、90 个归档文件的完整清单（路径/字节/行数/末尾换行）、14 个无末尾换行文件说明、校验方式与未执行声明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `casbin-v3.12.0/enforcer.go`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～4 章，建立共同前提：上游固定为 `v3.12.0`（`4cd4e353ad9b4040d98aa58dd541a4fa5fec60a3`，轻量标签直接指向提交），根目录 `LICENSE` 为 Apache License 2.0，`NOTICE`/`DISCLAIMER` 一并归档；归档 90 个文件分 6 组（根目录/许可/文档与配置 9、模型/断言/约束/错误 7、Enforcer 求值与事务 15、RBAC/Effector/Detector/工具/日志 14、持久化/适配器/Watcher/缓存 17、测试与示例夹具 28）。
2. 读第 5～7 章与 [01 注释](拆解注释/01-模型与PERM解析注释.md)：`sectionNameMap` 与必需节 `{r,p,e,m}`；`AddDef` 对 `r`/`p`/`g` 做 token 拆分，对 `m` 做去注释、断言转义、引号内反斜杠加倍，并在含 `in` 时把方括号替换为圆括号；`LoadPolicyArray` 通过 `HasPolicyEx` 静默跳过重复策略；`p` 规则要求严格 token 数，`g` 允许额外参数；`SortPoliciesByPriority` 与 `SortPoliciesBySubjectHierarchy` 重排后刷新 `PolicyMap` 与 `PolicyVersion`；角色定义至少两个下划线；约束支持 `sod`/`sodMax`/`roleMax`/`rolePre` 四种语法。
3. 读第 8～9 章与 [04 注释](拆解注释/04-适配器Watcher与事务缓存注释.md)（适配器部分）、[03 注释](拆解注释/03-RBAC角色管理与域条件注释.md)：`not implemented` 被精确忽略、文件适配器增量方法全部未实现、字符串适配器 `RemovePolicy` 置空整行；过滤加载非原子替换、`SavePolicy` 双重拒绝；Dispatcher 短路时本地模型不变；默认角色管理器按 `g` 是否含参数与是否多域选四种实现，层级上限 10；条件链接错误在 BFS 中被吞为不通过；`RunDetections` 在 `Enforcer.LoadPolicy` 替换模型后运行，`SyncedEnforcer.LoadPolicy` 不运行。
4. 读第 10～13 章与 [02 注释](拆解注释/02-强制求值与内置函数注释.md)：`enforce` 的 recover 把 panic 转为 `panic: ...`、`!enabled` 直接返回 true、请求先编译 matcher 再校验尺寸、策略尺寸逐行校验且索引跳过/提前 break 时可能不校验后续行、matcher 结果仅接受 `bool`/`float64`；含 `eval` 的 matcher 每次重编译且无递归深度上限；模式缓存默认 10000、满表清空且缓存编译错误；纯函数匹配器吞错返回 false/空串而 `*Func` 返回错误、`GlobMatchFunc` 无前缀、`regexMatch` 未锚定、`keyMatch` 只检查 `*` 前缀；`g` 函数缓存默认开启、无上限且忽略 `HasLink` 错误；Effector 五分支与 `effectiveEffectExpr` 在纯 allow 策略下将 `AllowAndDeny` 降级为 `AllowOverride`、`DenyOverride` 无命中返回 true 但 explain 为空。
5. 读第 14 章与 [03 注释](拆解注释/03-RBAC角色管理与域条件注释.md)、[05 注释](拆解注释/05-测试夹具与错误边界注释.md)：`TypedName` 把 `%`、`:`、`/` 转义为 `%25`/`%3A`/`%2F`，`ParseTypedName` 严格反解析；`DeleteRolesForUser` 多 domain 报 `error: domain should be 1 parameter`；`GetNamedImplicitPermissionsForUser` 带域查询会改写结果域列；`GetImplicitUsersForPermission` 减去 `g` 第 1 列后逐个 `Enforce`；`GetAllowedObjectConditions` 固定使用 `policy[1]`/`policy[2]`；`GetAllUsersByDomain` 合并 `g` 第 2 列与 `p` 的 `DomainIndex`。
6. 读第 15 章与 [04 注释](拆解注释/04-适配器Watcher与事务缓存注释.md)：`CachedEnforcer` 默认 `ConcurrentCache(100000)`、缓存键按类型字符与长度前缀构造、只接受字符串与 `CacheableParam`、版本变化时惰性清空；`ConcurrentCache` 过期条目不删除、满表清空；`SyncedEnforcer` 自动加载忽略错误；事务两阶段先提交数据库再更新模型，Phase 2 失败返回 `critical error: database committed but model update failed:`，`modelVersion` 只为带操作成功事务递增；`tryLockWithTimeout` 超时可能遗留持锁 goroutine（静态推理）；默认 Logger 固定文本且 `EnforceContext` 会使日志字段错位。
7. 读第 16 章与 [05 注释](拆解注释/05-测试夹具与错误边界注释.md)：错误与恐慌边界、测试文件的静态期望文本、观测盲区与未执行声明；测试期望均未运行。
8. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态推演/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 或 SIEM 规则；第 7 节的隔离验证未执行。
9. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `casbin/casbin` 标签 `v3.12.0`（轻量标签，提交 `4cd4e353ad9b4040d98aa58dd541a4fa5fec60a3`）的 90 个选定文件，共 696,690 字节、20,750 行，单文件最大 `rbac/default-role-manager/role_manager.go`（42,841 字节、1,412 行），逐文件 SHA-256 见 `上游原文/SHA256SUMS.txt`（90 行、9,332 字节，清单自身 SHA-256 为 `5befcaeb990f1c2321b7083f9fc1ac717ae81916b5bd874d01f3baa03e3329b2`）。行号均相对 `上游原文/casbin-v3.12.0/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节、14,505 个汉字）、五篇逐段注释（共 134 处上游原文精确节选，分别为 26/27/26/27/28 处，去重覆盖 62 个归档文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支、错误文本与静态边界均来自上述已归档文件；所有求值语义、匹配边界、角色/条件链接、事务与缓存行为链及隔离验证步骤属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Casbin、Go 工具链与依赖，未编译、未启动、未执行任何策略求值、RBAC 查询、`go test`、conformance、适配器读写、Watcher/Dispatcher 回调、日志采集或事务，未运行任何查询或隔离验证，未访问远端服务或发出额外网络请求（仅从 GitHub 克隆固定标签并读取 Git 对象）。
- 已知缺口：未归档 248 个文件，含 `ai_api.go`（`enforcer.go:70` 的 `AIConfig` 定义所在）、`frontend.go`、`frontend_old.go`、`enforcer_pool.go`、`enforcer_distributed.go`、`enforcer_cached_synced.go`、Context/Synced 相关文件、`persist` 10 个 Context 适配器变体/`adapter_mock.go` 与测试、`conformance` 88 个用例与数据、其余 83 个 `examples` 夹具、`.github`、`go.sum` 等；第三方 govaluate/doublestar 内部未核对。静态边界包括 `model` 与运行时 matcher 预处理分叉、重复策略静默跳过、空路径错误被加载忽略、`invalid policy size` 仅逐行访问时检查、纯函数匹配器吞错与 `GlobMatchFunc` 无错误前缀、`keyMatch` 只检查 `*` 前缀与 `regexMatch` 未锚定、模式缓存满表清空、`g` 缓存无上限且忽略 `HasLink` 错误、默认层级 10 与条件错误被视为不通过、`RunDetections` 在模型替换后运行且 `SyncedEnforcer.LoadPolicy` 不检测、`effectiveEffectExpr` 降级、`DenyOverride` 无命中 explain 为空、`ConcurrentCache` 过期不删与满表清空、`CachedEnforcer` 仅少量入口走缓存、`not implemented` 被忽略与接口类型断言可能 panic、Dispatcher 短路不改本地、过滤加载非原子、事务 Phase 2 失败导致数据库与模型分叉、`modelVersion` 仅带操作事务递增、`tryLockWithTimeout` 超时 goroutine 可能遗留锁（静态推理）、日志字段错位与 RBAC API 固定列/域改写等，均未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[拆解注释/README.md](拆解注释/README.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/casbin/casbin>，标签 `v3.12.0`（轻量标签），提交 `4cd4e353ad9b4040d98aa58dd541a4fa5fec60a3`，提交日期 2026-11-22，取得日期 2026-12-22。作者与提交者均为 Yang Luo <hsluoyz@gmail.com>，提交主题 `feat: add TypedName to keep names of different types apart`。
- 许可与元数据：根目录 `LICENSE` 为 Apache License 2.0（12,602 字节、229 行）；`NOTICE`（292 字节、8 行）与 `DISCLAIMER`（552 字节、5 行）随附；`README.md` 18,807 字节、307 行（首行含上游注释标记原文，按字节保留，本专题未引用）；`go.mod` 196 字节、9 行，声明模块 `github.com/casbin/casbin/v3`、Go 1.13 与 `doublestar/v4 v4.6.1`、`govaluate v1.10.1-0.20261119145852-7973ae37dc38`、`uuid v1.6.0`；`Makefile` 919 字节、29 行。
- 归档：`上游原文/casbin-v3.12.0/` 共 90 个文件、696,690 字节、20,750 行，分 6 组；其中 14 个 `examples/` 夹具本身无末尾换行，按原始字节保留、未补换行，其余 76 个以 LF 结尾。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，无 CR、无空文件、全部小于 5 MB。
- 仅登记未复制：仓库其余 248 个文件、conformance 数据、其余示例与测试、第三方依赖、构建/CI 配置、远端资料与检测规则；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样、未改动，其 Apache-2.0 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)。

## 相邻目录

- 上级导航：[授权策略](../README.md)
- 相邻文章：[用 Rego v1 判定同租户文档读取](../用%20Rego%20v1%20判定同租户文档读取.md)（同目录下的 Rego v1 授权策略样例，可与本专题的策略匹配与授权边界对照）
- 兄弟专题：[OPA 策略求值与决策](../OPA策略求值与决策/README.md)（同为策略求值与决策类专题，可对照策略语言、求值与失败边界）
- 来源说明：[Casbin 策略求值与匹配边界](../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
