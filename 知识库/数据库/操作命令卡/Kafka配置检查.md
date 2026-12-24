# Kafka 配置、ACL 与安全问题（R-DB-19）

- 服务：Kafka ｜ 端口：9092/tcp（bootstrap，自定义 `<PORT>`） ｜ 动作：主题与消费组巡检、ACL 检查、服务端配置核查 ｜ 工具：`kafka-topics.sh`、`kafka-consumer-groups.sh`、`kafka-acls.sh`、`kafka-configs.sh`、`grep` ｜ 适用系统与版本：Apache Kafka 3.x/4.x（KRaft 下为 `StandardAuthorizer`） ｜ 前提：能访问 broker 的 bootstrap 与 Kafka 自带 `kafka-*.sh` 工具；ACL 查询需开启 Authorizer 且有 Describe ACL 权限；配置检查需能读 broker 配置文件 ｜ 占位符：`<BOOTSTRAP>`、`<TOPIC>`、`<GROUP>`、`<USER>`、`<BROKER_ID>`、`<CONFIG_PATH>` ｜ 证据状态：文档核对

## 主题与消费组巡检

`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list`
条件：bootstrap 可达时先列出全部 topic。
作用：输出 topic 名称清单。
`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --describe`
条件：不带 `--topic` 时描述全部 topic，需要统计全量配置时使用。
作用：输出每个 topic 的分区、ISR 与配置项（`Configs` 行）。
`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list --exclude-internal`
条件：只想看业务 topic、排除内部主题时使用。
作用：`--exclude-internal` 排除 `__consumer_offsets` 等内部主题。
`kafka-consumer-groups.sh --bootstrap-server <BOOTSTRAP> --list`
条件：需要枚举集群内全部消费组时使用。
作用：输出消费组名称，暴露消费端拓扑。
`kafka-consumer-groups.sh --bootstrap-server <BOOTSTRAP> --describe --group <GROUP>`
条件：已知消费组名，需查看各分区偏移与滞后时使用。
作用：输出 `CURRENT-OFFSET`、`LOG-END-OFFSET`、`LAG` 与成员信息。

判读重点（列出即可作为基线）：`retention.ms`/`cleanup.policy` 是否把敏感数据无限保留、`min.insync.replicas` 是否过低、是否未加密传输、是否配置了匿名 `PLAINTEXT` listener。

## ACL 检查

`kafka-acls.sh --bootstrap-server <BOOTSTRAP> --list`
条件：需 Authorizer 已开启且客户端有 Describe ACL 权限。
作用：`--list` 输出全部 ACL 规则（`Allow`/`Deny`）。
`kafka-acls.sh --bootstrap-server <BOOTSTRAP> --list --topic <TOPIC>`
条件：只关心某个 topic 上的授权规则时使用。
作用：`--topic` 过滤该 topic 的 ACL。
`kafka-acls.sh --bootstrap-server <BOOTSTRAP> --list --principal User:<USER>`
条件：需核查某个主体（用户/组）的权限时使用。
作用：`--principal` 按主体过滤 ACL。
`kafka-acls.sh --bootstrap-server <BOOTSTRAP> --add --allow-principal User:<USER> --operation Read --topic <TOPIC>`
条件：需要 Admin 权限；仅在授权测试/排障中临时授予。
作用：`--add` 新增规则，`--allow-principal` 指定主体，`--operation Read` 指定操作，`--topic` 指定资源。

判读：`--list` 能看见 `Allow`/`Deny` 全量规则；常见问题是没有 ACL 或出现 `Allow * from *` 通配——即任何能连上 broker 的客户端都能读写。

## 服务端配置的静态检查清单

在可以读 broker 配置文件的授权环境下（或从配置管理/容器环境变量拿到）。`server.properties` 的关键项：

| 项 | 安全基线 | 说明 |
| --- | --- | --- |
| `listeners` / `advertised.listeners` | 只开内网、配置 `SASL_SSL` | `PLAINTEXT` 即明文 |
| `ssl.client.auth` | `required`（要双向认证时） | 否则服务端单向认证 |
| `authorizer.class.name` | 非空（如 `StandardAuthorizer`） | 为空 = 没启用授权 |
| `super.users` | 仅管理员主体 | 被加入即永久后门 |
| `allow.everyone.if.no.acl.found` | `false`（Kafka 默认 false） | 无 ACL 时是否放行 |
| `auto.create.topics.enable` | `false` | 允许任意 topic 被自动创建 |
| `delete.topic.enable` | 视需要 | 允许删 topic |
| `sasl.enabled.mechanisms` | `SCRAM-SHA-256/512`、`GSSAPI` | 不要用 `PLAIN` 走明文 |
| `log.retention.*` / `cleanup.policy` | 按合规设置 | 数据留存范围 |

`grep -E '^(listeners|advertised\.listeners|authorizer\.class\.name|super\.users|auto\.create\.topics\.enable|allow\.everyone\.if\.no\.acl\.found|sasl\.enabled\.mechanisms|security\.inter\.broker\.protocol)=' <CONFIG_PATH>`
条件：能读到 broker 的 `server.properties` 时使用（容器部署可从容器配置/环境变量取）。
作用：按行首关键字一次性筛出上述关键配置项，注释行不会命中。
`kafka-configs.sh --bootstrap-server <BOOTSTRAP> --describe --entity-type topics --entity-name <TOPIC>`
条件：需要查看 topic 级动态配置（部分参数支持动态修改）时使用。
作用：`--describe` 按实体输出配置覆盖项。
`kafka-configs.sh --bootstrap-server <BOOTSTRAP> --describe --entity-type brokers --entity-name <BROKER_ID>`
条件：需要查看 broker 级动态配置时使用。
作用：`--entity-type brokers --entity-name` 指定 broker id 查询其动态配置。

## 预期输出与失败分支（文档核对）

- `org.apache.kafka.common.errors.SecurityDisabledException: No Authorizer is configured on the broker` → broker 没开授权器（`authorizer.class.name` 为空），`kafka-acls.sh --list` 不可用；这本身就是「无授权」现状。
- `ClusterAuthorizationException: Cluster authorization failed` → 当前主体无 `Describe`/`Admin` 集群权限；换有权限主体或先授权。
- `kafka-acls.sh: command not found` → 脚本路径问题，见 [Kafka操作.md](Kafka操作.md)。
- `InvalidRequestException: ... Consumer group ...` → 消费组不存在或已被清理。
- `TimeoutException` → ACL 检查请求没有响应；确认 bootstrap 与防火墙。

## 对应检测观测（文档核对）

- 对 ACL/配置的查询请求（`DescribeAcls`、`DescribeConfigs`、`ApiVersions`）在 broker 请求日志或安全审计里可识别。
- `super.users` 被加入新主体、`authorizer.class.name` 被置空、`listeners` 被改为 `PLAINTEXT` 都属于高危变更，应纳入配置基线监控。
- 关闭 `auto.create.topics.enable` 后，任意客户端删/建 topic 的请求在 broker `server.log` 有记录。

## 来源与许可

- 配置项与脚本选项来自 Apache Kafka 官方文档（`server.properties` 配置文档、`kafka-acls.sh`、`kafka-configs.sh`）；Apache Kafka 为 Apache-2.0。
- 本卡未做服务端实测，证据状态为文档核对。
