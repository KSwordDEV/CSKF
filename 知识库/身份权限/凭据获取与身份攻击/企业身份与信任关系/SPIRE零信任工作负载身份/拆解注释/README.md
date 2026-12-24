# 拆解注释索引：SPIRE v1.16.1 固定提交逐段拆解

本目录保存专题 [SPIRE 零信任工作负载身份](../README.md) 的五篇逐段注释。所有节选均来自固定上游 `spiffe/spire` 标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，许可 Apache-2.0，取得日期 2026-12-21；原文逐字节保存于 [上游原文](../上游原文/README.md) 的 `SPIRE-v1.16.1/` 目录。

全部内容为**静态阅读**：未安装、编译、启动或运行 SPIRE Server/Agent、任何插件、数据库、CLI、脚本或测试；全部证明、签发、轮换、同步、授权与审计行为**未执行、未实测**。文中行号均为固定提交原文件行号（1-based），每处代码块标注对应原文件路径与闭区间行号，便于复验。

相关入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)、[上游 SHA-256 清单](../上游原文/SHA256SUMS.txt)、[来源说明](../../../../../参考资料/来源说明/红队与对抗/SPIRE零信任工作负载身份.md)。

## 五篇索引与主文对应

| 序号 | 注释文件 | 节选数 | 对应主文章节 | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [节点证明注册条目与授权缓存注释](01-节点证明注册条目与授权缓存注释.md) | 24 | 第 2～4 章（并关联第 12、13 章） | SPIFFE 命名与保留路径、选择器集合、Node Attestation 与 Join Token、注册条目管理、授权条目缓存与事件重建 |
| 02 | [CA 密钥与 X.509/JWT/WIT 签发轮换注释](02-CA密钥与X509-JWT-WIT签发轮换注释.md) | 27 | 第 5～7 章 | 凭据模板与默认值、签发后校验、上游 CA 验证、X.509/JWT/WIT 签发、Agent/Server SVID 轮换、CA Journal 与槽位阈值、CSR/DNS 校验 |
| 03 | [Bundle 管理与联邦注释](03-Bundle管理与联邦注释.md) | 25 | 第 7、8、12 章 | Bundle 转换/合并/裁剪/编解码、本域与联邦 bundle API、联邦发布/拉取端点、JWKS 发现、taint 根同步与 Server TLS 对端验证 |
| 04 | [Agent 数据面 Workload 与 SDS 证明缓存注释](04-Agent数据面Workload与SDS证明缓存注释.md) | 26 | 第 3、9、10 章 | Agent 启动证明循环、Workload API/SDS 端点与中间件、PeerTracker 与 Linux 存活检查、Unix 工作负载证明、同步/缓存/taint、xDS bootstrap 校验与本地存储 |
| 05 | [Server 控制面授权审计 CLI 与配置注释](05-Server控制面授权审计CLI与配置注释.md) | 28 | 第 11～13 章 | SVIDStore、委托身份与 Broker API、Server 启动装配与端点、OPA 授权策略/中间件、审计与调用方字段、Server/Agent 配置与 CLI、日志告警与 YAML 配置文档 |
| 合计 | 五篇 | 130 | 覆盖主文第 2～13 章 | 全部为固定提交节选与静态拆解 |

## 各篇覆盖文件与行号范围

### 01 节点证明、注册条目与授权缓存（24 处）

- `proto/spire/common/common.proto`：L34-61、L65-124、L173-193。
- `pkg/common/idutil/spiffeid.go`：L11-62。
- `pkg/common/selector/selector.go`：L12-45；`pkg/common/selector/set.go`：L9-42、L66-89。
- `pkg/agent/attestor/node/node.go`：L216-245、L247-295、L297-364。
- `pkg/server/api/agent/v1/service.go`：L329-382、L384-428、L544-601、L603-621、L635-654、L665-692、L694-725。
- `pkg/server/registration/manager.go`：L49-76。
- `pkg/server/api/entry/v1/service.go`：L289-330、L437-569。
- `pkg/server/authorizedentries/cache.go`：L63-116、L204-275。
- `pkg/server/endpoints/authorized_entryfetcher.go`：L87-118、L150-192。

