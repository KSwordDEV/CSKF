# Kafka 基础操作（R-DB-18）

- 适用系统与版本：本文标签为「文档核对」。本机 Kali WSL 无 Kafka（`kafka-topics.sh`/`kafka-console-consumer.sh` 缺失，`raw/run3.txt:191-192`）；命令按 Apache Kafka 官方文档（3.x/4.x）与常见发行版脚本路径写成，未经实测。
- 前提：有 Kafka 集群 bootstrap 地址（`<HOST>:9092`），且客户端工具在同版本发行包 `bin/` 下；有或无 SASL/TLS 视集群配置。
- 占位符：`<BOOTSTRAP>`、`<TOPIC>`、`<GROUP>`。
- 证据状态：文档核对。

## 基础脚本与连接

```bash
# 列出 topic（--bootstrap-server 是 2.2+ 推荐写法，替代旧 --zookeeper）
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list
# 看单个 topic 的详情（分区、副本、ISR、配置）
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --describe --topic <TOPIC>
# 创建 / 删除 topic（需要相应 ACL）
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --create --topic <TOPIC> --partitions 3 --replication-factor 1
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --delete --topic <TOPIC>
# 看集群/控制器/broker
kafka-broker-api-versions.sh --bootstrap-server <BOOTSTRAP> | head -5
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --describe --under-replicated-partitions
```

判读：`--list` 直接泄露集群 topic 清单；`--describe` 的 `Configs` 行给出保留策略、压缩方式等；`replication-factor` 不能超过 broker 数。

## 生产与消费（读数据）

```bash
# 从最早消息开始消费（--from-beginning 读全部历史）
kafka-console-consumer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC> --from-beginning --max-messages 10
# 消费并显示 key/value 分隔符、时间戳
kafka-console-consumer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC> --from-beginning \
  --property print.key=true --property print.timestamp=true --max-messages 5
# 按消费组看消费进度（lag）
kafka-consumer-groups.sh --bootstrap-server <BOOTSTRAP> --describe --group <GROUP>
# 从 stdin 发消息（写数据；有写权限才可用）
echo '{"test":1}' | kafka-console-producer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC>
```

判读：`--max-messages` 限制读的条数，避免把整个 topic 拉回来；`kafka-consumer-groups.sh --describe` 的 `LAG` 表示消费滞后；`--from-beginning` 与 `--group` 组合时组偏移优先。

## 认证与加密配置

Kafka 客户端用 `--command-config <properties>`（消费者/生产者/管理工具都支持）指定安全参数，不要在命令行明文写口令：

```properties
# client.properties
security.protocol=SASL_SSL
sasl.mechanism=PLAIN
sasl.jaas.config=org.apache.kafka.common.security.plain.PlainLoginModule required username="<USER>" password="<PASSWORD>";
ssl.truststore.location=/path/to/truststore.jks
ssl.truststore.password=<TRUSTSTORE_PASSWORD>
```

```bash
# 带配置文件连接
kafka-topics.sh --bootstrap-server <BOOTSTRAP> --list --command-config client.properties
kafka-console-consumer.sh --bootstrap-server <BOOTSTRAP> --topic <TOPIC> --from-beginning --max-messages 5 --command-config client.properties
```

判读：`SASL_PLAINTEXT`/`SASL_SSL` 时若没带 `--command-config`，会报认证失败；`PLAIN` 机制就是明文冒户口令（只在 TLS 下安全），`SCRAM-SHA-256/512` 用同样 `PlainLoginModule` 但服务端存散列；`kerberos` 用 `GSSAPI` + `sasl.kerberos.service.name=kafka`。

## 失败输出与下一分支（文档核对）

- `TimeoutException: Topic ... not present in metadata after ... ms` → topic 不存在或 bootstrap 不可达；先 `--list` 确认。
- `SaslAuthenticationException: Authentication failed` → 没带 `--command-config` 或口令错。
- `TopicAuthorizationException: Not authorized to access topics: [...]` → ACL 拒绝该主体；看 `kafka-acls.sh --list`（见 [Kafka配置检查.md](Kafka配置检查.md)）。
- `DisconnectException: null (CONNECT)` / `Connection refused` → bootstrap 地址/端口错；`kafka-broker-api-versions.sh` 验证连通。
- `InvalidReplicationFactorException` → 副本数 > broker 数；调小 `--replication-factor`。
- `kafka-topics.sh: command not found` → 用绝对路径 `<kafka_dir>/bin/kafka-topics.sh`，或在 PATH 里加 `bin/`。

## 对应检测观测（文档核对）

- Broker 端日志（`server.log`）记录 `Authorization failed` 与错误的 SASL 认证；`kafka-authorizer-...` 审计日志（若开启 `authorizer.log.if.allowed`）记录授权拒绝。
- 大量 `--list`/`--describe` 元数据请求属于信息收集；`MetadataRequest` 在 broker 的请求日志（若开 `num.network.threads` 调试日志）或 JMX 指标可见。
- 消费组 `offset` 从 `earliest` 开始读取全部历史是异常行为特征（正常消费者按组偏移增量读）；可从 `__consumer_offsets` 与消费组 offset 变化推断。

## 来源与许可

- 命令与选项来自 Apache Kafka 官方文档（`kafka-topics.sh`、`kafka-console-consumer.sh`、`kafka-consumer-groups.sh`、`kafka-console-producer.sh`）与官方客户端配置参考；Apache Kafka 为 Apache-2.0。
- 本卡无本机服务端实测，**标「文档核对」**。
