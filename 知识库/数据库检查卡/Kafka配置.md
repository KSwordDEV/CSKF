# Kafka 认证与 ACL 检查

核对 Apache Kafka 的监听器协议与绑定/通告地址（`listeners`/`advertised.listeners`/`listener.security.protocol.map`）、SASL 机制与 JAAS 配置权限、SSL/TLS 证书与客户端认证模式、Authorizer 类与 `allow.everyone.if.no.acl.found`/`super.users`，并用 `kafka-acls.sh` 导出 ACL 核对主题（Topic）、消费组（Group）与集群资源权限。以只读配置读取与 `--list`/`--describe` 查询为主，不增删 ACL、不改 topic 配置。

适用系统与版本：Apache Kafka 3.x（KRaft 与 ZooKeeper 模式）与 Kafka 4.x（仅 KRaft，ZooKeeper 模式已在 Kafka 4.0 移除；`StandardAuthorizer` 自 Kafka 3.3 起用于 KRaft 标准授权） ｜ 权限与前提：能读取服务端 `<KAFKA_CONFIG>`（常 `/etc/kafka/server.properties`）与 JAAS 文件权限（文件内容含口令，只核对权限或做脱敏匹配）；执行 `kafka-acls.sh` 的账号需具备 ACL 读取权限（Authorizer 自身的 `DESCRIBE`/`DESCRIBE_CONFIGS` 或 `cluster:Action` 权限，实践中常需 `super.users` 中的管理 principal） ｜ 完整命令：`grep`/`sed`（脱敏）查 `server.properties` 与 JAAS 文件权限，`ss -lntp` 查端口，`openssl s_client` 验 TLS 端口，`kafka-acls.sh --list`、`kafka-topics.sh --list/--describe`、`kafka-broker-api-versions.sh` 验证 SASL_SSL 连通性，`grep` 查 `<LOG_PATH>` 授权拒绝与 `SaslAuthenticationException` ｜ 预期输出或字段样例：非内网/公网监听器协议为 `SASL_SSL` 或 `SSL`，`authorizer.class.name` 非空，`allow.everyone.if.no.acl.found` 为 `false`；ACL 行含 `principal=User:<USER>, host=..., operation=..., permissionType=ALLOW` ｜ 失败或空结果判据：ACL 列表为空但 `allow.everyone.if.no.acl.found` 为默认 `true` 且非空 `authorizer` 只放行匿名/无主资源，属于「空 ACL 即放行」；连接报 `TopicAuthorizationException` 是 ACL 生效拒绝而非集群故障 ｜ 对应事件与日志字段：`<KAFKA_LOG_DIR>/kafka-authorizer.log`（或配置的 authorizer logger 文件）中 `Principal`、`Operation`、`resource`、`host`、`is Allowed`/`is Denied`；`server.log` 中 `SaslAuthenticationException` 与 `Connection ... disconnected`；系统日志 `<LOG_PATH>` 与 `<EVENT_ID>` 按环境核对 ｜ 来源与许可：Apache Kafka 官方文档（Apache-2.0，2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Kafka 3.x：`authorizer.class.name` 常见取值 `kafka.security.authorizer.AclAuthorizer`（ZooKeeper 模式经典 ACL Authorizer，KRaft 下也可配置）或 `org.apache.kafka.metadata.authorizer.StandardAuthorizer`（KRaft 模式标准 Authorizer，Kafka 3.3+ 推荐，权限规则与 ACL 兼容）。Kafka 4.0 起移除 ZooKeeper，`AclAuthorizer` 在 KRaft 新配置中通常由 `StandardAuthorizer` 替代，巡检脚本应同时识别两个类名（以及厂商封装子类——若值为厂商子类，查看其父类或文档确认继承自标准 Authorizer，不能因类名不同就判为未启用授权）。
- SASL 机制：常见 `PLAIN`（明文用户名口令，必须配 SSL 通道保护，否则口令在网络上明文传输）、`SCRAM-SHA-256`/`SCRAM-SHA-512`（口令加盐迭代哈希交换，仍需 TLS 保护信道）、`GSSAPI`（Kerberos）。`OAUTHBEARER` 常用于云托管 Kafka。
- 检查 CLI 脚本位于 `<KAFKA_HOME>/bin/`（源码包解压）或 `/usr/bin/`（包管理器安装后 PATH 中）；配置文件示例路径 `/etc/kafka/server.properties`、KRaft 配置 `/etc/kafka/kraft/server.properties` 或 `<KAFKA_HOME>/config/kraft/server.properties`，统一用 `<KAFKA_CONF>` 占位符指定实际文件。

