# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、启动或执行 OpenTofu、Terraform、Go 工具链、Provider、任何后端、加密工具或脚本，未执行 `init`、`plan`、`apply`、`providers lock`、`state mv`、`force-unlock` 或任何检测规则。代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `opentofu/opentofu`，标签 `v1.13.12`，提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e`，许可 MPL-2.0，取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-配置加载与依赖锁定注释.md](01-配置加载与依赖锁定注释.md) | `internal/configs/config.go`；`internal/configs/config_build.go`；`internal/configs/module.go`；`internal/configs/named_values.go`；`internal/configs/backend.go`；`internal/configs/provider_requirements.go`；`internal/configs/moved.go`；`internal/configs/removed.go`；`internal/depsfile/locks.go`；`internal/depsfile/locks_file.go`；`internal/getproviders/hash.go`；`internal/providercache/installer.go`；`internal/command/init.go`；`internal/command/providers_lock.go` | `config.go` L33-91、L233-297；`config_build.go` L238-335；`module.go` L25-92、L204-303；`named_values.go` L32-72、L74-129；`backend.go` L23-118；`provider_requirements.go` L21-253；`moved.go` L13-94；`removed.go` L17-123；`locks.go` L182-226、L386-428；`locks_file.go` L40-180、L252-334、L419-470；`hash.go` L38-104、L311-443；`installer.go` L190-267、L461-522、L611-673、L675-788；`init.go` L557-700、L900-1051；`providers_lock.go` L75-162、L182-318、L330-410 | 配置树与子模块限制、变量/后端/`moved`/`removed`、锁文件格式与哈希、安装器复用与 GPG/来源哈希、`init` 只读锁语义、`providers lock` 跨平台补哈希 |
| 02 | [02-图构建刷新与计划注释.md](02-图构建刷新与计划注释.md) | `internal/tofu/graph_builder_plan.go`；`internal/tofu/graph_builder_apply.go`；`internal/tofu/context_plan.go`；`internal/tofu/node_resource_abstract_instance.go`；`internal/tofu/node_resource_plan_instance.go`；`internal/tofu/upgrade_resource_state.go` | `graph_builder_plan.go` L32-287；`graph_builder_apply.go` L26-226；`context_plan.go` L35-48、L50-112、L129-301、L372-414、L416-450、L452-507、L777-882、L884-1098；`node_resource_abstract_instance.go` L808-913、L976-1114、L1116-1230、L1232-1600；`node_resource_plan_instance.go` L246-379、L380-426、L435-536；`upgrade_resource_state.go` L53-103、L150-202 | 计划/应用图转换器顺序、PlanOpts 与模式校验、仅刷新/销毁计划、planWalk 与漂移、刷新与 Provider 计划校验、动作与替换决策、导入/生成配置、状态升级/移动 |
| 03 | [03-状态后端与状态锁注释.md](03-状态后端与状态锁注释.md) | `internal/states/state.go`；`internal/states/statefile/read.go`；`internal/states/statefile/version4.go`；`internal/states/statemgr/filesystem.go`；`internal/states/remote/state.go`；`internal/backend/local/backend.go`；`internal/backend/local/backend_local.go`；`internal/backend/local/backend_plan.go`；`internal/backend/local/backend_apply.go`；`internal/backend/remote-state/s3/backend.go`；`internal/backend/remote-state/s3/backend_state.go`；`internal/backend/remote-state/s3/client.go`；`internal/command/meta_backend.go`；`internal/command/meta_backend_migrate.go`；`internal/command/unlock.go`；`internal/command/state_mv.go` | `state.go` L18-55；`read.go` L53-206；`version4.go` L26-170、L394-555；`filesystem.go` L33-120、L196-280、L302-457；`remote/state.go` L155-330；`local/backend.go` L405-439；`backend_local.go` L74-148；`backend_plan.go` L27-253；`backend_apply.go` L54-307、L309-411；`s3/backend.go` L662-858；`s3/backend_state.go` L27-152；`s3/client.go` L75-117、L252-350、L501-611；`meta_backend.go` L321-402；`meta_backend_migrate.go` L59-152；`unlock.go` L50-141；`state_mv.go` L219-437 | v4 状态读写与 Provider 冲突、本地备份/序列号/`flock`/锁信息、远端状态与锁委托、local 运行/计划/应用/`errored.tfstate`、S3 配置/工作区/摘要重试/双锁、后端迁移、强制解锁、`state mv` 与依赖清理 |
| 04 | [04-Plan文件与状态加密注释.md](04-Plan文件与状态加密注释.md) | `internal/plans/plan.go`；`internal/plans/changes.go`；`internal/plans/planfile/reader.go`；`internal/plans/planfile/writer.go`；`internal/plans/planfile/tfplan.go`；`internal/plans/internal/planproto/planfile.proto`；`internal/encryption/encryption.go`；`internal/encryption/state.go`；`internal/encryption/plan.go`；`internal/encryption/config/config.go`；`internal/encryption/method/aesgcm/aesgcm.go`；`internal/encryption/keyprovider/pbkdf2/provider.go`；`internal/encryption/keyprovider/pbkdf2/config.go`；`internal/command/meta_encryption.go` | `plan.go` L42-195；`changes.go` L207-301、L320-397；`reader.go` L58-211、L284-320；`writer.go` L26-190；`tfplan.go` L26-101、L531-726；`planfile.proto` L16-120；`encryption.go` L20-93；`meta_encryption.go` L20-61；`config.go` L14-117；`aesgcm.go` L17-125；`pbkdf2/provider.go` L22-92；`pbkdf2/config.go` L41-164；`state.go` L18-91、L93-123；`plan.go` L17-63 | Plan/CanApply、变更编码与 Simplify、计划 ZIP 容器与 protobuf 字段、严格版本绑定、依赖锁读取、`TF_ENCRYPTION` 合并、加密配置模型、AES-GCM nonce/AAD、PBKDF2 校验、状态外层透传与 lineage/serial 校验、计划 `PK` 校验 |
| 05 | [05-应用导入重构与销毁注释.md](05-应用导入重构与销毁注释.md) | `internal/tofu/context_apply.go`；`internal/tofu/node_resource_apply_instance.go`；`internal/tofu/node_resource_destroy.go`；`internal/tofu/node_resource_abstract_instance.go`；`internal/tofu/context_import.go`；`internal/refactoring/remove_statement.go`；`internal/refactoring/move_execute.go` | `context_apply.go` L58-205、L286-411；`node_resource_apply_instance.go` L122-185、L277-448、L467-557；`node_resource_destroy.go` L153-292；`node_resource_abstract_instance.go` L2646-2741、L2743-2790、L2846-2914、L3120-3175；`context_import.go` L25-160、L423-482；`remove_statement.go` L17-148；`move_execute.go` L18-194 | Apply 主流程与变量合并、应用节点 re-plan 与一致性检查、taint 与 CBD 恢复、销毁节点、provisioner 执行与 WinRM 移除、失败状态保存、Import 目标与 `Context.Import`、`removed` 声明校验与 `ApplyMoves` 搬移 |