### 02 CA、密钥与 X.509/JWT/WIT 签发轮换（27 处）

- `pkg/server/credtemplate/builder.go`：L28-49、L148-193、L199-232、L243-329、L331-393、L395-424、L426-476、L478-517。
- `pkg/server/credvalidator/validator.go`：L48-111、L113-167。
- `pkg/server/ca/validation.go`：L34-93。
- `pkg/server/ca/ca.go`：L256-310、L312-369、L371-432、L443-514。
- `pkg/server/api/svid/v1/service.go`：L87-171、L280-350、L352-442、L499-545、L626-680。
- `pkg/agent/svid/rotator.go`：L223-345。
- `pkg/server/svid/rotator.go`：L59-157。
- `pkg/server/ca/manager/journal.go`：L58-123。
- `pkg/server/ca/manager/slot.go`：L716-768。
- `pkg/server/ca/rotator/rotator.go`：L227-283。
- `pkg/common/x509svid/csr.go`：L11-40。
- `pkg/common/x509util/dns.go`：L24-112。

### 03 Bundle 管理与联邦（25 处）

- `pkg/common/bundleutil/bundle.go`：L20-74、L116-193、L195-231、L235-312。
- `pkg/common/bundleutil/marshal.go`：L98-169；`pkg/common/bundleutil/unmarshal.go`：L13-65。
- `pkg/server/api/bundle/v1/service.go`：L73-143、L146-219、L222-302、L305-371、L373-416、L435-485。
- `pkg/server/endpoints/bundle/server.go`：L97-114、L116-129（L115 为上游遗留标记注释行，按专题约束未节选）。
- `pkg/server/bundle/client/client.go`：L69-132。
- `pkg/server/bundle/client/manager.go`：L37-74、L147-195、L300-329、L331-357（L330 为上游遗留标记注释行，未节选）。
- `pkg/server/bundle/pubmanager/pubmanager.go`：L61-133。
- `pkg/common/jwtsvid/validate.go`：L40-103。
- `pkg/common/jwtutil/keyset.go`：L97-148。
- `pkg/server/ca/manager/manager.go`：L1201-1252。
- `pkg/server/endpoints/auth.go`：L64-99。
- `pkg/server/datastore/datastore.go`：L14-83。

### 04 Agent 数据面、Workload 与 SDS、本机证明、缓存与同步（26 处）

- `pkg/agent/agent.go`：L226-280。
- `pkg/agent/endpoints/endpoints.go`：L120-173；`pkg/agent/endpoints/middleware.go`：L22-57。
- `pkg/common/peertracker/peertracker.go`：L1-39；`listener.go`：L30-73；`tracker_linux.go`：L100-129、L131-169（L130 为上游遗留标记注释行，未节选）；`uds.go`：L7-32。
- `pkg/agent/endpoints/workload/handler.go`：L86-152、L258-291、L551-582、L685-737。
- `pkg/agent/plugin/workloadattestor/unix/unix_posix.go`：L133-206。
- `pkg/agent/manager/sync.go`：L111-142、L422-485。
- `pkg/agent/manager/manager.go`：L348-389。
- `pkg/agent/manager/cache/lru_cache.go`：L977-1000、L1021-1047。
- `pkg/agent/manager/cache/x509_lru_cache.go`：L204-234。
- `pkg/agent/manager/cache/jwt_cache.go`：L110-149。
- `pkg/agent/manager/cache/bundle_cache.go`：L32-68。
- `pkg/agent/endpoints/sdsv3/handler.go`：L96-238（该文件 L322 为上游遗留标记注释行，未节选）。
- `pkg/agent/client/client.go`：L176-226、L528-635。
- `pkg/agent/client/xds.go`：L49-92。
- `pkg/agent/storage/storage.go`：L94-180。

### 05 Server 控制面、授权审计、CLI 与配置（28 处）