## 权限与前提

- 只读边界：只用 `--list`、`--describe`、`--describe --entity-type topics`（或 topic 列表查询）等只读参数；禁止 `--add`、`--remove`、`--create`、`--alter` 或 `kafka-configs.sh --alter`。
- 敏感信息处理：JAAS 文件（如 `kafka_server_jaas.conf`）包含 `password=`、`user_...=` 明文口令或 keytab 路径。本卡只允许 `stat` 核对权限（推荐 `600`/`640` 且属主为 `kafka`），或用 `sed` 把 `password=` 值替换成 `<REDACTED>` 后查看结构，不把 JAAS 原文复制到工单或知识库。
- 管理员客户端属性文件 `<CLIENT_PROPS>`：放在巡检人员工作目录且权限 `0600`，内容示例（生产填写后不要提交进 Git）：

```properties
security.protocol=SASL_SSL
sasl.mechanism=SCRAM-SHA-512
ssl.truststore.location=<TRUSTSTORE_PEM>
# 使用 pem 格式 CA 时 ssl.truststore.type=PEM（Kafka 支持 JKS 默认或显式 PEM）；口令行按需配置但文件权限必须 0600
```

- 占位符：`<TARGET_IP>`（Broker 地址，示例 `192.0.2.60`）、`<KAFKA_PORT>`（明文常 `9092`，SASL_SSL 常 `9093`，按实际端口）、`<KAFKA_SSL_PORT>`（SSL 端口占位符）、`<KAFKA_HOME>`（安装根目录）、`<KAFKA_CONF>`（`server.properties` 路径）、`<JAAS_CONF>`（JAAS 配置文件路径）、`<CLIENT_PROPS>`（客户端连接属性文件路径）、`<TRUSTSTORE_PEM>`（CA PEM 路径）、`<CA_CERT>`（CA PEM 路径，与 `<TRUSTSTORE_PEM>` 同义时使用同一 CA 文件）、`<KAFKA_LOG_DIR>`（Broker 日志目录，默认常为 `/var/log/kafka` 或 `logs` 目录）、`<USER>`（Kafka principal 用户名部分，如 `alice` 对应 principal `User:alice`）、`<TOPIC>`（主题名）、`<CONSUMER_GROUP>`（消费组名）、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

### 1. 监听器、SASL/SSL、Authorizer 与 ACL 默认策略检查（bash）

```bash
# 1) 读取 server.properties 中非注释的安全/网络键；所有 password= 一律 sed 打码。
sudo grep -nE '^[[:space:]]*(listeners|advertised\.listeners|listener\.security\.protocol\.map|inter\.broker\.listener\.name|security\.inter\.broker\.protocol|sasl\.|ssl\.|authorizer\.class\.name|allow\.everyone\.if\.no\.acl\.found|super\.users|auto\.create\.topics\.enable)' <KAFKA_CONF> \
  | sed -E 's/(password[[:space:]]*=[[:space:]]*)[^,[:space:]]*/\1<REDACTED>/g'

# 2) JAAS 与 keytab/证书文件权限：JAAS 内含口令，权限不应为 0644/0666/0777。
sudo stat -c '%a %U:%G %n' <JAAS_CONF> 2>/dev/null

# 3) 端口实际监听地址：确认非预期 0.0.0.0 明文 9092 是否仅绑内网或公网可达。
ss -lntp 2>/dev/null | grep -E ':(9092|9093|<KAFKA_PORT>|<KAFKA_SSL_PORT>)\b' || netstat -lntp 2>/dev/null | grep -E ':(9092|9093|<KAFKA_PORT>)\b'

# 4) 若配置 ssl.endpoint.identification.algorithm 被设为空（关闭主机名校验），单独高亮检查（grep 结果空字符串也算被显式配置）。
sudo grep -nE '^[[:space:]]*ssl\.(endpoint\.identification\.algorithm|client\.auth|keystore\.location|truststore\.location)' <KAFKA_CONF>
```

