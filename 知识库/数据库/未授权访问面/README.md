# Redis / MongoDB / Elasticsearch 未授权访问面

## 标题与范围

本专题拆解 Redis、MongoDB、Elasticsearch 三类常见数据服务在「无认证或弱认证 + 网络可达」条件下的攻击面前提、版本差异、加固与暴露面核查。范围限于：默认端口与默认监听/保护模式、鉴权开关在源码中的判定位置、写文件/模块加载/脚本执行各自需要的配置与权限条件、以及可核对的日志与观测信号。

本专题不提供针对真实第三方部署的攻击步骤、真实凭据或真实 C2/目标地址；示例仅使用 `<TARGET_IP>`、`<PORT>` 与文档网段 `192.0.2.x`。所有命令与机制结论均来自固定提交源码与官方文档的静态阅读，未安装、启动、连接或扫描任何实例，证据状态为 `静态摘录`。

库内既有短卡可配合阅读：[Redis探查](../操作命令卡/Redis探查.md)、[Redis认证](../操作命令卡/Redis认证.md)、[Redis危险命令](../操作命令卡/Redis危险命令.md)、[MongoDB连接](../操作命令卡/MongoDB连接.md)、[MongoDB查询](../操作命令卡/MongoDB查询.md)、[Elasticsearch检查](../操作命令卡/Elasticsearch检查.md)、[Redis协议解析与脚本沙箱边界](../Redis/Redis协议解析与脚本沙箱边界/README.md)。

## 机制与材料拆解

### 1. Redis（7.2.9）：默认端口、保护模式与命令边界

- **默认端口与保护模式**：[redis.conf](上游原文/redis-7.2.9/redis.conf) L101–L111 写明「When protected mode is on and the default user has no password, the server only accepts local connections from the IPv4 address (127.0.0.1), IPv6 address (::1) or Unix domain sockets.」并以 `protected-mode yes`、`port 6379` 设定默认值；L136–L138 注明 `port 0` 表示不监听 TCP socket。
- **拒绝非本地连接的判定位置**：[src/networking.c](上游原文/redis-7.2.9/src/networking.c) L1257–L1292 的 `clientAcceptHandler` 在 `server.protected_mode && DefaultUser->flags & USER_FLAG_NOPASS` 且 `connIsLocal(conn) != 1` 时返回 `-DENIED Redis is running in protected mode because protected mode is enabled and no password is set for the default user.`，并递增 `server.stat_rejected_conn` 后 `freeClientAsync(c)`。该分支说明「无认证 + 保护模式」下拒绝来自非回环的连接，是暴露面核查的第一道判据。
- **受保护配置与危险命令默认禁用**：[redis.conf](上游原文/redis-7.2.9/redis.conf) L113–L134 说明 `dir`、`dbfilename` 等控制文件写入的指令为不可变（immutable），且 `enable-protected-configs no`、`enable-debug-command no`、`enable-module-command no` 默认阻断危险命令；取值 `no`/`yes`/`local` 分别对应「对所有连接阻断」「对所有连接放行」「仅回环放行」。[src/config.c](上游原文/redis-7.2.9/src/config.c) L3058 以 `createBoolConfig("protected-mode", ..., server.protected_mode, 1, ...)` 注册保护模式，L3142–L3144 以 `IMMUTABLE_CONFIG` 与 `PROTECTED_ACTION_ALLOWED_NO` 注册上述三项受保护配置。
- **ACL 判定与写文件/模块加载/脚本执行条件**：[src/acl.c](上游原文/redis-7.2.9/src/acl.c) L1821–L1845 的 `ACLCheckAllUserCommandPerm` 先判断 `if (u == NULL) return ACL_OK;`，再顺序遍历 `u->selectors` 调用 `ACLSelectorCheckCmd`。因此 `CONFIG SET dir/dbfilename` + `SAVE`/`BGSAVE` 写文件、`MODULE LOAD` 加载模块、`EVAL`/`FUNCTION LOAD` 执行脚本，都同时受「命令是否被执行引擎注册」「ACL 是否放行」「受保护配置是否改为 `yes`/`local`」「进程对目标目录是否有写权限」多重条件约束；任一条件不满足即不构成可写文件/可执行面。
- **版本差异（写卡时核对）**：Redis 8 起许可模式变为 RSALv2/SSPLv1/AGPLv3 三许可，且后续版本的安全默认与命令门控可能变化；本专题归档 7.2.9，不把 7.2 的默认行为直接外推到 8.x，具体差异写卡时核对。

