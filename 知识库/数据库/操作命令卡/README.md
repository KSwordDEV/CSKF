# 数据库操作命令卡

本目录命令卡按数据库类型编排（卡头或要点标注“文档核对”的卡未在本靶场运行，其余为靶场实测卡）。实测环境：Kali GNU/Linux Rolling 2026.3（WSL2 内核 6.18.33.2-microsoft-standard-WSL2），全部服务只绑 `127.0.0.1` 高端口、用户态实例，不使用系统服务。

## 索引

| 命令卡 | 覆盖任务 | 要点 |
| --- | --- | --- |
| [MySQL连接.md](MySQL连接.md) | R-DB-01 | `mariadb -h/-P/-u/-p`、`status`、`VERSION()`、`CURRENT_USER()`、`SHOW GRANTS` |
| [Oracle监听与SID探测.md](Oracle监听与SID探测.md) | R-KALI-166 | TNS 版本/端口核对、`oracle-sid-brute` 与 `sidguess` SID 字典、oscanner 口令插件与参数边界（文档核对） |
| [MySQL枚举.md](MySQL枚举.md) | R-DB-02 | `SHOW DATABASES/TABLES/COLUMNS`、`information_schema`、拒绝后的报错文本 |
| [MySQL文件与提权.md](MySQL文件与提权.md) | R-DB-03 | `@@secure_file_priv`、`LOAD_FILE`、`INTO OUTFILE`、`@@plugin_dir`、`mysql.func` |
| [MySQL导出.md](MySQL导出.md) | R-DB-04 | `mysqldump --all-databases`、单表导出、app 用户缺 `LOCK TABLES` 的绕法 |
| [PostgreSQL连接.md](PostgreSQL连接.md) | R-DB-05 | `psql` 连接串、`\du`/`\l`/`\dn`、`current_user`、认证配置差异 |
| [PostgreSQL枚举.md](PostgreSQL枚举.md) | R-DB-06 | `\dt`/`\d`、`information_schema`、`has_table_privilege`、`pg_read_file` 拒绝 |
| [PostgreSQL提权.md](PostgreSQL提权.md) | R-DB-07 | 角色属性、`pg_available_extensions`、`CREATE EXTENSION dblink`、`SECURITY DEFINER` |
| [PostgreSQL导出.md](PostgreSQL导出.md) | R-DB-08 | `pg_dump`（plain/custom/`--schema-only`）、`pg_restore -l`、`pg_dumpall`、app 用户失败原因 |
| [Redis探查.md](Redis探查.md) | R-DB-09 | `redis-cli -h -p`、`PING`/`INFO`/`CONFIG GET`/`ACL LIST`、未授权判断 |
| [Redis危险命令.md](Redis危险命令.md) | R-DB-10 | `KEYS`/`SCAN`/`TYPE`/`GET`、`EVAL`、`MODULE LOAD`/`CONFIG SET` 的拒绝文本与 MONITOR 可见范围、`--scan`/`--raw` 与 `-e` 退出码 |
| [Redis认证.md](Redis认证.md) | R-DB-11 | 无 `requirepass` 与带 `requirepass` 的对比、`AUTH`、`--user`/ACL 用户、`NOAUTH`/`WRONGPASS` |
| R-DB-12 | [MongoDB连接.md](MongoDB连接.md) | 连接/认证、枚举与权限边界；mongosh 交互 shell、`show dbs`/`show collections`/`db.stats()` 与 `-p` 提示 | 靶场实测；mongosh 交互为文档核对 |
| [MongoDB查询.md](MongoDB查询.md) | R-DB-13 | `find` 投影、`$ne`/`$gt`/`$regex`/`$where`、聚合、认证后的权限边界 |
| [NoSQLMap探测.md](NoSQLMap探测.md) | R-KALI-165 | NoSQLMap 0.7 可用性、交互菜单/CLI 参数、MongoDB 枚举与 Web 注入输出（文档核对；Kali 与 PyPI 均无包） |
| [SQLite.md](SQLite.md) | R-DB-14 | `sqlite3` `.tables`/`.schema`/`sqlite_master`、`PRAGMA journal_mode`、文件大小与 strings |
| [MSSQL连接.md](MSSQL连接.md) | R-DB-15 | `impacket-mssqlclient` 参数与交互命令、`mssqlpwner` 子命令、NSE 脚本（文档核对） |
| [MSSQL命令执行.md](MSSQL命令执行.md) | R-DB-16 | `xp_cmdshell` 开关链、`sp_configure`、`impacket` 交互命令（文档核对） |
| [MSSQL文件与链接.md](MSSQL文件与链接.md) | R-DB-17 | `OPENROWSET`、链接服务器查询、`sp_linkedservers`（文档核对） |
| [Kafka操作.md](Kafka操作.md) | R-DB-18 | `kafka-topics.sh`/`kafka-console-consumer.sh`、bootstrap、SASL 配置（文档核对） |
| [Kafka配置检查.md](Kafka配置检查.md) | R-DB-19 | topic/消费组/ACL 检查、配置静态扫描（文档核对） |
| [Elasticsearch检查.md](Elasticsearch检查.md) | R-DB-20 | `_cat/indices`、节点信息、未授权判断、认证（文档核对） |
| [数据库指纹.md](数据库指纹.md) | R-DB-21 | `nmap -sV`、默认端口 3306/5432/6379/27017、主动/被动 banner 差异 |
| [凭据位置.md](凭据位置.md) | R-DB-22 | 应用配置、环境变量、`pg_hba.conf`、`redis.conf`、进程命令行 |
| [备份文件.md](备份文件.md) | R-DB-23 | `find` 备份扩展名、`grep INSERT INTO`、SQLite `strings`、tar 打包留档 |
| [日志与审计.md](日志与审计.md) | R-DB-24 | MySQL 错误/慢日志、PG `log_*` 设置与 `pg_stat_activity`、Redis 日志、Mongo 日志 |