配置判读要点：`advertised.listeners` 决定客户端连上 bootstrap 后拿到的实际 Broker 地址，如果写成内网域名而客户端在外部网络，即使 TLS 配置正确也会连接超时；更危险的是把面向外部的监听器映射为 `PLAINTEXT` 而 SASL 用 `PLAIN`（口令裸奔）。`ssl.endpoint.identification.algorithm` 默认值为 `https`（启用主机名校验），显式设成空串会关闭主机名证书校验。

### 2. ACL 列表与主题权限核对（只读 CLI）

```bash
# 把 <KAFKA_HOME>/bin 临时加入本 shell 的 PATH（源码包路径；apt/yum 包若已在 /usr/bin 则此行无副作用）。
export PATH="<KAFKA_HOME>/bin:$PATH"

# 1) 导出全部 ACL 列表：--command-config 指定管理客户端的 SASL_SSL 属性文件，避免明文连入。
kafka-acls.sh --bootstrap-server <TARGET_IP>:<KAFKA_PORT> \
  --command-config <CLIENT_PROPS> --list

# 2) 也可在本地先把输出存到巡检目录 <ACL_DUMP>（仅含 principal/操作类型，不含口令），再按主体或主题筛选：
# kafka-acls.sh --bootstrap-server <TARGET_IP>:<KAFKA_PORT> --command-config <CLIENT_PROPS> --list > <ACL_DUMP>
# chmod 600 <ACL_DUMP>   # 首次写入本地后收紧权限（新建文件时 umask 可能已足够严，但显式 chmod 更稳妥）
# grep -E "principal=User:<USER>|name=<TOPIC>" <ACL_DUMP>

# 3) 主题列表与主题详情（分区数、副本因子、Topic 配置覆盖）：
kafka-topics.sh --bootstrap-server <TARGET_IP>:<KAFKA_PORT> \
  --command-config <CLIENT_PROPS> --list
kafka-topics.sh --bootstrap-server <TARGET_IP>:<KAFKA_PORT> \
  --command-config <CLIENT_PROPS> --describe --topic <TOPIC>

# 4) 用只读 API 版本探测验证管理客户端 SASL/SSL 握手能否成功（该命令只请求 ApiVersions，不读写消息）：
kafka-broker-api-versions.sh --bootstrap-server <TARGET_IP>:<KAFKA_PORT> \
  --command-config <CLIENT_PROPS> | head -n 20

# 5) 纯 SSL（非 SASL_SSL，mTLS 双向证书）端口验证证书链（若 ssl.client.auth=required，可加 -cert/-key 验证双向握手）：
openssl s_client -connect <TARGET_IP>:<KAFKA_SSL_PORT> -CAfile <CA_CERT> -brief </dev/null
```

`kafka-acls.sh` 关键参数就地说明：`--bootstrap-server` 指定至少一个 Broker 地址（用逗号分隔多个可提高可用性）；`--command-config` 传入客户端 `security.protocol`、SASL 机制与 SSL 证书库等连接属性（该参数与生产者/消费者 `--producer.config`/`--consumer.config` 不同，专门用于 AdminClient 管理命令）；`--list` 不附加 `--topic`/`--group` 过滤条件时列出所有资源上的 ACL。导出后的 `<ACL_DUMP>` 文件仍属于敏感资产拓扑信息，权限设 `0600`。

