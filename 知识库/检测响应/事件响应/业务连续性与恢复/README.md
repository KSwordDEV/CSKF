# 业务连续性与恢复：Velero v1.19.0 的备份编排、数据搬运、对象存储与恢复重建

本专题以开源 Kubernetes 备份恢复工具 Velero 的固定版本 **v1.19.0** 为样本，拆解一套集群级备份与恢复系统如何把“备份点是否可信、哪些集群资源与卷数据被采集、异步插件与卷快照如何收尾、对象存储里究竟写了什么、过期删除和存储桶清理按什么顺序执行、恢复前如何校验来源、命名空间/RBAC/ServiceAccount/PVC 等身份与绑定关系如何重建、卷数据通过哪条路径回到集群、恢复结果在什么条件下只能算部分失败”落到控制器状态机、归档格式、对象存储布局、节点代理、仓库加密与恢复动作里。全部内容固定到 `velero-io/velero` 标签 `v1.19.0`（提交 `037f46918b63b9d4141e4051a22380802c2d615a`，许可 Apache-2.0），代码、随仓库设计文档与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装、启动或执行 Velero、Go、Kubernetes、etcd、Kopia、MinIO/S3 兼容存储、CSI 驱动、节点代理或任何脚本，未执行 CLI 备份/恢复/删除/同步/维护作业，未运行任何检测规则或验证步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档范围、架构与资源模型、备份队列与状态机、采集过滤与 ItemBlock、Hook/异步操作/终稿、卷备份与数据搬运、对象存储布局与同步、TTL/GC/删除链、Schedule 调度、恢复校验与阶段机、恢复执行与既有资源策略、身份与信任重建、仓库/维护/失败排查、证据边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-备份采集与ItemBlock注释.md](拆解注释/01-备份采集与ItemBlock注释.md) | `backup.go`、`item_collector.go`、`item_backupper.go`、`itemblock.go`：过滤与资源策略、采集排序、ItemBlock 与并发、BIA/附加项、PV 快照选择、异步操作、终稿重写 |
| [拆解注释/02-控制器状态机与调度同步注释.md](拆解注释/02-控制器状态机与调度同步注释.md) | `backup_controller.go`、`backup_queue_controller.go`、`backup_finalizer_controller.go`、`backup_sync_controller.go`、`schedule_controller.go`：准备校验、队列冲突、终稿上传、终态判定、跨集群同步、Cron 触发与非追赶 |
| [拆解注释/03-恢复执行与既有资源策略注释.md](拆解注释/03-恢复执行与既有资源策略注释.md) | `restore_controller.go`、`restore.go`、`restore_finalizer_controller.go`、`restore_operations_controller.go`、`pvc_action.go`：恢复校验、解压与优先级、PV 决策、既有资源策略、标签/状态恢复、Finalizer 收尾 |
| [拆解注释/04-卷备份恢复与仓库数据搬运注释.md](拆解注释/04-卷备份恢复与仓库数据搬运注释.md) | `podvolume/backupper.go`、`restorer.go`、`util.go`、`repository/keys/keys.go`、`ensurer.go`、`uploader/types.go`、`uploader/kopia/snapshot.go`、`repository/backup_repo_op.go`、`backup_repository_controller.go`：PVB/PVR、节点代理、仓库密钥、维护周期、上传器类型 |
| [拆解注释/05-删除GC对象存储与信任重建动作注释.md](拆解注释/05-删除GC对象存储与信任重建动作注释.md) | `gc_controller.go`、`backup_deletion_controller.go`、`object_store.go`、`object_store_layout.go`、`restore/actions/*`：过期标记、DBR 删除顺序、对象存储写入/清理、Pod/SA/Secret/Service/RBAC 恢复动作 |
| [检测映射.md](检测映射.md) | Velero 运营观测面（Kubernetes API/CRD/Event、对象存储、仓库、节点代理、日志、指标）、关键字段判据、9 条行为链、查询方向与盲区（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、116 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 116 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Velero备份恢复与业务连续性.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 节，确认固定版本、116 个文件的归档边界（控制器、API 类型、备份/恢复引擎、PodVolume、仓库/上传器、节点代理、对象存储、部分设计文档）与核心对象关系：`Backup`、`Restore`、`Schedule`、`BackupStorageLocation`、`VolumeSnapshotLocation`、`BackupRepository`、`PodVolumeBackup`、`PodVolumeRestore`、`DataUpload`、`DataDownload`、`DeleteBackupRequest`、`DownloadRequest`。
2. 读第 3 节并对照 [拆解注释/02-控制器状态机与调度同步注释.md](拆解注释/02-控制器状态机与调度同步注释.md)，核对 `New → Queued → ReadyToStart → InProgress → WaitingForPluginOperations(PartiallyFailed) → Finalizing(PartiallyFailed) → Completed/PartiallyFailed` 的阶段推进、`concurrent-backups` 与命名空间冲突、默认 `TTL=720h`、BSL/VSL 校验与 `Schedule` 的不追赶语义。
3. 读第 4、5 节并对照 [拆解注释/01-备份采集与ItemBlock注释.md](拆解注释/01-备份采集与ItemBlock注释.md)，区分旧/新过滤参数、ResourcePolicy 细粒度过滤、`velero.io/exclude-from-backup=true`、ItemBlock 合并/递归附加项、BIA 异步操作、`FinalizeBackup()` 的 tarball 重写与镜像外 CRD 补备。
4. 读第 6、7 节并对照 [拆解注释/04-卷备份恢复与仓库数据搬运注释.md](拆解注释/04-卷备份恢复与仓库数据搬运注释.md) 与 [拆解注释/05-删除GC对象存储与信任重建动作注释.md](拆解注释/05-删除GC对象存储与信任重建动作注释.md)，核对 PVB/PVR 条件、`node-agent` 只检查 DaemonSet 存在、Kopia/`velero-block` 上传器、`velero-repo-credentials` 默认口令 `static-passw0rd`、仓库初始化/维护、对象存储写入顺序与失败回滚。
5. 读第 8、9 节，核对过期备份的 `velero.io/gc-failure` 标签、`DeleteBackupRequest` 的 24 小时清理、快照/搬移数据/对象存储/引用 Restore 的删除顺序，以及 `Schedule` 的 `skipImmediately`、重叠跳过与错过运行不补跑。
6. 读第 10～12 节并对照 [拆解注释/03-恢复执行与既有资源策略注释.md](拆解注释/03-恢复执行与既有资源策略注释.md)，核对恢复仅允许 `Completed`/`PartiallyFailed` 来源、拒绝已移除的 Restic 备份、`nonRestorableResources`、CRD 先行与资源优先级、既有资源 `none/update/未设置` 三种行为、已存在卷不恢复数据、ServiceAccount 合并、ServiceAccount token/Secret/RBAC subjects/Service ClusterIP 与 NodePort 清理。
7. 读第 13、14 节与 [检测映射.md](检测映射.md)，把 Kubernetes 审计/CRD 字段/对象存储对象/仓库与节点代理/日志与指标对应起来；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、随仓库设计文档与许可文件按固定版本取得并保留原始字节，116 个文件、1,702,117 字节，SHA-256 清单已逐项复算。所有对象、分支、字段、默认值与行号描述来自静态阅读；五篇注释的代码块为原文逐行节选，未改动代码字符。
- **未执行**：未安装、编译或启动 Velero、Go 工具链、Kubernetes 控制面、etcd、Kopia、MinIO/S3 对象存储、CSI 驱动、节点代理或容器；未执行 `velero` CLI、备份、恢复、同步、仓库维护、GC、删除、对象上传/下载、仓库解锁或任何插件；未运行检测规则、审计查询或隔离验证步骤。
- **未实测**：队列并发与命名空间冲突判定、ItemBlock worker 行为、Hook 超时与失败模式、异步 BIA/Finalize 重写与对象存储上传失败恢复、PVB/PVR 与节点代理时序、Kopia/`velero-block` 上传与仓库加密、仓库维护 Job、对象存储最终一致性与中间态、跨集群 BackupSync 与孤立 PVB 清理、GC 标签重试、DeleteItemAction 失败阻断、Schedule 不追赶、恢复 CRD 刷新与命名空间映射、既有资源策略补丁、SA/Secret/Service/RBAC 重建效果、CSI/PV 动态重建、in-place restore 前置检查、默认 ResourceModifier 与 Restic 拒绝路径均未在运行环境验证。文中标注“方向”“示意”“静态”的规则、查询与验证设计不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [velero-io/velero](https://github.com/velero-io/velero) | 标签 `v1.19.0`，提交 `037f46918b63b9d4141e4051a22380802c2d615a` | Apache-2.0（根目录 `LICENSE` 随附） | [上游原文（116 个文件）](上游原文/Velero-v1.19.0/LICENSE) |
| 本库补写的机制文、五篇注释、索引与检测映射 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头与 `LICENSE` 保留原样。取得日期为 2026-12-21。

## 相邻目录

- 上级：[事件响应](../README.md)
- 同板块：[审计日志](../../审计日志/README.md)、[日志分析](../../日志分析/README.md)、[Sigma 规则](../../Sigma规则/README.md)、[YARA 文件规则](../../YARA文件规则/README.md)、[Suricata 流量检测](../../Suricata流量检测/README.md)、[威胁狩猎](../../威胁狩猎/README.md)
- 相关专题：[Kubernetes 攻击面](../../../云与容器/容器与云原生/Kubernetes攻击面/README.md)、[Kubernetes 安全基线](../../../云与容器/Kubernetes安全基线/README.md)、[应用安全工程](../../../安全开发/应用安全工程/README.md)、[漏洞与依赖管理/修复管理](../../../安全开发/漏洞与依赖管理/修复管理/README.md)
- 来源登记：[Velero 备份恢复与业务连续性](../../../参考资料/来源说明/红队与对抗/Velero备份恢复与业务连续性.md)

## 出处

- 上游仓库：<https://github.com/velero-io/velero>，标签 `v1.19.0`，提交 `037f46918b63b9d4141e4051a22380802c2d615a`，取得日期 2026-12-21，许可 Apache-2.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
