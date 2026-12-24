# 状态与计划执行：OpenTofu v1.13.12 的配置加载、依赖锁定、计划、状态后端与加密

本专题以开源基础设施即代码工具 OpenTofu 的固定版本 **v1.13.12** 为样本，拆解一次基础设施变更从配置加载到落地执行所依赖的对象与文件：模块与变量如何解析、Provider 需求如何锁定并在安装时校验哈希、依赖图如何装配并区分计划与应用、刷新与计划如何决定动作和替换、保存计划里究竟写了什么、状态文件如何读写并在本地/S3 后端持久化、并发操作靠什么加锁、状态与计划加密如何包裹和校验、应用阶段如何处理 Provider 不一致与失败状态，以及 `import`/`moved`/`removed` 与 `state mv` 如何改变地址和状态。全部内容固定到 `opentofu/opentofu` 标签 `v1.13.12`（提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e`，许可 MPL-2.0），代码、随仓库设计与参考文档及许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装、启动或执行 OpenTofu、Terraform、Go 工具链、Provider、后端、CLI 或任何测试/部署脚本，未运行任何检测规则或隔离验证步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档范围、配置加载、Provider 要求与 lock 文件、依赖图、Refresh 与 Plan、Plan 文件、State 结构与版本、local/S3 与远程状态、State locking、状态与计划加密、Apply、Import/moved/removed/state mv、工作区/漂移/失败排查、检测衔接与证据边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-配置加载与依赖锁定注释.md](拆解注释/01-配置加载与依赖锁定注释.md) | `configs`、`depsfile`、`getproviders/hash.go`、`providercache/installer.go`、`init.go`、`providers_lock.go`：配置树、变量/后端/`moved`/`removed`、锁文件格式、哈希与安装校验、`init`/`providers lock` 写锁 |
| [拆解注释/02-图构建刷新与计划注释.md](拆解注释/02-图构建刷新与计划注释.md) | `graph_builder_plan.go`、`graph_builder_apply.go`、`context_plan.go`、`node_resource_abstract_instance.go`、`node_resource_plan_instance.go`、`upgrade_resource_state.go`：转换器顺序、模式校验、刷新/漂移、动作与替换、导入/生成配置、状态升级/移动 |
| [拆解注释/03-状态后端与状态锁注释.md](拆解注释/03-状态后端与状态锁注释.md) | `states`、`statefile`、`statemgr/filesystem.go`、`remote/state.go`、`local` 后端、`s3` 后端与客户端、`meta_backend.go`、`meta_backend_migrate.go`、`unlock.go`、`state_mv.go`：v4 状态读写、本地备份/锁、S3 条件写锁、迁移/解锁/搬移 |
| [拆解注释/04-Plan文件与状态加密注释.md](拆解注释/04-Plan文件与状态加密注释.md) | `plans`、`planfile`、`planproto`、`encryption`、`meta_encryption.go`：计划结构、ZIP/protobuf 格式与版本绑定、加密配置、密钥提供者、AES-GCM/PBKDF2、状态/计划解密校验 |
| [拆解注释/05-应用导入重构与销毁注释.md](拆解注释/05-应用导入重构与销毁注释.md) | `context_apply.go`、`node_resource_apply_instance.go`、`node_resource_destroy.go`、`node_resource_abstract_instance.go`、`context_import.go`、`refactoring/move_execute.go`、`remove_statement.go`：应用变量合并、再次计划一致性、provisioner、失败状态保存、导入/销毁/moved/removed |
| [检测映射.md](检测映射.md) | OpenTofu 运营观测面（工作目录文件、状态/计划文件、机器可读 UI、JSON 计划输出、本地/S3 与锁、环境变量/日志）、文件/字段判据、9 条行为链、查询方向与盲区（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、27 组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/OpenTofu状态与计划执行.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1 节与 [上游原文/README.md](上游原文/README.md)，确认固定版本、90 个文件的归档边界（配置/依赖/安装、计划/加密、local 与 S3 后端、状态/锁、命令入口、tofu 执行图、重构与文档）与版本事实；随后浏览第 2 章，建立 `Config`、`Module`、`Variable`、`Backend`、`Moved`、`Removed` 的模型。
2. 读第 3 章并对照 [拆解注释/01-配置加载与依赖锁定注释.md](拆解注释/01-配置加载与依赖锁定注释.md)，核对 `.terraform.lock.hcl` 头部注释、`version` 权威性、`h1:`/`zh:`/旧式哈希、`VerifyDependencySelections` 的缺失/不匹配诊断、安装器哈希回写，以及 `-lockfile=readonly` 只读语义和 `tofu providers lock` 的跨平台补哈希流程。
3. 读第 4、5 章并对照 [拆解注释/02-图构建刷新与计划注释.md](拆解注释/02-图构建刷新与计划注释.md)，核对计划图与应用图转换器顺序、普通/销毁/仅刷新模式约束、销毁计划前的隐藏刷新、资源刷新与 `PlanResourceChange`、`ReplaceByRequest`/`ReplaceBecauseCannotUpdate` 与 CBD 动作顺序、导入与生成配置的落点。
4. 读第 6 章并对照 [拆解注释/04-Plan文件与状态加密注释.md](拆解注释/04-Plan文件与状态加密注释.md) 的前半部分，核对保存计划的 ZIP 条目、`tfplanFormatVersion=3`、严格版本字符串校验、后端配置必填、临时变量只保存名称、计划内嵌依赖锁与状态文件。
5. 读第 7、8、9 章并对照 [拆解注释/03-状态后端与状态锁注释.md](拆解注释/03-状态后端与状态锁注释.md)，核对 v4 状态的 `serial`/`lineage` 递增与加密透传、`terraform.tfstate`/`.backup`/`errored.tfstate`/工作区目录布局、`.terraform/terraform.tfstate` 后端配置哈希与迁移触发、S3 `workspace_key_prefix` 默认 `env:`、条件写锁与 DynamoDB 锁顺序、`force-unlock` 约束。
6. 读第 10 章并对照 [拆解注释/04-Plan文件与状态加密注释.md](拆解注释/04-Plan文件与状态加密注释.md) 的后半部分，核对 `TF_ENCRYPTION` 环境变量覆盖、`state` 外层 JSON 与 `serial`/`lineage` 校验、计划 `PK` 魔数校验、AES-GCM 随机 nonce + AAD、PBKDF2 盐与迭代校验、未配置加密时的透传/回退语义。
7. 读第 11～14 章，对照 [拆解注释/05-应用导入重构与销毁注释.md](拆解注释/05-应用导入重构与销毁注释.md) 与 [检测映射.md](检测映射.md)，核对应用变量合并冲突、`checkPlannedChange` 不一致诊断、taint 与 CBD 回退、provisioner 失败策略、`import`/`moved`/`removed` 与 `state mv` 状态效果；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、protobuf 定义、随仓库设计/参考文档与许可文件按固定版本取得并保留原始字节，90 个内容文件、1,735,541 字节、43,995 行，SHA-256 清单已逐项复算。所有对象、分支、字段、默认值与行号描述来自静态阅读；五篇注释的代码块为原文逐行节选，未改动代码字符；遇到上游遗留标记注释或上下文占位调用行时拆段或跳过。
- **未执行**：未安装、编译或启动 OpenTofu、Terraform、Go 工具链、Provider、任何后端（local/S3/DynamoDB 或其它远端状态存储）、加密工具或容器；未执行 `tofu init`、`plan`、`apply`、`providers lock`、`state mv`、`force-unlock`、`import`、`destroy`、`workspace` 或任何脚本；未运行检测规则、日志查询或隔离验证步骤。
- **未实测**：配置加载与子模块限制、Provider 安装/GPG 校验/跨平台哈希、计划图与应用图调度、刷新与漂移计算、Provider 不一致时的诊断、保存计划的跨版本/跨工作区拒绝、状态 v4 读写与加密往返、本地文件锁/备份/`errored.tfstate`、S3 条件写锁与 DynamoDB 锁冲突/回滚、后端迁移交互确认、`state mv` 依赖清理、加密配置合并与密钥轮换、apply 失败状态保留、provisioner 与 CBD 恢复等运行时行为均未在运行环境验证。文中标注“方向”“示意”“草稿”的规则、查询与验证设计不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [opentofu/opentofu](https://github.com/opentofu/opentofu) | 标签 `v1.13.12`，提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e` | MPL-2.0（根目录 `LICENSE` 随附） | [上游原文（90 个文件）](上游原文/OpenTofu-v1.13.12/LICENSE) |
| 本库补写的机制文、五篇注释、索引、检测映射与上游原文 README | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头与 `LICENSE` 保留原样。取得日期为 2026-12-21。

## 相邻目录

- 上级：[云与容器](../../README.md)
- 相关专题：[Kubernetes 安全基线](../../Kubernetes安全基线/README.md)、[Kubernetes 安全工程](../../Kubernetes安全工程/README.md)、[AWS 安全架构](../../AWS安全架构/README.md)、[多云合规](../../多云合规/README.md)、[虚拟化安全](../../虚拟化安全/README.md)
- 来源登记：[OpenTofu 状态与计划执行（来源说明）](../../../参考资料/来源说明/红队与对抗/OpenTofu状态与计划执行.md)

## 出处

- 上游仓库：<https://github.com/opentofu/opentofu>，标签 `v1.13.12`，提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e`，取得日期 2026-12-21，许可 MPL-2.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