### 3. 授权日志与认证异常核查（Linux bash）

```bash
# 1) authorizer 日志路径查找：log4j 配置常为 log4j.properties / log4j2.yaml，核对 kafka-authorizer.log 配置位置。
sudo grep -R -n 'kafka.authorizer' <KAFKA_HOME>/config/log4j* /etc/kafka/log4j* 2>/dev/null | head -n 20

# 2) 在授权日志文件中查找 Denied（拒绝）记录前 50 条，避免全文扫描巨型日志。
sudo grep -m 50 -E 'is Denied|Denied request|permissionType=DENY' <KAFKA_LOG_DIR>/kafka-authorizer.log* 2>/dev/null | cut -c1-260

# 3) 在 server.log 中查 SASL 认证失败（SaslAuthenticationException）与连接异常断开。
sudo grep -m 50 -E 'SaslAuthenticationException|Authentication failed|InvalidReceiveException' <KAFKA_LOG_DIR>/server.log 2>/dev/null | cut -c1-260

# 4) systemd 部署时查 kafka 单元日志最近 100 行（单元名可能为 kafka 或 kafka-server，先 systemctl list-unit-files | grep kafka）。
journalctl -u kafka --no-pager -n 100 2>/dev/null | grep -E 'Sasl|Denied|ERROR' | tail -n 40
```

## 预期输出或字段样例

`kafka-acls.sh --list` 合成输出样例：

```text
Current ACLs for resource `ResourcePattern(resourceType=TOPIC, name=orders, patternType=LITERAL)`:
	(principal=User:app_producer, host=*, operation=WRITE, permissionType=ALLOW)
	(principal=User:app_consumer, host=*, operation=READ, permissionType=ALLOW)
Current ACLs for resource `ResourcePattern(resourceType=GROUP, name=orders-workers, patternType=LITERAL)`:
	(principal=User:app_consumer, host=*, operation=READ, permissionType=ALLOW)
Current ACLs for resource `ResourcePattern(resourceType=CLUSTER, name=kafka-cluster, patternType=LITERAL)`:
	(principal=User:*, host=*, operation=CREATE, permissionType=ALLOW)
```

判读要点：

- 最后一行 `principal=User:*`（所有用户）在集群资源上有 `CREATE`（可创建主题/对象）权限，或 `principal=User:*` 在主题 `*`（前缀匹配 `patternType=PREFIXED`）上有 `ALL`/`READ` 权限，会导致任意已认证用户越权生产/消费其他主题。
- `host=*` 表示不限制来源主机（Kafka 常见默认配置）；若收紧到特定 IP 网段，注意 Broker 看到的来源 IP 可能是 NAT 出口或代理地址，写错 `host` 白名单会导致业务中断。
- 消费端只授了 `TOPIC` 的 `READ` 而没有对应 `GROUP` 的 `READ`，会出现拉取消息报 `GroupAuthorizationException`（客户端异常名，对应消费组权限拒绝）；反之生产写主题需要 `TOPIC` 的 `WRITE`（启用幂等生产者时还需要 `CLUSTER` 的 `IDEMPOTENT_WRITE` 或主题写权限中包含幂等写授权，具体以版本 `kafka-acls.sh` 权限模型为准）。
- `permissionType=DENY` 优先级高于 `ALLOW`（Kafka ACL 语义中显式 DENY 覆盖 ALLOW，除超级用户 `super.users` 外）；排查「明明给了 ALLOW 却报无权限」时先查是否存在匹配该 principal 或其所属通配规则的 `DENY`，以及资源名称是 `LITERAL`（字面精确匹配）还是 `PREFIXED`（前缀匹配）。

`server.properties` 关键项基线对照（合成）：