### 2. MongoDB（r7.0.19）：默认监听与授权总开关

- **默认监听回环**：[asio_transport_layer.cpp](上游原文/mongodb-r7.0.19/src/mongo/transport/asio/asio_transport_layer.cpp) L1131–L1140 的 `AsioTransportLayer::setup()` 在 `ipList.empty() && isIngress()` 时设置 `listenAddrs = {"127.0.0.1"}`（启用 IPv6 时追加 `::1`），否则使用 `_listenerOptions.ipList`。即默认只监听回环，暴露面来自 `bindIp`/`bindIpAll` 被显式放开或前置代理转发。
- **授权关闭即全放行**：[authorization_session_impl.cpp](上游原文/mongodb-r7.0.19/src/mongo/db/auth/authorization_session_impl.cpp) L1041 的注释直述 `if (authIsOn() &&  // If the authorization is not on, then we permit anybody to do anything.`，说明 `authorization` 未启用时授权会话不阻断操作；启用后才会对游标会话 ID、冒充权限等做 `ErrorCodes::Unauthorized` 判定（L1051–L1055）。
- **角色与命令级检查**：[authorization_manager_impl.cpp](上游原文/mongodb-r7.0.19/src/mongo/db/auth/authorization_manager_impl.cpp) L334–L341 检查 `admin.system.users` 的 `schemaVersion` 必须为 `schemaVersion26Final` 或 `schemaVersion28SCRAM`，否则报错；[authorization_checks.cpp](上游原文/mongodb-r7.0.19/src/mongo/db/auth/authorization_checks.cpp) L46–L59 的 `checkAuthForCreateOrModifyView` 以 `authzSession->isAuthorizedForActionsOnNamespace(viewNs, ActionType::find)` 预判断视图创建/修改权限。写文件、模块或脚本执行类操作（如服务端 JavaScript 执行与 `setParameter`）在启用授权后均受对应 action 授权约束，具体命令在 7.0 与 5.0/6.0 之间的存废写卡时核对。
- **版本差异（写卡时核对）**：MongoDB 5.0 起逐步移除服务端 `eval` 命令，3.6 起默认绑定回环而非全网卡；这些版本边界在本归档中未逐版本源码核验，写卡时核对官方版本说明。

### 3. Elasticsearch（v8.15.5）：安全特性默认开启与脚本/仓库条件

- **默认开启安全特性**：[XPackSettings.java](上游原文/elasticsearch-v8.15.5/x-pack/plugin/core/src/main/java/org/elasticsearch/xpack/core/XPackSettings.java) L52–L71 定义 `Setting.boolSetting("xpack.security.enabled", true, ...)`，注释写明 `Setting for enabling or disabling security. Defaults to true.`；其校验器还要求启用 remote cluster server 时不得关闭安全。[Security.java](上游原文/elasticsearch-v8.15.5/x-pack/plugin/security/src/main/java/org/elasticsearch/xpack/security/Security.java) L651 以 `this.enabled = XPackSettings.SECURITY_ENABLED.get(settings);` 读取该开关，L828 根据 `XPackSettings.AUDIT_ENABLED` 创建审计组件。
- **配置文档核对**：[security-settings.asciidoc](上游原文/elasticsearch-v8.15.5/docs/reference/settings/security-settings.asciidoc) L24–L26 写明 `xpack.security.enabled` 默认为 `true`；L187–L205 给出内置 token 服务与 API key 服务默认 `true`。[configuring-stack-security.asciidoc](上游原文/elasticsearch-v8.15.5/docs/reference/security/configuring-stack-security.asciidoc) L188 提及该设置值，是 8.x 开启安全配置流程的一环。
- **写文件/脚本执行条件**：无认证或关闭 `xpack.security.enabled` 时，HTTP 9200/TCP 9300 上的集群与索引 API 不受角色限制；快照仓库写入依赖 `path.repo` 与仓库注册权限，Painless 脚本执行依赖 `script.allowed_types` / `script.allowed_contexts` 与脚本编译策略，具体默认值与 7.x vs 8.x 差异写卡时核对。本专题不展开利用步骤，只登记前置条件。

