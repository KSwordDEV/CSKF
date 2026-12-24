# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、启动或执行 Velero、Go、Kubernetes、etcd、Kopia、MinIO/S3 兼容存储、CSI 驱动、节点代理或任何脚本，未执行备份、恢复、同步、维护、GC、删除或任何检测规则。代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `velero-io/velero`，标签 `v1.19.0`，提交 `037f46918b63b9d4141e4051a22380802c2d615a`，许可 Apache-2.0，取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-备份采集与ItemBlock注释.md](01-备份采集与ItemBlock注释.md) | `pkg/backup/backup.go`；`pkg/backup/item_collector.go`；`pkg/backup/item_backupper.go` | `backup.go` L272-345、L466-521、L641-693、L714-726、L1110-1151、L1248-1290；`item_collector.go` L250-284、L361-436、L486-591；`item_backupper.go` L92-188、L190-369、L452-532、L610-640、L654-681 | 备份准备与版本/格式、命名空间与资源过滤、ItemBlock 并行、关联项与 CRD 补备、BIA 与附加项、卷快照选择、异步操作、`FinalizeBackup()` 重写 tarball |
| 02 | [02-控制器状态机与调度同步注释.md](02-控制器状态机与调度同步注释.md) | `pkg/controller/backup_controller.go`；`pkg/controller/backup_queue_controller.go`；`pkg/controller/backup_finalizer_controller.go`；`pkg/controller/backup_sync_controller.go`；`pkg/controller/schedule_controller.go` | `backup_controller.go` L73-85、L412-441、L781-808、L820-875、L920-996；`backup_queue_controller.go` L239-327；`backup_finalizer_controller.go` L239-306；`backup_sync_controller.go` L168-224、L239-278、L367-376；`schedule_controller.go` L267-310 | 自动排除中间资源、TTL/超时默认值与过期时间、VSL 选择与凭据注入、终态判定、队列位置与命名空间冲突、终稿先上传后写终态、跨集群同步与孤立清理、Cron 到点触发与不追赶 |
| 03 | [03-恢复执行与既有资源策略注释.md](03-恢复执行与既有资源策略注释.md) | `pkg/controller/restore_controller.go`；`pkg/restore/restore.go`；`pkg/controller/restore_finalizer_controller.go`；`pkg/controller/restore_operations_controller.go`；`pkg/restore/actions/pvc_action.go` | `restore_controller.go` L319-434、L592-624、L635-677；`restore.go` L1396-1472、L1524-1568、L1661-1711、L1837-1906、L1930-2067、L2514-2570；`restore_finalizer_controller.go` L195-231、L255-268；`restore_operations_controller.go` L127-197、L216-253；`pvc_action.go` L75-137 | 恢复校验、资源过滤、命名空间确保与镜像 Pod/已完成对象跳过、PV 决策、内置动作与附加项、既有资源 `none/update/未设置`、元数据重置、PVCAction、异步操作进度与最终阶段 |
| 04 | [04-卷备份恢复与仓库数据搬运注释.md](04-卷备份恢复与仓库数据搬运注释.md) | `pkg/podvolume/backupper.go`；`pkg/podvolume/restorer.go`；`pkg/podvolume/util.go`；`pkg/repository/keys/keys.go`；`pkg/repository/ensurer.go`；`pkg/repository/backup_repo_op.go`；`pkg/controller/backup_repository_controller.go`；`pkg/uploader/types.go`；`pkg/uploader/kopia/snapshot.go` | `backupper.go` L234-250、L261-390；`restorer.go` L128-176、L186-270；`util.go` L222-246；`keys.go` L32-37、L44-59；`ensurer.go` L56-95；`backup_repo_op.go` L52-92；`backup_repository_controller.go` L252-305、L470-531、L549-566；`types.go` L24-50；`snapshot.go` L87-156 | PVB 创建条件与仓库锁、节点代理、PVR 预检与等待调度、上传器类型校验、默认仓库 Secret/口令与 `RepoKeySelector`、仓库 `BackupRepository` 创建/就绪、Kopia 密码与策略、维护到期与最近维护记录 |
| 05 | [05-删除GC对象存储与信任重建动作注释.md](05-删除GC对象存储与信任重建动作注释.md) | `pkg/controller/gc_controller.go`；`pkg/controller/backup_deletion_controller.go`；`pkg/persistence/object_store_layout.go`；`pkg/persistence/object_store.go`；`pkg/restore/actions/*` | `gc_controller.go` L43-50、L127-179、L193-209；`backup_deletion_controller.go` L162-210、L218-242、L268-305、L307-384、L436-455；`object_store_layout.go` L32-50、L72-114、L116-138；`object_store.go` L160-202、L226-249、L275-318；`pod_action.go` L46-80；`service_account_action.go` L46-79；`secret_action.go` L57-107；`service_action.go` L51-80、L145-217；`rolebinding_action.go` L44-67；`clusterrolebinding_action.go` L44-67；`pvc_action.go` L95-137 | GC 失败标签与过期判定、DBR 前置保护/删除顺序/快照与对象存储、对象存储顶层目录与文件命名、`PutBackup()` 失败清理与凭据文件防护、Pod 清理节点/令牌卷、SA 与 Secret token 处理、Service ClusterIP/NodePort、RBAC subjects 命名空间重映射、PVC 绑定信息与 PV 附加项 |