```properties
listeners=SASL_SSL://:9093
advertised.listeners=SASL_SSL://<HOSTNAME>:9093
listener.security.protocol.map=SASL_SSL:SASL_SSL,PLAINTEXT:PLAINTEXT
sasl.enabled.mechanisms=SCRAM-SHA-512
authorizer.class.name=org.apache.kafka.metadata.authorizer.StandardAuthorizer
allow.everyone.if.no.acl.found=false
super.users=User:<ADMIN_PRINCIPAL>
auto.create.topics.enable=false
ssl.client.auth=none
```

`kafka-authorizer.log` 合成样例行：

```text
[2026-12-24 10:15:03,123] INFO Principal = User:unknown_app is Denied Operation = READ from host = 198.51.100.77 on resource = Topic:LITERAL:finance-payroll and resource pattern is LITERAL (kafka.authorizer.logger)
```

上面日志行展示了检测时最核心的 5 个提取对象：`Principal`（`User:<NAME>`）、判定结果（`is Allowed` / `is Denied`）、`Operation`（`READ`/`WRITE`/`CREATE`/`DESCRIBE`/`ALTER`/`DELETE`/`ALL` 等）、`host`（来源 IP）和 `resource`（`资源类型:模式:资源名`，如 `Topic:LITERAL:<TOPIC>`、`Group:LITERAL:<GROUP>`、`Cluster:LITERAL:kafka-cluster`）。实际行格式随 Authorizer 实现和版本微调，解析前先 `tail` 本机日志核对分隔符。

## 失败或空结果判据

- `kafka-acls.sh` 报 `TimeoutException: Timed out waiting for a node assignment` 或 `Bootstrap broker ... disconnected` → 网络/端口不可达，或客户端连到了非预期监听器（例如连了纯 SSL 端口但 `<CLIENT_PROPS>` 写的 `PLAINTEXT`/`SASL_PLAINTEXT`）；先 `openssl s_client` 验证该端口是不是 TLS 端口。
- 报 `SaslAuthenticationException` 或客户端日志出现 `org.apache.kafka.common.security.scram` 错误 → 管理账号口令/SCRAM 凭据错误，或 JAAS/`sasl.enabled.mechanisms` 不含客户端指定的 `sasl.mechanism`；检查 `<CLIENT_PROPS>` 中 `sasl.mechanism` 是否在 `server.properties` 的 `sasl.enabled.mechanisms` 列表内。
- `kafka-acls.sh --list` 正常退出但输出为空 → 集群**确实没有任何 ACL 规则**（不等于无访问控制风险）：此时立刻看 `server.properties` 中 `allow.everyone.if.no.acl.found`（Kafka 默认 `true`）与 `super.users`。若 `allow.everyone.if.no.acl.found=true` 且无 ACL，则所有已认证用户可读写所有主题（若监听器无认证甚至匿名可读写），属于严重配置缺口。
- `kafka-acls.sh` 报 `SecurityException` / `ClusterAuthorizationException` 或 `TopicAuthorizationException` → 当前管理 principal 自身无查看 ACL 权限（`DESCRIBE` on Cluster 或 `DESCRIBE` on 具体资源 ACL 需要相应权限）；换授权管理账号或由管理员在 Broker 本机执行，不要用业务账号的报错空结果当集群无 ACL。
- `grep Denied` 在 `kafka-authorizer.log` 查不到 → 先确认该文件是否存在且非空：`kafka.authorizer.logger` 的日志级别在 log4j 配置中可能被调成 `WARN`/`ERROR`（而常规 Allow/Deny 决策以 `INFO` 记录），或者日志文件被按天滚动成 `kafka-authorizer.log.2026-12-24-*`（要连同 `kafka-authorizer.log*` 一起匹配），或者 Broker 使用自定义 Authorizer 不写该 logger。
- 生产开启 authorizer 日志体积暴涨警告：`kafka.authorizer.logger` 若记录所有 `Allowed` 决策（默认很多版本会打 INFO 级全量决策日志），高吞吐集群每小时可产生 GB 级日志并加重磁盘与 IO 压力；巡检只抽样统计，不要为抓规则临时把全生产集群 authorizer 日志调到 DEBUG，调优建议放在变更窗口由 DBA/平台组评估。

