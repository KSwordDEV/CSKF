# OPA 策略求值与决策

本专题以 Open Policy Agent（OPA）开源仓库（标签 `v1.23.3`，提交 `709b0ad609bf523d997db014361069a2e2ba56c2`，提交日期 2026-12-16，取得日期 2026-12-22）为样本，拆解 Rego 策略求值与决策机制：Rego 版本与解析器入口、AST 规则结构、35 阶段编译流水线、规则冲突与变量安全、查询准备与 topdown 求值主循环、undefined/false/否定/默认值语义、冲突与内置错误分类、内置上下文与缓存、`http.send` 与 DNS 边界、存储接口与内存/磁盘后端、loader 与 bundle 读取/验签/激活、插件管理器与 discovery/REST 客户端、Runtime/SDK/CLI 装配、HTTP 路由与 basic 授权器、决策日志事件与掩码/丢弃/编码/上传。重点不在“如何编写业务 Rego”，而在“一次决策从输入、策略与数据进入 OPA 到输出结果、状态码或决策日志之间，经过哪些数据结构、默认值、失败分支与观测面”。

内容全部来自公开仓库固定提交的源码、文档与元数据的静态阅读和文本分析。未安装、未编译、未启动或执行 OPA、`opa` 命令、任何策略求值、`opa build`、`opa run`、SDK、HTTP 服务、bundle 下载、签名/验签、日志上传或测试；没有运行任何查询、命令或网络请求。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（23 章）：定位与固定版本、仓库结构与归档分组、端到端机制链路、核心数据结构与所有权、Rego 版本与解析、编译与冲突/安全、查询准备与求值主循环、undefined/false/否定/默认值、错误与结果集契约、内置上下文与缓存、http.send 与 DNS、存储与内存/磁盘后端、加载器与 Bundle 读取、Bundle 根范围/验签/激活、插件管理器/discovery/REST、Runtime/SDK/CLI、服务路由/鉴权/数据与查询 API、决策日志/掩码/编码/上传、默认值汇总、失败与拒绝路径、v1.23.3 安全修复与版本差异、观测点与盲区、资料关系 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-Rego解析与AST编译注释.md](拆解注释/01-Rego解析与AST编译注释.md) | Rego 版本枚举与严格版本解析、`ParserOptions`、规则/头/种类、`default`/`if`/`contains`/`:=` 与 v0 兼容提升、`ParseModuleWithOpts`、35 阶段编表、模块复制、规则冲突聚合、规则体/头变量安全、`Compiler.init`、引用解析、`Value`/`InterfaceToValue`、`Unify`、类型检查器结构、错误码与位置（24 处节选） |
| [拆解注释/02-策略求值与内置函数注释.md](拆解注释/02-策略求值与内置函数注释.md) | `rego.Rego` 字段与 `New`/`Eval`/`PrepareForEval`/`eval`、`ResultSet`/`Allowed()`、`topdown.Query` 与 `Iter`、`eval.Run`/`evalExpr`/`evalStep`、`evalNot`、`evalCall` 与 `with` mock、`evalValue`/`evalValueRule` 默认值与冲突、错误码、`BuiltinContext`/`handleBuiltinErr`、`Cache`/`NDBCache`、`ErrOperand`、比较/聚合精确性、部分求值 `saveSet`、trace 事件（24 处节选） |
| [拆解注释/03-数据存储与加载与Bundle注释.md](拆解注释/03-数据存储与加载与Bundle注释.md) | 存储 `Transaction`/`Store`/`Context`/`Txn`/`NonEmpty`、inmem 并发与默认值、读/写锁生命周期、写入拒绝只读事务与更新压缩、AST 更新 `Relative`/`Apply`、disk 分区与 schema 版本、loader 结果与错误聚合、`AsBundle`、bundle 常量与 `Bundle` 结构、manifest 校验与 roots 重叠、`Reader.Read`、根元数据检查、`VerificationConfig`、单 JWT 验签、`verifyJWTSignature`、`VerifyBundleFile`、签名生成、哈希算法、`activateBundles`、`writeDataAndModules`/`compileModules`（28 处节选） |
| [拆解注释/04-决策日志与插件服务注释.md](拆解注释/04-决策日志与插件服务注释.md) | `plugins.New` 默认值与 Rego 版本、`Manager.Stop` 幂等顺序、`Reconfigure` 合并语义、`EventV1` 字段、日志默认参数、`Plugin.Log` 与 drop/mask 错误返回、`dropEvent` 与 `Allowed()`、`maskEvent`、gzip 上传与 `HTTPError`、掩码白名单与默认值、`maskRule.Mask` 路径与 `erased`/`masked`、`newMaskRuleSet`、`maskRuleSet.Mask` 深拷贝、编码器阈值与自适应、eventBuffer 限流/快照/重入队、bundle 插件下载与激活、rest 客户端与 bearer 认证、discovery 配置求值与更新限制、basic 授权器、数据请求/响应类型（27 处节选） |
| [拆解注释/05-命令行与运行时及服务入口注释.md](拆解注释/05-命令行与运行时及服务入口注释.md) | `opa eval` 执行与输出、`evalOnce` 覆盖率多次执行、`opa build` 参数与验签/签名配置、`opa run` 默认参数、`initRuntime` 与密码套件校验、`Runtime.configure`/`buildServer`/`decisionLogger`/`startWatcher`、SDK `New`/`Decision`/`Partial`/`evaluate` 与 undefined 差异、`initRouters` 路由与 405、`execQuery` 不安全内置、`v0QueryPath` 404 与 `found_undefined`/`missing`、`v1QueryPost` 400、`http.send` 白名单/超时/重试/错误对象、`handleHTTPSendErr`、`net.lookup_ip_addr` 能力与取消（23 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、决策求值主链证据位点、C1～C9 九条行为链、日志/指标/审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v1.23.3`、提交与许可、选取与排除范围、5 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `OPA-v1.23.3/v1/ast/compile.go`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～4 章，建立共同前提：上游固定为 `v1.23.3`（`709b0ad609bf523d997db014361069a2e2ba56c2`），根目录 `LICENSE` 为 Apache License 2.0；归档 90 个文件分 5 组（根目录/许可/文档 16、AST 14、Rego 与 topdown 25、存储/加载/bundle 16、插件/服务/运行时/命令行 19）；`v1/` 是当前实现，顶层 `rego/rego.go` 与 `topdown/topdown.go` 是标注弃用的兼容包装。
2. 读第 5～6 章与 [01 注释](拆解注释/01-Rego解析与AST编译注释.md)：`DefaultRegoVersion = RegoV1`，解析器在未指定版本时按 v1 处理；`default` 规则体为隐式真；`AllStages()` 给出 35 阶段编译链；冲突检查按规则种类/参数/默认/ground 形态聚合；规则体安全可重排，规则头不安全变量报 `rego_unsafe_var_error`。
3. 读第 7～11 章与 [02 注释](拆解注释/02-策略求值与内置函数注释.md)：`NewQuery` 默认开启索引与早退；`evalStep` 按 Negated/相等/调用/裸 term/Every/Not/LogicalAnd/LogicalOr 分派，裸 term 与 false 比较；`not` 子查询无解才成立；`default` 仅在普通规则与 `Else` 均无解时求值，多规则不同值报 `eval_conflict_error`；空结果集在 `rego.Eval` 返回 `nil, nil`，SDK 转为 `undefinedDecisionErr`，v0 数据 API 404 而 v1 数据响应 200 省略 `result`；`http.send` 默认 5 秒超时、字段白名单、`raise_error` 两态与 `eval_http_send_*` 错误码，`net.lookup_ip_addr` 受 `allow_net` 与取消约束。
4. 读第 12～14 章与 [03 注释](拆解注释/03-数据存储与加载与Bundle注释.md)：inmem 多读单写、锁持有到事务结束、`roundTripOnWrite=true` 与 `returnASTValuesOnRead=false`，只读事务写入报 `invalid_transaction_error`；disk schema/分区版本为 1；bundle manifest 校验 roots 重叠、严格版本、模块/Wasm/补丁/数据根范围；`Reader.Read` 在读取阶段验签；签名文件必须恰好一个 JWT，按 `kid` 选公钥并校验 `scope` 与摘要；只配公钥但未强制签名时无签名 bundle 仍被接受；`activateBundles` 在写入前检查 roots 冲突并清除新旧 roots 后写入编译。
5. 读第 15～18 章与 [04 注释](拆解注释/04-决策日志与插件服务注释.md)、[05 注释](拆解注释/05-命令行与运行时及服务入口注释.md)：`plugins.New` 默认 Rego v1，`Stop` 幂等且先摘除存储触发器再关 store，`Reconfigure` 原地合并配置；discovery 禁止修改当前发现服务与启动 keys；REST bearer 支持静态 `token` 或 `token_path` 且两者互斥；`opa run` 认证/授权默认 `off`、TLS 下限 1.2；服务路由覆盖 `/v0/data`、`/v1/data`、`/v1/policies`、`/v1/query`、`/v1/compile`、`/v1/config`、`/v1/status`、health 与 405 兜底；basic 授权器对空结果返回 500 `unauthorized_undefined_error`，对象缺 `allowed` 返回 500，false/带 reason 返回 401；决策日志默认 `/system/log/mask`、`/system/log/drop`，掩码仅允许 `input`/`result`/`nd_builtin_cache` 且 `result` 先深拷贝，drop/mask 求值出错时事件省略、不上传也不写控制台；编码器 90% 阈值与 NDB 丢弃，上传失败块重入队。
6. 读第 19～21 章核对默认值汇总、失败与拒绝路径，以及 `v1.23.3` 的五项安全修复（`glob.match` 反斜杠规则索引、Wasm `json.is_valid` 内存损坏、目标推导哈希冲突丢 key、`object.subset` 数组与集合重复元素、`opa build -O` 多入口点否定支持规则命名冲突）与受影响版本范围。
7. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态推演/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。
8. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `open-policy-agent/opa` 标签 `v1.23.3`（提交 `709b0ad609bf523d997db014361069a2e2ba56c2`）的 90 个选定文件，共 3,315,399 字节、97,228 行，单文件最大 `CHANGELOG.md`（678,702 字节、10,691 行），逐文件 SHA-256 见 `上游原文/SHA256SUMS.txt`（90 行、9,037 字节，清单自身 SHA-256 为 `06141bee009a59359b42f0d16954cd720315eb4026e6accff9a73a9d3307590c`）。行号均相对 `上游原文/OPA-v1.23.3/` 中的固定提交文件。
- 源码分析：机制主文（23 个二级章节，19,000+ 汉字）、五篇逐段注释（共 126 处上游原文精确节选，分别为 24/24/28/27/23 处，代码字符未改动）与检测映射中的调用链、字段、默认值、分支、错误码与版本差异均来自上述文件；所有求值与冲突/默认/否定语义、bundle 验签/激活、鉴权、日志掩码/丢弃/上传、行为链与隔离验证步骤属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 OPA 及其依赖，未编译、未启动、未执行 `opa` 任何子命令、SDK、HTTP 服务、策略求值、bundle 下载/签名/验签、日志上传或测试，未运行任何查询或隔离验证，未访问远端服务或发出任何网络请求（仅从 GitHub 克隆固定标签并读取 Git 对象）。
- 已知缺口：仓库其余模块（`v1/ir`、`v1/wasm`、`v1/compile` 优化器、`v1/tester`、`v1/format`、`v1/repl`、`v1/refactor`、其余 `cmd/` 与 `v1/server` 处理器、其余插件与内置函数实现、`object.subset` 实现、`test/` 与夹具、构建与 CI 配置、`go.sum`、`docs/` 其余页面等）未归档或未逐文件核对；静态边界包括 `opa run` 默认认证/授权 `off`、TLS 认证不关闭 HTTP 监听、`/v1/query` 与 `/v1/compile` 可求值任意文档、v0/v1 数据 API 与 SDK 对 undefined 的差异、带绑定查询不满足 `ResultSet.Allowed()`、只配公钥未强制签名时无签名 bundle 仍被接受、mask/drop 策略求值错误导致事件省略、编码器可能丢 NDB 或整条事件、上传失败重入队可能重复投递、`http.send` 在 Query API 默认列为不安全内置但 SDK/CLI 可放开、`HTTP_SEND_TIMEOUT` 非法在初始化时 panic 等；均未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 22 章、[拆解注释/README.md](拆解注释/README.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)。

## 来源与许可摘要

- 上游：<https://github.com/open-policy-agent/opa>，标签 `v1.23.3`，提交 `709b0ad609bf523d997db014361069a2e2ba56c2`，提交日期 2026-12-16，取得日期 2026-12-22。根目录 `LICENSE` 为 Apache License 2.0（11,358 字节、202 行）；`go.mod` 声明模块 `github.com/open-policy-agent/opa` 与 Go 1.26.0（5,319 字节、119 行）；`README.md` 为 9,132 字节、109 行。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/OPA-v1.23.3/` 共 90 个文件、3,315,399 字节、97,228 行，单文件最大 `CHANGELOG.md`（678,702 字节、10,691 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史。
- 仅登记未复制：仓库其余源码与子目录、测试与夹具、构建与 CI 配置、`go.sum`、`main.go` 与平台入口文件、`SECURITY_AUDIT.pdf` 与生成物、第三方依赖、远端 bundle/配置/服务 URL；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 Apache-2.0 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)。

## 相邻目录

- 上级导航：[授权策略](../README.md)
- 相邻文章：[用 Rego v1 判定同租户文档读取](../用%20Rego%20v1%20判定同租户文档读取.md)（同目录下的 Rego v1 授权策略样例，可与本专题的求值语义、默认值和授权判断对照）
- 相关资料：[OPA 官方 Rego、准入、测试、性能、决策日志与配置工程文档](../../../参考资料/来源说明/OPA%20官方%20Rego、准入、测试、性能、决策日志与配置工程文档.md)（工程文档来源说明，可与本专题的固定提交源码机制对照）
- 相关资料：[OPA Kubernetes 策略示例与 Rego 语言文档](../../../参考资料/来源说明/OPA%20Kubernetes%20策略示例与%20Rego%20语言文档.md)（Kubernetes 准入示例与 Rego 文档来源，可与本专题对 Kubernetes 集成仅为文档说明的边界对照）
- 来源说明：[OPA 策略求值与决策](../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