说明：

- 每篇注释的“覆盖行范围”列出该篇实际用代码块节选并解释的原文行段，可能不连续；正文中以文字引用的其它行号（例如 `backup.go` 的 `BackupItemBlock` 结构、`restore_controller.go` 的 `nonRestorableResources` 列表、`podvolume/restorer.go` 的 PVR 构造、`restore_finalizer_controller.go` 的 `finalizerContext.execute()`、`restore/actions/change_storageclass_action.go` 等）未单独形成代码块，均已在对应注释或主文中标注来源与边界。
- 代码块为节选，原文以 [`../上游原文/Velero-v1.19.0/`](../上游原文/Velero-v1.19.0/LICENSE) 下同名文件为准。行号按固定提交原文件的 1-based 行号。
- 为避开上游文件中的遗留标记与 Go 的上下文占位调用（原文中的相关行），个别相邻语句拆成多段节选，例如 `item_backupper.go` 的 `takePVSnapshot()`、`restore.go` 的 PV 分支、`repository/keys/keys.go` 的 `EnsureCommonRepositoryKey()`；注释未改动任何代码字符，需要完整上下文时请直接查阅原文。
- 未归档文件（CSI 驱动、对象存储插件、VolumeSnapshotter 插件、DataUpload/DataDownload 控制器、node-agent 服务端主体、`pkg/exposer` 等）在相关注释的“未覆盖范围”与主文第 14 章逐条列出，本索引不重复。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（研究对象、版本与归档范围）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（架构与资源模型）：对应注释 01 的 `BackupWithResolvers()`/`Request`、注释 02 的控制器与阶段、注释 03 的 `Restore`/`RestoreStatus`、注释 04 的 PVR/PVB/BackupRepository、注释 05 的 `DeleteBackupRequest` 与对象存储布局。
- 第 3 章（备份队列与状态机）：对应注释 02 第 1～3 节。
- 第 4、5 章（备份采集、过滤、ItemBlock、Hook、异步与终稿）：对应注释 01 全篇与注释 02 第 4 节。
- 第 6 章（卷备份与数据搬运）：对应注释 04 全篇。
- 第 7 章（对象存储布局、原子性与同步）：对应注释 02 第 4、5 节与注释 05 第 3 节。
- 第 8、9 章（TTL/GC/删除链、Schedule 调度）：对应注释 05 第 1、2 节与注释 02 第 5 节。
- 第 10～12 章（恢复校验、恢复执行、身份与信任重建）：对应注释 03 全篇与注释 05 第 4 节。
- 第 13 章（失败条件与排查）：对应各篇“静态观察与未覆盖说明”与注释 05 的删除/对象存储分支。
- 第 14 章（证据边界与未验证事项）：对应各篇末尾“未覆盖范围/复验方法”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 116 个内容文件，路径形如 `Velero-v1.19.0/pkg/restore/restore.go`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身。
2. 需要与上游仓库比对时，使用固定提交 `037f46918b63b9d4141e4051a22380802c2d615a`（标签 `v1.19.0`）核对 `velero-io/velero`，按文中相对路径与行号定位；`上游原文/Velero-v1.19.0/<路径>` 应与该提交同路径文件逐字节一致。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、对象存储状态、仓库加密与维护、节点代理执行、恢复补丁、检测查询与隔离验证均未在运行环境验证；各篇末尾的“未覆盖范围/静态观察”与主文第 13、14 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-备份采集与ItemBlock注释.md](01-备份采集与ItemBlock注释.md)
- [02-控制器状态机与调度同步注释.md](02-控制器状态机与调度同步注释.md)
- [03-恢复执行与既有资源策略注释.md](03-恢复执行与既有资源策略注释.md)
- [04-卷备份恢复与仓库数据搬运注释.md](04-卷备份恢复与仓库数据搬运注释.md)
- [05-删除GC对象存储与信任重建动作注释.md](05-删除GC对象存储与信任重建动作注释.md)

<!-- kb-navigation:end -->
