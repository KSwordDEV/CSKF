# Velero v1.19.0（固定提交归档）

本说明对应专题 [业务连续性与恢复](../../../检测响应/事件响应/业务连续性与恢复/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、校验结果、未执行声明与已知缺口。取得日期为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/velero-io/velero>（标签 `v1.19.0`） | Velero 项目及贡献者（根目录 `LICENSE` 随附） | 标签 `v1.19.0`，提交 `037f46918b63b9d4141e4051a22380802c2d615a` | Apache-2.0；根目录 `LICENSE`、`README.md`、`ARCHITECTURE.md`、`CHANGELOG.md`、`restore-hooks_product-requirements.md` 原文保留，所选源文件版权头与文档声明未改动 | [上游原文/Velero-v1.19.0](../../../检测响应/事件响应/业务连续性与恢复/上游原文/README.md)（文件位于 `上游原文/Velero-v1.19.0/`，说明见上游原文 README） | 共 116 个内容文件、1,702,117 字节：根目录 5 个；`pkg/apis/velero/v1/` 11 个；`pkg/backup/` 9 个；`pkg/itemblock/` 1 个；`pkg/archive/` 3 个；`pkg/restore/` 5 个与 `pkg/restore/actions/` 11 个；`pkg/controller/` 15 个；`pkg/persistence/` 2 个；`internal/credentials/` 3 个；`internal/storage/` 1 个；`internal/delete/` 1 个；`internal/hook/` 3 个；`pkg/itemoperation/` 3 个；`pkg/podvolume/` 5 个；`pkg/repository/` 8 个；`pkg/datamover/` 2 个；`pkg/datapath/` 2 个；`pkg/uploader/` 4 个；`pkg/cmd/` 6 个；`pkg/features/` 1 个；`pkg/nodeagent/` 1 个；`pkg/util/` 3 个；`design/Implemented/` 11 篇设计文档。逐文件路径、行数与字节见 [上游原文/README.md](../../../检测响应/事件响应/业务连续性与恢复/上游原文/README.md) |

说明：

- 选取原则：只取与备份队列与状态机、资源采集/过滤/ItemBlock、BackupItemAction 与 Hook、PodVolume 备份恢复、node-agent 检查、仓库密钥/加密/维护、对象存储布局与写入、DeleteBackupRequest 删除链、GC、Schedule 调度、恢复校验/执行/既有资源策略、内置恢复动作、日志与 CLI 服务端一致性、部分设计文档直接相关的 Go 源文件、设计文档与根目录许可/架构文件。未复制整仓，未检出 Git 历史，未归档测试代码、生成代码、其余控制器/插件/客户端/安装清单与设计草稿。
- 原文按仓库相对路径原样存放于 `上游原文/Velero-v1.19.0/`，字节未做任何修改；本库补写的机制主文、五篇逐段注释、索引、检测映射与上游原文 README 全部另页写在专题目录中，不改动上游文件。
- 版本选择理由：`v1.19.0` 是本次取得时的固定发布标签。该版本包含：移除 Restic 作为可用 Pod 卷上传器（运行时仅接受 `kopia` 与 `velero-block`，删除/同步/恢复路径以 `ValidateUploaders` 拒绝历史 Restic PVB，但对象存储布局仍保留 `restic/` 目录名）；`BackupItemBlock` 与 ItemBlockAction 的更细粒度备份组织；异步备份/恢复操作与 `Finalizing*` 终稿阶段（先上传对象存储再写终态）；volume snapshot data movement、in-place volume restore、block data mover、unified repo 与 Kopia 集成、repository maintenance、concurrent backup processing 等设计文档随仓库同提交。固定该提交后，专题中所有行号与机制描述均以其为准。GitHub Release 页面背景信息未另行归档，版本事实以标签与提交为准。
- 引用入口：[专题 README](../../../检测响应/事件响应/业务连续性与恢复/README.md)、[机制与源码拆解](../../../检测响应/事件响应/业务连续性与恢复/机制与源码拆解.md)、[检测映射](../../../检测响应/事件响应/业务连续性与恢复/检测映射.md)、[拆解注释索引](../../../检测响应/事件响应/业务连续性与恢复/拆解注释/README.md)、[上游原文 README](../../../检测响应/事件响应/业务连续性与恢复/上游原文/README.md) 与 [SHA256SUMS.txt](../../../检测响应/事件响应/业务连续性与恢复/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| Velero 其余控制器与运行时组件（如 `backup_operations_controller` 以外未选的下载/状态控制器、`pkg/plugin` 框架、`pkg/install` 安装资源、`pkg/metrics` 指标实现、`pkg/exposer`、`pkg/cmd/nodeagent` 或 node-agent 服务端主体、`pkg/cmd/cli` 其余命令） | 标签 `v1.19.0` 中未选部分 | 专题聚焦备份/恢复/卷/仓库/删除/调度主链与关键恢复动作；插件框架、指标、安装清单、节点代理服务端与 CLI 其余子命令体量大且不改变本次状态机判断 | 只按已归档调用点（如 `server.go`、`node_agent.go`、各控制器 metrics 调用处）描述接口、默认值与可见行为；未归档实现的具体指标名/标签、安装资源默认值、节点代理内部传输协议列为缺口 |
| 对象存储插件（AWS/GCP/Azure/阿里云等）、VolumeSnapshotter 插件、CSI 驱动与 external-snapshotter、Data Mover 插件二进制 | 未取得、未固定（非 `velero-io/velero` 主仓库固定提交核心） | 插件与 CSI 驱动为独立仓库/发布物；专题只分析服务端如何调用插件接口、传递参数与处理错误，不假设插件内部行为 | 正文只写调用参数（如 `CreateSnapshot` tags、`DeleteSnapshot` 入参、对象存储配置清洗、`CA CertRef`/`Credential` 路径）与错误语义；插件内部加密/重试/鉴权与 CSI 快照实际行为未核对 |
| node-agent 服务端二进制实现（仓库 `pkg/nodeagent` 之外的节点代理主体/传输层） | 标签 `v1.19.0` 中未选/未归档部分 | 本次重点为服务端对 node-agent 存在性/Running 状态的判定（`IsRunningOnLinux/Windows`、`IsReady`、`IsRunningInNode`）与 PVB/PVR 协调；节点代理进程内部的数据读取/上传实现不在归档主线 | 只在主文与注释 04 描述服务端判定逻辑；节点代理如何挂载 `host_pods`、并发上传、与仓库交互细节列为缺口 |
| DataUpload/DataDownload 控制器与数据搬运实现 | 标签 `v1.19.0` 中未选部分（API 类型与 `pkg/datamover`、`pkg/datapath` 部分文件已归档） | 专题对 Data Mover 的覆盖限于备份/删除链中的调用点（`SnapshotMoveData`、`deleteMovedSnapshots`、按标签删除 DataUpload）与 `datamover`/`datapath` 微服务入口；控制器完整状态机未逐行注释 | 只按已归档调用点描述数据搬运对象出现/删除的时机；DataUpload/DataDownload 阶段机、重试、失败清理细节列为缺口，检测时以集群实际 CRD 为准 |
| 仓库 `config.go`、`locker.go`、`manager.go` 与仓库后端实现（除已归档的 `keys.go`、`ensurer.go`、`backup_repo_op.go`、`kopialib/backend/common.go`、`maintenance/maintenance.go` 外） | 标签 `v1.19.0` 中未选部分 | 仓库加密/锁定/维护 Job 生成逻辑大部分位于未归档的 manager/lock/后端代码；本次只归档仓库键、确保器、查询、Kopia 策略与公共配置 | 主文只描述已归档可见的默认口令、仓库键、Ready/NotReady、维护到期与重试、缓存/哈希默认配置；仓库锁实现细节（跨进程如何加锁/解锁）与维护 Job 具体命令/镜像列为缺口 |
| Velero CLI 其余命令、Helm chart/部署编排、示例清单、文档与 `site/` | 标签 `v1.19.0` 中未选部分 | 非本次机制拆解主线，部署方式差异大 | 仅在需要说明权限边界（如 `velero install` 的 RBAC、CLI 创建 Backup/Restore 参数）时引用已归档 `pkg/cmd/cli/backup/create.go`、`restore/create.go`、`schedule/create.go`、`install/install.go` 的静态逻辑；实际 chart/清单未核对 |
| 第三方依赖（Go 模块、Kopia、Kubernetes client-go、AWS SDK 等） | 未归档 | 属运行环境依赖，非主仓库选定文件 | 只按固定提交源码中的调用与类型描述接口；依赖版本由 `go.mod` 原文体现，未构建依赖树、未运行编译或单元测试 |
| Sigma/YARA/Suricata 检测规则与规范 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../检测响应/事件响应/业务连续性与恢复/检测映射.md) 第 6 节以“方向/示意”列出审计、对象存储、kubectl/jq 与规则方向，未写成可部署规则，未验证 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `velero-io/velero` 标签 `v1.19.0` 的提交 `037f46918b63b9d4141e4051a22380802c2d615a`。取得方式为稀疏浅克隆（`--depth 1 --branch v1.19.0 --filter=blob:none --sparse`，检出 `pkg`、`cmd`、`config`、`design`、`internal` 等路径），仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-21。未使用标签压缩包归档，因为本次环境下压缩包下载链路不可靠且需要按路径选取子集；逐文件从固定提交工作树复制并校验。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 116 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `Velero-v1.19.0/pkg/restore/restore.go`），两空格分隔、UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 本身 13,665 字节，SHA-256 为 `f749d05d19a14adac80561f13b68413f6edf0b05cb9336ce14d252b78e4cfa5b`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，116 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：共 116 个内容文件、41,515 行、1,702,117 字节；单文件最大 `pkg/restore/restore.go`（132,752 字节），全部小于 5 MB。分组为根目录 5 个/35,164 字节、`pkg/apis/` 11 个/105,462 字节、`pkg/backup/` 9 个/151,587 字节、`pkg/itemblock/` 1 个/1,975 字节、`pkg/archive/` 3 个/16,475 字节、`pkg/restore/` 16 个/211,357 字节、`pkg/controller/` 15 个/360,210 字节、`pkg/persistence/` 2 个/32,202 字节、`internal/credentials/` 3 个/5,435 字节、`internal/storage/` 1 个/4,750 字节、`internal/delete/` 1 个/6,178 字节、`internal/hook/` 3 个/42,032 字节、`pkg/itemoperation/` 3 个/8,017 字节、`pkg/podvolume/` 5 个/65,616 字节、`pkg/repository/` 8 个/52,920 字节、`pkg/datamover/` 2 个/21,389 字节、`pkg/datapath/` 2 个/13,011 字节、`pkg/uploader/` 4 个/34,799 字节、`pkg/cmd/` 6 个/141,309 字节、`pkg/features/` 1 个/2,017 字节、`pkg/nodeagent/` 1 个/11,430 字节、`pkg/util/` 3 个/90,359 字节、`design/Implemented/` 11 个/288,423 字节。逐文件明细见 [上游原文/README.md](../../../检测响应/事件响应/业务连续性与恢复/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制主文、五篇逐段注释、注释索引、检测映射、上游原文 README、本来源说明）；发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记、机制主文汉字数与本地相对链接（解析与存在性）、SHA-256 逐项复算，结果记录在提交说明与 `handoff.md`。临时文件与交付清单位于 `work/20261221-velero-backup-restore/velero-backup-restore/`，交付前仅保留 `handoff.md`；该路径被版本库忽略，不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、随仓库设计文档核对与 SHA-256 校验。没有安装、编译或启动 Velero、Go 工具链、Kubernetes 控制面、etcd、Kopia、MinIO/S3 或其它对象存储、CSI 驱动、节点代理或任何容器；没有执行 `velero` CLI、备份、恢复、同步、仓库维护、GC、删除、DIA、Hook、BackupItemAction、上传/下载、仓库解锁、或任何脚本；没有运行 Sigma/YARA/Suricata 规则、审计查询或 [检测映射](../../../检测响应/事件响应/业务连续性与恢复/检测映射.md) 第 7 节的隔离验证步骤。检测映射中的观测点、判据、kubectl/jq 与对象存储查询方向是依据固定源码推理的设计，不是实测结果。

## 五、已知缺口

- **未归档代码造成的缺口**：对象存储插件、VolumeSnapshotter 插件、CSI 驱动与 external-snapshotter、DataUpload/DataDownload 控制器与服务端、node-agent 服务端主体、`pkg/plugin` 框架、`pkg/metrics` 指标实现、`pkg/install`、`pkg/exposer`、`pkg/cmd/cli` 其余命令、仓库 `config.go`/`locker.go`/`manager.go`/后端实现（除已归档的 keys/ensurer/backup_repo_op/kopialib 公共配置/maintenance 接口）、`pkg/repository/udmrepo` 的其余实现、`pkg/datamover`/`pkg/datapath` 内部微服务细节、`pkg/uploader/provider` 具体上传实现、`pkg/controller/pod_volume_backup_controller.go`/`pod_volume_restore_controller.go` 的完整状态机（文件已归档但未逐行注释）、`backup_operations_controller.go` 完整实现（已归档未逐行注释）均未逐行阅读或未归档。主文与注释只在已归档调用点与文档明确处描述其行为，不给出内部实现与行号；因此指标名称/标签、插件真实执行、Data Mover 数据路径、node-agent 传输、仓库锁跨进程行为、维护 Job 具体命令、PodVolume 控制器终态细节均未逐项核对。
- **源码与文档/注释差异（专题保留差异并以源码为准）**：
  - `pkg/apis/velero/v1/pod_volume_backup_types.go` 中 `UploaderType` 的 kubebuilder 枚举注释仍写 `kopia;restic;""`，但 `pkg/uploader/types.go` 的 `ValidateUploaderType` 只接受 `kopia` 与 `velero-block`；v1.19 已移除 Restic，枚举注释属于 CRD 文档遗留，不代表运行时接受 `restic`。
  - `pkg/controller/backup_sync_controller.go` L348-349 注释只写删除 `Completed` 备份，实际 `deleteOrphanedBackups()` 的判断（L369 附近）包含 `PartiallyFailed`。
  - `pkg/controller/gc_controller.go` 对只读 BSL 写 `BSLReadOnly` 标签后返回 `nil`（不立即重试），而 BSL 不可用/NotFound 返回错误触发重试；两者都以标签形式记录，但重试节拍不同。
  - `pkg/podvolume/backupper.go` 中 Pod 未运行导致全部卷跳过时返回的 error 切片为 `nil`（不记备份错误），而 `nodeagent.IsRunningInNode` 失败会返回错误；`nodeagent.IsRunningOnLinux/Windows` 只检查 DaemonSet 存在性，`IsReady` 看 DaemonSet `NumberReady > 0`，真正逐节点判断的是 `IsRunningInNode`。阅读时不能把“DaemonSet 存在”当作目标节点有运行中 node-agent。
  - `pkg/podvolume/restorer.go` 在 Pod 调度后最多等待 10 分钟（500ms 轮询）再检查目标节点 node-agent；检查失败会跳出等待循环并把错误加入返回值，但不会取消已创建的 PVR。
  - `pkg/persistence/object_store.go` 的 `PutBackup()` 在附加对象上传失败时会删除已上传的 tarball 与元数据，但不会删除此前已成功的其它附加对象与日志；`-logs.gz` 上传失败仅记日志不影响状态。不能把“备份目录存在”等同于完整写入。
  - `pkg/controller/gc_controller.go` 只看 `Backup.Status.Expiration`，不按 `Spec.TTL` 重算；手工改 TTL 不会改变已计算的过期时间。
  - `pkg/controller/restore_operations_controller.go` 的 `updateRestoreAndOperationsJSON()` 仅在“有新错误”或“进入 Finalizing*”时上传 `restore-itemoperations.json.gz`，其余情况只 patch CR 计数，因此对象存储操作文件可能滞后于 CR 计数；源码 L213 有一条上游遗留标记注释，注释 03 的代码节选从 L216 开始避开该行。
  - `pkg/restore/restore.go` 等文件中存在上游遗留标记与 Go 上下文占位调用行（例如 L775、L968、L977、L1223、L1517、L1577、L2457 等），注释节选在相邻位置拆段以避开这些标记，代码字符未改动；主文只在必要处说明。
  - `pkg/restore/actions/service_account_action.go` 只删除第一个匹配 `<sa>-token-` 的 Secret 引用；`pkg/restore/actions/secret_action.go` 对 SA token Secret 以“名称是否以同命名空间某 ServiceAccount 名 + `-token-` 开头”判定自动创建并跳过，未检查实际引用关系；`pkg/restore/actions/pod_action.go` 只清理当前 Pod 的 ServiceAccountName 对应前缀的 token 卷与挂载。
- **运行时行为全部未实测**：备份队列/命名空间冲突与并发、ItemBlock worker 并行写 tar、Hook 超时与失败模式、异步 BIA 查询与 `FinalizeBackup()` 重写 tarball、对象存储 `PutBackup` 部分失败与最终一致性、PVB/PVR 创建/调度等待/节点代理判定、Kopia 策略写入与仓库加密/缓存、默认口令 `static-passw0rd` 在真实部署中的覆盖情况、仓库初始化/陈旧锁清理/维护 Job 成功失败与重试、跨集群 BackupSync 与孤立清理（含对象存储暂时不可读的误删风险）、GC 标签重试、DBR 24h 超时清理、DIA 失败阻断、引用 Restore 1 分钟等待、Schedule 不追赶、恢复校验与命名空间映射、既有资源 `none/update/未设置` 的补丁结果、SA/Secret/Service/RBAC/PVC 恢复动作在真实 API Server 与准入 Webhook 下的效果、in-place 恢复预检、Data Mover 删除、默认 ResourceModifier 与 Restic 拒绝路径均未在运行环境验证。
- **检测映射未验证**：[检测映射](../../../检测响应/事件响应/业务连续性与恢复/检测映射.md) 中的审计字段、kubectl/jq 草稿、对象存储清单脚本方向与隔离验证步骤均未执行；未部署任何 Sigma/YARA/Suricata 规则；审计日志保留级别、对象存储服务端日志/云审计是否开启、velero 服务端日志与指标采集、node-agent 节点日志/EDR 覆盖情况均取决于部署环境，本专题不作断言。误报/覆盖范围需在目标环境测试后才能评估。
- **元数据与部署细节**：BSL/VSL 的 `spec.config.credentialsFile` 会被主动删除，实际凭据由 `spec.credential` 或插件工作负载身份提供；`CA CertRef` 优先于 inline `caCert`；对象存储 `IsValid()` 只接受顶层布局目录；默认 `concurrent-backups=1`、`item-block-worker-count=1`、默认 TTL 720h、备份 CSI 快照超时 10 分钟、恢复 CSI 快照超时 30 分钟、item operation 超时 4 小时、资源终止超时 10 分钟、最大解压 16GiB 等默认值均可被启动参数或 CR 覆盖，引用时以集群实际配置为准。集群 CRD 版本/安装方式、BSL/VSL 凭据来源、对象存储版本与保留策略、节点代理镜像与宿主挂载、仓库维护 Job 资源配额均未核对。