## 对应事件与日志字段

- Authorizer 决策日志（`<KAFKA_LOG_DIR>/kafka-authorizer.log`，logger 名 `kafka.authorizer.logger`，具体文件名由 `log4j` 配置中的 appender `fileName` 决定）：
  - 文本行解析目标字段：时间戳、`level`、`Principal`（`User:<USER>`，未认证或匿名场景下可能为 `User:ANONYMOUS`）、`Decision`（`Allowed` / `Denied`）、`Operation`（`READ`、`WRITE`、`CREATE`、`DESCRIBE`、`ALTER`、`DELETE`、`ALL` 等）、`host`（来源 IP）、`resource_type`（`Topic`/`Group`/`Cluster`/`TransactionalId`/`DelegationToken` 等）、`pattern_type`（`LITERAL`/`PREFIXED`）、`resource_name`（主题名、消费组名或集群资源名 `kafka-cluster`）。
- Broker 运行日志 `<KAFKA_LOG_DIR>/server.log` 与 `<KAFKA_LOG_DIR>/state-change.log`（认证与连接层）：
  - `org.apache.kafka.common.errors.SaslAuthenticationException`（字段 `logger` 常为 `kafka.network.Processor` 或 `kafka.network.SocketServer`；日志文本含 `Exception Caught on a Connection` 与远端 `Connection from <TARGET_IP>:<PORT> disconnected` 模式）→ 对应一次 SASL 认证失败；对同一来源 IP 在短窗口内大量不同 principal 的认证失败，就是暴力破解/凭据填充信号。
  - `InvalidReceiveException` 或 `SSLHandshakeException` / `SSLException` → 常见于客户端用明文协议连了 SSL 端口（非恶意攻击时最常见的误报来源：配错 `security.protocol` 的应用节点），需要与端口配置错误区分开。
- 平台与管道占位：日志来源统一记 `<LOG_PATH>`（或 `<KAFKA_LOG_DIR>` 下具体文件路径），外部事件/SIEM 编号用 `<EVENT_ID>` 占位；systemd 部署时也可从 `journalctl -u kafka` 的 `MESSAGE` 字段取同样的文本行，字段 `_PID`、`_HOSTNAME`、`_COMM`。

## 来源与许可

- 来源：Apache Software Foundation，Apache Kafka 官方文档：
  - Security（认证与授权总览，SASL/SSL、Authorizer、`allow.everyone.if.no.acl.found`、`super.users`）：<https://kafka.apache.org/documentation/#security>（版本化文档亦见 <https://kafka.apache.org/39/security/security-overview> 等对应小版本路径，以官方站点当前版本文档为准）。
  - KRaft Authorizer（`StandardAuthorizer`）：<https://kafka.apache.org/documentation/#kraft> 与 Security 授权章节。
  - `kafka-acls.sh` 与 `kafka-topics.sh` 命令参考：官方文档 Security Authorization 与 Operations 工具章节（随 Kafka 发行包 `bin/kafka-acls.sh --help` 同步核对）。
  - 版本：Kafka 3.x–4.x 现行公开文档；取得时间：2026-12-24；许可：Apache License 2.0；适用条件：授权集群只读配置与 ACL 查询，不在生产做写入测试或修改 log4j 日志级别。
- 项目补写部分（脱敏 sed、CLI 编排、DENY/PREFIXED 判读与空 ACL 风险分析）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[Kafka 目录](../数据库/Kafka/README.md)、[数据库证书与加密](加密配置.md)、[数据库日志检测规则](数据库检测规则.md)。

## 证据状态

证据状态：文档核对。配置键、Authorizer 类名与 CLI 选项按 Apache Kafka 官方文档核对；未在 Kafka 集群执行 `--list` 或采集真实授权日志，`kafka-authorizer.log` 样例行格式已注明按实例实测格式微调正则。
