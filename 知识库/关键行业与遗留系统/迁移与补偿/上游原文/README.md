# 迁移并行期风险专题：上游原文归档说明

取得日期：2026-12-24。本目录保存 R-DEEP-178 选定的 SSSD（LDAP/Kerberos 身份桥接、SID 到 POSIX UID 映射与手册 XML）和 Debezium（迁移并行期快照模式、快照步骤与 CDC 事件信封）固定提交源码/文档，供离线核对主机身份桥接与数据迁移一致性机制。Git 来源以 `git clone --depth 1 --filter=blob:none`（sssd）与 `git clone --depth 1 --filter=blob:none --sparse`（debezium，补齐两个 `debezium-connector-common` 子目录）拉取后按固定提交复制，未改写文件字节；单文件均小于 5 MB。

sssd 为 GPL-3.0（非 MIT），debezium 为 Apache-2.0（非 MIT）；二者均「独立归档，不并入自写 MIT 内容」，并完整保留各自许可证原文文件（`COPYING`、`LICENSE.txt`）。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 文件数（不含本说明与清单） |
| --- | --- | --- | --- |
| `sssd/` | [SSSD/sssd](https://github.com/SSSD/sssd)，提交 `046f606b9fda6a51ade8e3bd3353916da6b3a6bb`（默认分支 `master` 浅克隆 HEAD） | GPL-3.0（[COPYING](sssd/COPYING)，GPL v3 全文，源码头部注明 GPL v3 或后续版本授权）；独立归档，不并入自写 MIT 内容 | 4 |
| `debezium/` | [debezium/debezium](https://github.com/debezium/debezium)，提交 `57766a02f4e175d1faed832929f29189c69b37cb`（默认分支浅克隆 HEAD） | Apache-2.0（[LICENSE.txt](debezium/LICENSE.txt)）；独立归档，不并入自写 MIT 内容 | 4 |

## 文件说明与选取理由

### sssd（3 个手册/源码文件 + COPYING）

- [src/man/include/ldap_id_mapping.xml](sssd/src/man/include/ldap_id_mapping.xml)：被 `sssd-ldap.5.xml` 等手册包含的 ID 映射章节原文。说明 AD 为每个用户/组对象提供 `objectSID`，SID 可拆解并用算法映射到 POSIX ID（L61–80 提到 murmurhash3 算法与 `ldap_id_mapping = True` 配置示例 L106），以及 `ldap_idmap_range_min`（L120）、`ldap_idmap_range_max`（L144）范围边界定义。
- [src/providers/ldap/sdap_idmap.c](sssd/src/providers/ldap/sdap_idmap.c)：SID 与 POSIX ID 映射域运行时管理。含 `sdap_idmap_add_configured_external_range`（L80）、`sdap_idmap_find_new_domain`（L110）、`sdap_idmap_init`（L129）、`sdap_idmap_add_domain`（L345）、`sdap_idmap_get_dom_sid_from_object`（L423）与 `sdap_idmap_sid_to_unix`（L467 起：调用 `sss_idmap_sid_to_unix` 转换，遇 `IDMAP_NO_DOMAIN` 时解析域 SID 并通过回调 `find_new_domain` 注册新域后重试；遇 `IDMAP_BUILTIN_SID` 返回 `ENOTSUP`）。
- [src/man/sssd-krb5.5.xml](sssd/src/man/sssd-krb5.5.xml)：SSSD Kerberos 提供器手册原文。`krb5_server, krb5_backup_server` 配置项说明在 L74 起，`krb5_realm` 在 L103 起（含 realm 名称映射与用户主体 `username@krb5_realm` 规则说明），用于核对主机 Kerberos 桥接域与 KDC 地址配置。
- [COPYING](sssd/COPYING)：GNU GPL v3 全文。

### debezium（3 个 Java 源码文件 + LICENSE.txt）

- [debezium-connector-common/src/main/java/io/debezium/config/CommonConnectorConfig.java](debezium/debezium-connector-common/src/main/java/io/debezium/config/CommonConnectorConfig.java)：CDC 连接器公共配置基类。`SNAPSHOT_MODE_PROPERTY_NAME = "snapshot.mode"`（L77）；`snapshotModeConfigurationBased*` 布尔字段组（L86–90：分别控制快照数据、快照 schema、快照后启动流式读取以及 schema/数据错误时的处理）；`SNAPSHOT_MODE_CUSTOM_NAME`（L1122，含 `snapshot.mode` 设为 `custom` 时自定义类名非空校验，L1129–1136）与 `SNAPSHOT_MODE_CONFIGURATION_BASED_SNAPSHOT_DATA`（L1202 起）。
- [debezium-connector-common/src/main/java/io/debezium/relational/RelationalSnapshotChangeEventSource.java](debezium/debezium-connector-common/src/main/java/io/debezium/relational/RelationalSnapshotChangeEventSource.java)：关系库快照执行基类。`doExecute`（L134 起）依次记录并执行 `Snapshot step 1 - Preparing`（L149，含中断快照重检 L151–152）、`step 2 - Determining captured tables`（L158）、`step 3 - Locking captured tables`（L167–170，调用 `lockTablesForSchemaSnapshot`）、`step 4 - Determining snapshot offset`（L176）、`step 5 - Reading structure of captured tables`（L183）、`step 6 - Persisting schema history`（L187）、`step 7 - Snapshotting data`（L199）。这组步骤直接解释了「快照起点 offset 与双写增量衔接」的机制前提。
- [debezium-api/src/main/java/io/debezium/engine/ChangeEvent.java](debezium/debezium-api/src/main/java/io/debezium/engine/ChangeEvent.java)：CDC 变更事件最小接口 `ChangeEvent<K, V>`（L17–21，`key()`、`value()`），配合 `io.debezium.engine` 包中的 `Header`/`RecordChangeEvent` 等（未全部复制）说明事件主键与负载分离结构。
- [LICENSE.txt](debezium/LICENSE.txt)：Apache-2.0 全文。

## 未取得的材料与原因

- **IBM 官方迁移指南网页（大型机 z/OS 与 IBM i 数据迁移指南选章）**：本代理于 2026-12-24 用 `Invoke-WebRequest -UseBasicParsing` 请求 `https://www.ibm.com/docs/en/zos` 与 `https://www.ibm.com/docs/en/ibm-i`，两次均返回 **HTTP 403 Forbidden**（站点拒绝非浏览器脚本访问）。因此 **IBM 官方迁移指南选章原文未取得（原因：ibm.com/docs 返回 HTTP 403）**，未伪造任何 IBM 手册编号、页码或摘录。本文对大型机/IBM i 编码与数据迁移差异的机制说明按公开工程常识与数据契约整理为 `文档核对`，核心身份映射与快照衔接结论改由上述 SSSD/Debezium 上游原文静态摘录支撑。
- 未复制 SSSD 的 D-Bus/Python/测试目录与 Debezium 各数据库方言快照子类；Debezium 配置项合法枚举全集需结合对应连接器的 `*ConnectorConfig` 源码现场核对。