### 4. 暴露面前提对照矩阵

| 服务 | 默认端口 | 默认监听/保护 | 无认证时的边界 | 写文件/模块/脚本的主要前置条件 |
| --- | --- | --- | --- | --- |
| Redis | 6379/tcp（`redis.conf` L136，`port 0` 关闭 TCP） | `protected-mode yes` + 默认用户无口令时仅回环（`redis.conf` L111、`src/networking.c` L1261–L1292） | 非回环连接收到 `-DENIED` 并计入 `stat_rejected_conn` | ACL 放行对应命令（`src/acl.c` L1821）；`enable-protected-configs`/`enable-debug-command`/`enable-module-command` 由默认 `no` 改为 `yes`/`local`（`src/config.c` L3142–L3144）；进程对 `dir` 有写权限；模块文件已存在于本地文件系统 |
| MongoDB | 27017/tcp（写卡时核对配置模板） | `ipList` 为空时 `listenAddrs = {"127.0.0.1"}`（`asio_transport_layer.cpp` L1133–L1134） | `authIsOn()` 为假时不阻断会话操作（`authorization_session_impl.cpp` L1041） | 端口对非回环可达（显式 `bindIp`/`bindIpAll` 或代理转发）；授权关闭或具备相应 action；服务端可执行能力与版本相关，写卡时核对 |
| Elasticsearch | 9200/tcp（HTTP）、9300/tcp（节点间，写卡时核对） | `xpack.security.enabled` 默认 `true`（`XPackSettings.java` L53、`security-settings.asciidoc` L26） | 关闭安全特性或匿名角色被放宽时，HTTP API 不受角色限制 | `path.repo` 与仓库注册权限；脚本类型/上下文策略；进程账户对目标路径的写权限；具体默认值写卡时核对 |

矩阵中「无认证时的边界」只描述源码可见判定，不等于「可直接执行写文件/模块加载/脚本」；后者还需同时满足配置、权限与文件系统条件。

### 5. 版本与时间边界

- 本专题归档的三个固定标签仅代表 2026-12-24 核对时的一个版本点：Redis 7.2.9、MongoDB r7.0.19、Elasticsearch v8.15.5。低版本（例如 Redis 6 及更早无 ACL、MongoDB 3.6 前默认全网卡、Elasticsearch 7.x 默认关闭安全）与高版本（Redis 8.x 三许可与安全默认值调整、MongoDB 8.x、Elasticsearch 8.16+ / 9.x）均未在本次归档中逐版本比对。
- 因此任何「某版本默认可未授权访问」或「某版本已修复」的结论均须按目标实际版本核对官方发布说明与配置模板，写卡时核对；不得把 7.2.9 的 `redis.conf` 注释直接套用到 Redis 8。
- 配置模板中的注释与源码默认值可能随小版本变化；核查顺序应为「实际生效配置 → 进程监听与权限 → 源码/文档中的默认判定」，三层不一致时以实际生效值为准并记录差异。

## 检测观测与核对清单

