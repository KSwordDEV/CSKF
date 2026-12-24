# 数据库检查卡

本目录收录数据库与消息中间件方向的防守检查卡。卡内命令以只读查询和配置核对为主，覆盖账户权限、日志审计与基线配置；证据状态默认 `文档核对`，未在真实数据库实例执行。

- [MySQL权限](MySQL权限.md)：MySQL 账户、授权、`secure_file_priv`、远程访问与匿名账户检查。
- [MySQL日志](MySQL日志.md)：MySQL 错误日志、通用日志、慢日志与审计插件启用状态。
- [PostgreSQL认证](PostgreSQL认证.md)：PostgreSQL 认证配置与访问控制检查。
- [PostgreSQL日志](PostgreSQL日志.md)：PostgreSQL 日志与审计配置检查。
- [MongoDB配置](MongoDB配置.md)：MongoDB 认证、权限与配置基线检查。
- [Redis配置](Redis配置.md)：Redis 认证、绑定、危险命令与持久化配置检查。
- [MSSQL配置](MSSQL配置.md)：SQL Server 登录策略、特权角色、`xp_cmdshell` 表面区域、TRUSTWORTHY 与链接服务器权限检查。
- [Elasticsearch配置](Elasticsearch配置.md)：Elasticsearch 与 OpenSearch 认证、TLS、角色映射、索引权限、快照与审计日志检查。
- [Kafka配置](Kafka配置.md)：Kafka SASL/SSL、监听地址、Authorizer、ACL 与主题/消费组权限检查。
- [加密配置](加密配置.md)：数据库传输 TLS、证书有效期与权限、静态加密（TDE/LUKS/BitLocker）与备份加密密钥管理检查。
- [备份恢复](备份恢复.md)：备份新鲜度、哈希与备份集校验、文件权限、异地不可变保存与隔离恢复演练验证。
- [数据库检测规则](数据库检测规则.md)：数据库异常登录、命令执行、权限提升与批量导出的 Sigma/KQL 规则模板、离线验证与误报调优。

相关数据库资料见 [数据库总览](../数据库/README.md)。