## 实测环境与证据

- 靶场配置与原始输出在 `work/redteam/lab-20261227/`（本地，被 `.gitignore` 忽略）。
- 实例与端口：MariaDB 11.8.9 `127.0.0.1:13306`（root 口令 `lab_root_pw`，应用用户 `app`）、PostgreSQL 18.6 `127.0.0.1:15432`（`pg_hba.conf` 为 `trust`，角色 `app`）、Redis 8.0.6 `127.0.0.1:16379`（无 `requirepass`）+ 临时带 `requirepass` 实例 `16479`、MongoDB 7.0.14 `127.0.0.1:27017`（先无认证种子，再 `--auth` 重启）、SQLite 3.53.4 文件 `/tmp/lab7/sqlite/lab.db`。
- 原始输出文件：`work/redteam/lab-20261227/raw/run1.txt`（335 行，连接与枚举）、`raw/run2.txt`（521 行，导出/提权条件/Redis 认证与危险命令）、`raw/run3.txt`（268 行，日志/凭据/备份/工具可用性）、`raw/run4.txt`（226 行，Mongo 首次）、`raw/run5.txt`（146 行，Mongo 认证修正）。

## 证据状态说明

- 标「靶场实测」的命令在当前 Kali WSL 靶场有真实输出可复核。
- 标「文档核对」的命令因本机没有对应服务端或客户端（MSSQL 无服务端、Kafka/Elasticsearch 无实例）只能对照官方文档与工具 `--help` 写成，执行前需自行在具备对应服务的环境验证。
- NoSQLMap 不在 Kali 源或 PyPI，只能按固定提交自取；它仅支持 Python 2.7，`--dbPort` 的帮助文本与实际语义不一致，`setup.py` 的 `NoSQLMap` console 入口按源码调用链不可用，需以 `python2 nosqlmap.py` 运行。

## 相关机制原文

- MySQL/MariaDB：[Web安全/安全测试方法](../../Web安全/安全测试方法/README.md) 下的 `渗透测试维基-Web与数据库` 数据库评估章节（本库 `知识库/数据库/` 暂无 MySQL 机制专题）
- PostgreSQL：[PostgreSQL/](../PostgreSQL/README.md)
- Redis：[Redis/](../Redis/README.md)
- MongoDB：[MongoDB/](../MongoDB/README.md)
- SQLite：[SQLite/](../SQLite/README.md)
- Kafka：[Kafka/](../Kafka/README.md)
- 身份与凭据：R-IDN 系列命令卡见 [身份命令卡](../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/README.md)

<!-- kb-navigation:start -->

- [Elasticsearch检查.md](Elasticsearch检查.md)
- [Kafka操作.md](Kafka操作.md)
- [Kafka配置检查.md](Kafka配置检查.md)
- [MSSQL命令执行.md](MSSQL命令执行.md)
- [MSSQL文件与链接.md](MSSQL文件与链接.md)
- [MSSQL连接.md](MSSQL连接.md)
- [MongoDB查询.md](MongoDB查询.md)
- [MongoDB连接.md](MongoDB连接.md)
- [MySQL导出.md](MySQL导出.md)
- [MySQL文件与提权.md](MySQL文件与提权.md)
- [MySQL枚举.md](MySQL枚举.md)
- [MySQL连接.md](MySQL连接.md)
- [NoSQLMap探测.md](NoSQLMap探测.md)
- [Oracle监听与SID探测.md](Oracle监听与SID探测.md)
- [PostgreSQL导出.md](PostgreSQL导出.md)
- [PostgreSQL提权.md](PostgreSQL提权.md)
- [PostgreSQL枚举.md](PostgreSQL枚举.md)
- [PostgreSQL连接.md](PostgreSQL连接.md)
- [Redis危险命令.md](Redis危险命令.md)
- [Redis探查.md](Redis探查.md)
- [Redis认证.md](Redis认证.md)
- [SQLite.md](SQLite.md)
- [凭据位置.md](凭据位置.md)
- [备份文件.md](备份文件.md)
- [数据库指纹.md](数据库指纹.md)
- [日志与审计.md](日志与审计.md)

<!-- kb-navigation:end -->