| 对象 | 信号与日志/事件字段 | 误报边界与核对动作 |
| --- | --- | --- |
| Redis | `stat_rejected_conn` 增长、`-DENIED Redis is running in protected mode` 拒绝文本；`CONFIG SET`、`MODULE LOAD`、`EVAL`/`FUNCTION LOAD`、认证失败 `-WRONGPASS`/`-NOAUTH`；网络侧 6379/tcp 非回环入站 | 应用正常配置热更新也会调用 `CONFIG SET`；需结合来源 IP、用户身份与 `ACL LOG` 区分。未收集日志前不写死阈值。 |
| MongoDB | 27017/tcp 非回环入站；`mongod` 审计事件中的 `authenticate`、`createUser`、`setParameter`、命令授权失败；KDS/系统层无可直接对应字段 | 内网服务间正常连接与监控探针会产生高频 `find`/`ping`；以授权开关、来源主机与命令类型联合判定。审计默认不开启，缺日志时标盲区。 |
| Elasticsearch | 9200/tcp、9300/tcp 非回环入站；安全审计日志（`xpack.security.audit.enabled`）中的 `authentication_failed`、`access_granted`、`access_denied`、API key 创建；`_cluster/settings` 变更 | 负载均衡健康检查与 Collectd/Metricbeat 采集会产生常规只读请求；仅凭 401/403 不能判定暴露，需核对 `xpack.security.enabled` 与实际监听地址。 |
| 通用暴露面核查 | 监听地址（`bind`/`protected-mode`/`net.bindIp`/`network.host`）、认证开关、进程运行账户对 `dir`/`path.repo` 的写权限、上游代理与容器端口映射 | 仅本机回环监听 + 保护模式/授权开启时不得判定为未授权；容器端口映射或反向代理可能绕过进程绑定判断。 |

ATT&CK ID：本专题未逐条核对technique 定义与子技术归属，写卡时核对（不预填 ID）。

核对清单（均为静态核对动作，未在真实环境执行）：
1. 核对进程实际监听地址与端口，而非仅读配置文件注释。
2. 核对认证与授权开关的实际生效值，以及默认用户/内置用户是否仍为空口令。
3. 核对高危命令、模块加载、脚本执行与文件写入路径是否被 ACL/角色/不可变配置阻断。
4. 核对审计日志是否开启、留存周期与字段覆盖是否满足日志前提；无日志时注明盲区。
5. 仅在授权隔离靶场验证上述条件；导入与检索不执行任何命令。

### 场景卡与证据保存建议

- 一张暴露面核查卡只覆盖「一个服务 × 一项判定」：例如「Redis 保护模式与非回环监听判定」「MongoDB `bindIp` 与授权开关判定」「Elasticsearch `xpack.security.enabled` 与审计开关判定」，不把三种服务混写在同一张卡内。
- 每条判定保留：目标版本、生效配置来源、监听地址取证方式、认证/授权开关、审计日志是否开启、以及结论所依赖的上游文件路径与行号。
- 对「未授权」结论采用双重确认：一是网络可达性（非回环监听与端口放通），二是鉴权判定（无口令/授权关闭），缺一不可；仅有 banner 或版本回显时只记「信息暴露」，不记「未授权访问」。
- 任何写文件、模块加载或脚本执行验证只能在授权隔离靶场进行，并记录实例版本、前提、影响与恢复办法；不把靶场结果外推为真实第三方部署结论。

## 来源与许可

- 来源项目/文档：Redis `redis/redis` tag `7.2.9`（提交 `080b99d9827eac9e8a6639922d64b8a8cc5c930c`），许可 BSD-3-Clause（[COPYING](上游原文/redis-7.2.9/COPYING)）；MongoDB `mongodb/mongo` tag `r7.0.19`（提交 `6cf88233f0c649695862b1b5be20c04b87f7e8f1`），许可 SSPL-1.0（[LICENSE-Community.txt](上游原文/mongodb-r7.0.19/LICENSE-Community.txt)）；Elasticsearch `elastic/elasticsearch` tag `v8.15.5`（提交 `b10896bcfe167cce44a84ba2771d101fb596d40d`），许可 Elastic License 2.0 / SSPL-1.0 / AGPLv3 三许可（[LICENSE.txt](上游原文/elasticsearch-v8.15.5/LICENSE.txt)）。
- 取得时间：2026-12-24；归档说明见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：以上三份上游均非 MIT 许可，**独立归档，不并入自写 MIT 内容**；本专题自写中文说明采用 MIT。仅用于授权隔离环境下的防御核查与教学，不对真实第三方部署执行测试。
- 证据状态：`静态摘录`。仅核对固定提交源码与文档原文，未编译、启动、连接、扫描或实测任何数据库实例；版本差异、审计字段默认值与阈值均标「写卡时核对」。