- `pkg/agent/svid/store/service.go`：L97-132、L134-172、L208-253（该文件 L174、L184、L196 为上游遗留标记注释行，未节选）。
- `pkg/agent/api/delegatedidentity/v1/service.go`：L124-158、L172-220、L253-298。
- `pkg/agent/broker/api/service.go`：L141-195、L197-253。
- `pkg/server/server.go`：L180-275。
- `pkg/server/endpoints/endpoints.go`：L307-339、L415-453、L480-505。
- `pkg/server/authpolicy/policy.go`：L40-62、L64-108、L137-183。
- `pkg/server/api/middleware/authorization.go`：L34-84。
- `pkg/server/api/middleware/audit.go`：L32-73、L75-102。
- `cmd/spire-server/cli/run/run.go`：L73-139、L648-719。
- `cmd/spire-agent/cli/run/run.go`：L77-126。
- `cmd/spire-server/cli/token/generate.go`：L44-84。
- `cmd/spire-server/cli/entry/update.go`：L103-140、L161-201。
- `cmd/spire-agent/cli/api/fetch_x509.go`：L66-120。
- `doc/logging.md`：L7-40、L42-74。
- `doc/yaml_configuration.md`：L27-31。

## 复验方法

1. **校验上游原文完整性**：进入专题的 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（Windows 可用 Git Bash 或带 `sha256sum` 的环境），应显示 90 个文件全部 OK。清单每行格式为 `<64 位小写 SHA-256><两个空格>SPIRE-v1.16.1/<仓库相对路径>`，UTF-8 无 BOM、LF、按路径排序，不含 `上游原文/README.md` 与清单自身。清单自身为 10,076 字节、90 行，其 SHA-256 为 `2aea292815348c39be557ce51e5ba46fe365367d0e8177dee9ea360477daf602`；可用 `sha256sum SHA256SUMS.txt` 核对。归档体量为 90 个内容文件、1,142,801 字节、31,180 行，单文件最大 `doc/spire_server.md`（106,982 字节、991 行）。
2. **核对每处节选**：本目录每篇注释的小节标题下方均有“原文件 `path` Lx-y：”说明，紧随的 fenced code block 即为固定提交 `SPIRE-v1.16.1/<path>` 第 x 至 y 行原文（代码围栏语言按扩展名标注为 `go`、`proto` 或 `markdown`）。可对每个标注范围直接读取 `上游原文/SPIRE-v1.16.1/<path>` 对应行比对；节选未修改字符，仅上游原文中个别遗留标记注释行在范围边界被避开（见各篇说明与本索引标注）。
3. **核对代码围栏与静态声明**：每处节选均由一对三反引号围栏包围，原文件代码行内不含三反引号；全部自写 Markdown 为 UTF-8 无 BOM、LF 行尾。五篇注释均含“静态阅读”“未执行”“未实测”声明，未安装、编译或运行任何上游代码、插件、CLI、数据库、测试或检测规则。
4. **核对上游版本**：固定版本为标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），解引用提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，主题 `Update CHANGELOG for 1.16.1 release (#7497)`，许可 Apache-2.0；归档时按仓库相对路径保存原始字节。
5. **局限**：本目录节选不是完整仓库，未归档的插件实现、SQL 迁移/schema、`rpccontext`/`audit` 内部、`ca/lifetime`、客户端 xDS 拨号实现与平台 peertracker 实现均未包含；对应静态盲区已在各篇注释、主文第 14 章与来源说明中登记。

<!-- kb-navigation:start -->

- [01-节点证明注册条目与授权缓存注释.md](01-节点证明注册条目与授权缓存注释.md)
- [02-CA密钥与X509-JWT-WIT签发轮换注释.md](02-CA密钥与X509-JWT-WIT签发轮换注释.md)
- [03-Bundle管理与联邦注释.md](03-Bundle管理与联邦注释.md)
- [04-Agent数据面Workload与SDS证明缓存注释.md](04-Agent数据面Workload与SDS证明缓存注释.md)
- [05-Server控制面授权审计CLI与配置注释.md](05-Server控制面授权审计CLI与配置注释.md)

<!-- kb-navigation:end -->