说明：

- 每篇注释的“覆盖行范围”列出该篇实际用代码块节选并解释的原文行段，可能不连续；正文中以文字引用的其它行号（例如 `config_build.go` 的 `BuildConfig` L34-69、`local/backend.go` 的状态/工作区方法、`statemgr/locker.go` 的锁重试、`meta_backend.go` 的后端选择/迁移分支、`encryption/keyprovider.go` 的提供者解析、`changes_sync.go` 的并发容器、`upgrade_resource_state.go` 的移动请求字段等）未单独形成代码块，均已在对应条目或主文中标注来源与边界。
- 代码块为节选，原文以 [`../上游原文/OpenTofu-v1.13.12/`](../上游原文/OpenTofu-v1.13.12/LICENSE) 下同名文件为准。行号按固定提交原文件的 1-based 行号。
- 为避开上游文件中的遗留标记注释与 Go 的上下文占位调用行，个别相邻语段拆成多个代码块或跳过若干行，例如 `configs/config.go`、`config_build.go`、`module.go`、`named_values.go`；`providercache/installer.go`；`tofu/context_plan.go`、`node_resource_abstract_instance.go`、`node_resource_plan_instance.go`、`upgrade_resource_state.go`；`encryption/state.go` 邻近注释、`statemgr/filesystem.go`；`backend/local/backend_local.go`、`backend_apply.go`；`command/meta_backend.go`、`meta_backend_migrate.go`、`state_mv.go`；`plans/plan.go`；`encryption/encryption.go`、`state.go`、`plan.go`；`tofu/context_apply.go`、`context_import.go`；`refactoring/move_execute.go` 等。注释未改动任何代码字符，需要完整上下文时请直接查阅原文。
- 未归档文件（其它后端、注册表/镜像客户端、外部密钥提供者、`internal/encryption/base.go`、CLI 视图/参数等）在相关注释的“未覆盖说明”与主文第 14 章逐条列出，本索引不重复。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（研究对象、版本与归档范围）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（配置加载）：对应注释 01 第 1～6 节；`moved`/`removed` 执行语义同时对应注释 05 第 5 节。
- 第 3 章（Provider 要求、lock 文件与安装校验）：对应注释 01 第 7～12 节。
- 第 4 章（依赖图构建与遍历）：对应注释 02 第 1 节。
- 第 5 章（Refresh 与 Plan）：对应注释 02 第 2～7 节与注释 03 第 7 节的状态升级/移动。
- 第 6 章（Plan 文件结构、序列化与完整性）：对应注释 04 第 1～3 节及注释 03 的保存计划/陈旧检查。
- 第 7 章（State 结构与版本）：对应注释 03 第 1 节、注释 02 第 7 节。
- 第 8 章（后端 local、S3 与远端状态）：对应注释 03 第 2～5 节。
- 第 9 章（State locking 与并发）：对应注释 03 第 2～6 节与 `statemgr/locker.go` 行号引用。
- 第 10 章（State 与 Plan 加密）：对应注释 04 第 4～5 节与 `meta_encryption.go`。
- 第 11 章（Apply 图执行与状态写回）：对应注释 05 第 1～4 节与注释 03 第 4 节的 `errored.tfstate`。
- 第 12 章（Import、moved/removed、state mv 与 Workspace）：对应注释 05 第 5 节、注释 03 第 7 节与注释 01 第 2/6 节。
- 第 13 章（失败模式、漂移与 plan/apply 不一致排查）：对应各篇“静态观察与未覆盖说明”与各代码块后的错误文本条目。
- 第 14 章（检测衔接、证据边界与未验证事项）：对应各篇末尾“静态观察与未覆盖说明”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `OpenTofu-v1.13.12/internal/tofu/context_plan.go`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身。
2. 需要与上游仓库比对时，使用固定提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e`（标签 `v1.13.12`）核对 `opentofu/opentofu`，按文中相对路径与行号定位；`上游原文/OpenTofu-v1.13.12/<路径>` 应与该提交同路径文件逐字节一致。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、状态与计划读写、后端锁与迁移、加密往返、应用/导入/重构执行、检测查询与隔离验证均未在运行环境验证；各篇末尾的“静态观察与未覆盖说明”与主文第 13、14 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-配置加载与依赖锁定注释.md](01-配置加载与依赖锁定注释.md)
- [02-图构建刷新与计划注释.md](02-图构建刷新与计划注释.md)
- [03-状态后端与状态锁注释.md](03-状态后端与状态锁注释.md)
- [04-Plan文件与状态加密注释.md](04-Plan文件与状态加密注释.md)
- [05-应用导入重构与销毁注释.md](05-应用导入重构与销毁注释.md)

<!-- kb-navigation:end -->
