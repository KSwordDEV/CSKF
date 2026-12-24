# Kafka 基础操作（R-DB-18）

- 服务：Kafka ｜ 端口：9092/tcp（bootstrap，自定义 `<PORT>`） ｜ 动作：topic 管理、生产与消费、消费组进度查看 ｜ 工具：`kafka-topics.sh`、`kafka-console-consumer.sh`、`kafka-console-producer.sh`、`kafka-consumer-groups.sh`、`kafka-broker-api-versions.sh` ｜ 适用系统与版本：Apache Kafka 3.x/4.x 客户端脚本 ｜ 前提：有集群 bootstrap 地址（`<BOOTSTRAP>`，形如 `<TARGET_IP>:<PORT>`），客户端工具在同版本发行包 `bin/` 下；SASL/TLS 视集群配置 ｜ 占位符：`<BOOTSTRAP>`、`<TOPIC>`、`<GROUP>`、`<USER>`、`<PASS>`、`<CLIENT_CONF>`、`<TRUSTSTORE_PATH>` ｜ 证据状态：文档核对

## 基础脚本与连接

`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list`
条件：bootstrap 可达时先列出 topic；`--bootstrap-server` 是 2.2+ 的推荐写法，替代旧的 `--zookeeper`。
作用：输出集群全部 topic 名称，是最直接的元数据暴露。
`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --describe --topic <TOPIC>`
条件：已知 topic 名，需看分区、副本、ISR 与配置时使用。
作用：`--describe` 输出各分区的 Leader/Replicas/Isr 以及 `Configs` 行（保留策略、压缩方式等）。
`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --create --topic <TOPIC> --partitions 3 --replication-factor 1`
条件：有创建 topic 的 ACL；`replication-factor` 不能超过 broker 数。
作用：`--create` 新建 topic，`--partitions` 指定分区数，`--replication-factor` 指定副本数。
`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --delete --topic <TOPIC>`
条件：有删除 topic 权限且 broker 允许 `delete.topic.enable` 时使用。
作用：`--delete` 删除指定 topic 及其数据。
`kafka-broker-api-versions.sh --bootstrap-server <BOOTSTRAP> | head -5`
条件：需要验证连通性、查看 broker 支持的 API 版本范围时使用。
作用：输出各 broker 的 API 版本区间，`head -5` 只看开头几行。
`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --describe --under-replicated-partitions`
条件：需从管理侧检查副本不足的分区时使用。
作用：`--under-replicated-partitions` 只列出 ISR 小于副本数的分区。

## 生产与消费（读数据）

`kafka-console-consumer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC> --from-beginning --max-messages 10`
条件：有读该 topic 的 ACL；`--from-beginning` 会读全部历史，只应在授权测试中执行。
作用：`--from-beginning` 从最早消息开始消费，`--max-messages` 限制读取条数，避免拉回整个 topic。
`kafka-console-consumer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC> --from-beginning --property print.key=true --property print.timestamp=true --max-messages 5`
条件：需要同时查看消息 key 与时间戳时使用。
作用：`--property print.key=true` 输出 key，`--property print.timestamp=true` 输出时间戳，`--max-messages 5` 限量。
`kafka-consumer-groups.sh --bootstrap-server <BOOTSTRAP> --describe --group <GROUP>`
条件：需要查看某消费组各分区的当前偏移与滞后时使用。
作用：`--describe --group` 输出 `CURRENT-OFFSET`、`LOG-END-OFFSET` 与 `LAG`，`LAG` 表示消费滞后。
`echo '{"test":1}' | kafka-console-producer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC>`
条件：有写权限才可用；仅用于授权环境的功能验证。
作用：从 stdin 读一行作为一条消息写入 topic，`echo` 提供单条测试消息。

判读：`--from-beginning` 与 `--group` 组合时组偏移优先。

## 认证与加密配置

客户端通过 `--command-config <CLIENT_CONF>` 指定安全参数（消费者/生产者/管理工具都支持），不要把口令直接写在命令行。`<CLIENT_CONF>`（如 `client.properties`）常用配置项：

| 配置项 | 示例值 |
| --- | --- |
| `security.protocol` | `SASL_SSL` |
| `sasl.mechanism` | `PLAIN`（或 `SCRAM-SHA-256`/`SCRAM-SHA-512`/`GSSAPI`） |
| `sasl.jaas.config` | `org.apache.kafka.common.security.plain.PlainLoginModule required username="<USER>" password="<PASS>";` |
| `ssl.truststore.location` | `<TRUSTSTORE_PATH>`（信任库文件路径） |
| `ssl.truststore.password` | `<PASS>` |

`kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list --command-config <CLIENT_CONF>`
条件：集群启用了 SASL/TLS 时使用，不带配置会认证失败。
作用：`--command-config` 加载客户端安全属性文件后再执行 `--list`。
`kafka-console-consumer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC> --from-beginning --max-messages 5 --command-config <CLIENT_CONF>`
条件：集群启用 SASL/TLS 且已有读权限时使用。
作用：带安全配置消费指定条数消息，其余参数同前。

判读：`SASL_PLAINTEXT`/`SASL_SSL` 下若没带 `--command-config` 会报认证失败；`PLAIN` 机制即明文口令（只在 TLS 下安全），`SCRAM-SHA-256/512` 在该文件里同样用 `PlainLoginModule` 但服务端存散列；Kerberos 用 `GSSAPI` 并配 `sasl.kerberos.service.name=kafka`。

## 预期输出与失败分支（文档核对）

- `TimeoutException: Topic ... not present in metadata after ... ms` → topic 不存在或 bootstrap 不可达；先 `--list` 确认。
- `SaslAuthenticationException: Authentication failed` → 没带 `--command-config` 或口令错。
- `TopicAuthorizationException: Not authorized to access topics: [...]` → ACL 拒绝该主体；看 `kafka-acls.sh --list`（见 [Kafka配置检查.md](Kafka配置检查.md)）。
- `DisconnectException: null (CONNECT)` / `Connection refused` → bootstrap 地址或端口错；用 `kafka-broker-api-versions.sh` 验证连通。
- `InvalidReplicationFactorException` → 副本数大于 broker 数；调小 `--replication-factor`。
- `kafka-topics.sh: command not found` → 用发行包 `bin/` 目录下的绝对路径调用，或把 `bin/` 加入 PATH。

## 对应检测观测（文档核对）

- Broker 端日志（`server.log`）记录 `Authorization failed` 与错误的 SASL 认证；`kafka-authorizer-...` 审计日志（若开启 `authorizer.log.if.allowed`）记录授权拒绝。
- 大量 `--list`/`--describe` 元数据请求属于信息收集；`MetadataRequest` 在 broker 的请求日志或 JMX 指标中可见。
- 消费组 offset 从 `earliest` 开始读取全部历史是异常行为特征（正常消费者按组偏移增量读）；可从 `__consumer_offsets` 与消费组 offset 变化推断。

## 来源与许可

- 命令与选项来自 Apache Kafka 官方文档（`kafka-topics.sh`、`kafka-console-consumer.sh`、`kafka-consumer-groups.sh`、`kafka-console-producer.sh`）与官方客户端配置参考；Apache Kafka 为 Apache-2.0。
- 本卡未做服务端实测，证据状态为文档核对。
