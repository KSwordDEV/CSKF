# Kafka 配置、ACL 与安全问题（R-DB-19）

- 适用系统与版本：本文标签为「文档核对」。本机 Kali WSL 无 Kafka（`raw/run3.txt:191-192`）；命令按 Apache Kafka 官方文档写成，未经实测。
- 前提：能访问 broker 的 `bootstrap` 与 Kafka 自带的 `kafka-*.sh` 工具。
- 占位符：`<BOOTSTRAP>`、`<TOPIC>`、`<GROUP>`、`<USER>`。
- 证据状态：文档核对。

## 主题与消费组巡检

```bash
# topic 列表 + 详情（含每个分区的 ISR 与配置）
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --describe
# 内部主题（__consumer_offsets 等）
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list --exclude-internal
# 全部消费组及其偏移
kafka-consumer-groups.sh --bootstrap-server <BOOTSTRAP> --list
kafka-consumer-groups.sh --bootstrap-server <BOOTSTRAP> --describe --group <GROUP>
```

判读重点（列出即可作为基线）：`retention.ms`/`cleanup.policy` 是否把敏感数据无限保留、`min.insync.replicas`、未加密传输、匿名 `PLAINTEXT` listener。

## ACL 检查

```bash
# 列出所有 ACL（需 Authorizer 开启且客户端有 Describe ACL 权限）
kafka-acls.sh --bootstrap-server <BOOTSTRAP> --list
# 看某 topic 上的 ACL
kafka-acls.sh --bootstrap-server <BOOTSTRAP> --list --topic <TOPIC>
# 看某主体（用户/组）的 ACL
kafka-acls.sh --bootstrap-server <BOOTSTRAP> --list --principal User:<USER>
# 临时授予读权限（需要 Admin 权限）
kafka-acls.sh --bootstrap-server <BOOTSTRAP> --add --allow-principal User:<USER> --operation Read --topic <TOPIC>
```

判读：`--list` 能看见 `Allow`/`Deny` 全量规则；常见问题是没有 ACL 或 `Allow * from *` 通配——即任何能连上 broker 的客户端都能读写。

## 服务端配置的静态检查清单

在可以读 broker 配置文件的授权环境下（或从配置管理/容器环境变量拿到）。`server.properties` 的关键项：

| 项 | 安全基线 | 说明 |
| --- | --- | --- |
| `listeners` / `advertised.listeners` | 只开内网、配置 `SASL_SSL` | `PLAINTEXT` 即明文 |
| `ssl.client.auth` | `required`（要双向认证时） | 否则服务端单向认证 |
| `authorizer.class.name` | 非空（如 `StandardAuthorizer`） | 为空 = 没启用授权 |
| `super.users` | 仅管理员主体 | 放回头是永久后门 |
| `allow.everyone.if.no.acl.found` | `false`（Kafka 默认 false） | 无 ACL 时是否放行 |
| `auto.create.topics.enable` | `false` | 允许任意 topic 被创建 |
| `delete.topic.enable` | 视需要 | 允许删 topic |
| `sasl.enabled.mechanisms` | `SCRAM-SHA-256/512`、`GSSAPI` | 不要用 `PLAIN` 走明文 |
| `log.retention.*` / `cleanup.policy` | 按合规设置 | 数据留存范围 |

```bash
# 从配置目录直接查关键项
grep -E '^(listeners|advertised\.listeners|authorizer\.class\.name|super\.users|auto\.create\.topics\.enable|allow\.everyone\.if\.no\.acl\.found|sasl\.enabled\.mechanisms|security\.inter\.broker\.protocol)=' /path/to/server.properties
# 容器方式部署的 broker 可从 ViewConfig 拿到环境变量
```

```bash
# Kafka 自带脚本查动态配置（部分参数支持动态修改）
kafka-configs.sh --bootstrap-server <BOOTSTRAP> --describe --entity-type topics --entity-name <TOPIC>
kafka-configs.sh --bootstrap-server <BOOTSTRAP> --describe --entity-type brokers --entity-name <BROKER_ID>
```

## 失败输出与下一分支（文档核对）

- `org.apache.kafka.common.errors.SecurityDisabledException: No Authorizer is configured on the broker` → broker 没开授权器（`authorizer.class.name` 为空），`kafka-acls.sh --list` 不可用；这本身就是「无授权」现状。
- `ClusterAuthorizationException: Cluster authorization failed` → 当前主体无 `Describe`/`Admin` 集群权限；换有权限主体或授权。
- `kafka-acls.sh: command not found` → 路径问题，见 [Kafka操作.md](Kafka操作.md)。
- `InvalidRequestException: ... Consumer group ...` → 消费组不存在或已被清。
- `TimeoutException` → ACL 检查请求没响应；确认 bootstrap 与防火墙。

## 对应检测观测（文档核对）

- 对 ACL/配置的查询请求（`DescribeAcls`、`DescribeConfigs`、`ApiVersions`）在 Broker 请求日志或安全审计里可识别。
- `super.users` 被加入新主体、`authorizer.class.name` 被置空、`listeners` 被改为 `PLAINTEXT` 都属于高危变更，应纳入配置基线监控。
- 关闭 `auto.create.topics.enable` 后，任意客户端删/建 topic 的请求在 Broker `server.log` 有记录。

## 来源与许可

- 配置项与脚本选项来自 Apache Kafka 官方文档（`server.properties` 配置文档、`kafka-acls.sh`、`kafka-configs.sh`）；Apache Kafka 为 Apache-2.0。
- 本卡无本机服务端实测，**标「文档核对」**。
