# 上游原文：OpenTofu v1.13.12（固定提交）

本目录保存专题 [OpenTofu 状态与计划执行](../README.md) 所依据的上游原文节选。固定上游为 `opentofu/opentofu` 标签 `v1.13.12`，提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e`，许可 MPL-2.0（根目录 [`LICENSE`](OpenTofu-v1.13.12/LICENSE) 原文随附，源码文件头保留原始 SPDX 标识），取得日期 2026-12-21。全部内容为静态阅读所需文件；未安装、编译或运行 OpenTofu、Terraform、Go 工具链、Provider、后端或任何脚本，未执行 `init`、`plan`、`apply`、`state`、`providers lock` 或检测规则。

## 目录与体量

- 内容文件：90 个；总字节：1,735,541 字节；总行数：43,995 行；单文件最大：`internal/tofu/node_resource_abstract_instance.go`（143,260 字节、3,473 行）；全部文件小于 5 MB。
- 校验清单：[SHA256SUMS.txt](SHA256SUMS.txt)（10,751 字节，SHA-256 `b46279b8e8fc65052b7bae3f07564d240d860c357b067d0b7db439d653058486`）。清单路径相对本目录（`上游原文/`），形如 `OpenTofu-v1.13.12/LICENSE`，两空格分隔、UTF-8 无 BOM、LF；不含本 README 与清单自身。
- 原文按仓库相对路径存放于 `OpenTofu-v1.13.12/`；文件字节与固定提交工作树一致，未做任何修改。根目录文件 3 个：`LICENSE`、`README.md`、`CHANGELOG.md`。

### 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | --- | --- | --- |
| (根目录) | 3 | 37,421 | 593 |
| docs/ | 4 | 65,580 | 1,338 |
| rfc/ | 1 | 9,481 | 137 |
| website/docs/language/ | 10 | 190,666 | 3,807 |
| website/docs/cli/ | 4 | 47,469 | 822 |
| website/docs/internals/ | 2 | 66,282 | 1,558 |
| internal/configs/ | 8 | 148,007 | 4,055 |
| internal/depsfile/ | 2 | 39,401 | 1,011 |
| internal/getproviders/ | 1 | 26,293 | 680 |
| internal/providercache/ | 1 | 33,406 | 854 |
| internal/command/ | 10 | 244,710 | 6,389 |
| internal/backend/local/ | 4 | 63,413 | 1,778 |
| internal/backend/remote-state/s3/ | 3 | 66,875 | 2,231 |
| internal/states/ | 2 | 44,386 | 1,259 |
| internal/states/statefile/ | 2 | 42,233 | 1,329 |
| internal/states/statemgr/ | 2 | 25,387 | 870 |
| internal/states/remote/ | 1 | 10,061 | 331 |
| internal/plans/ | 3 | 46,705 | 1,220 |
| internal/plans/planfile/ | 3 | 54,214 | 1,520 |
| internal/plans/internal/planproto/ | 1 | 18,071 | 464 |
| internal/encryption/ | 4 | 24,327 | 687 |
| internal/encryption/config/ | 1 | 4,483 | 117 |
| internal/encryption/method/aesgcm/ | 1 | 3,416 | 130 |
| internal/encryption/keyprovider/pbkdf2/ | 2 | 13,381 | 409 |
| internal/encryption/keyprovider/static/ | 1 | 1,758 | 52 |
| internal/tofu/ | 12 | 388,237 | 9,846 |
| internal/refactoring/ | 2 | 19,878 | 508 |
| 合计 | 90 | 1,735,541 | 43,995 |

## 选取原则与排除范围

选取与“配置加载 → 依赖锁定 → 图与计划 → 保存计划 → 状态读写 → 后端与锁 → 加密 → 应用/导入/重构/销毁”主链直接相关的 Go 源文件、protobuf 定义、随仓库设计与参考文档以及根目录许可/说明文件：

- 文档与设计：根目录 `README.md`、`CHANGELOG.md`、`LICENSE`；`docs/` 下的架构、计划行为、销毁行为与状态加密设计说明；`rfc/20250211-s3-locking-with-conditional-writes.md`；`website/docs/` 下的状态加密/锁定、后端配置/S3、依赖锁、导入、模块重构、资源行为、Provisioner、变量、CLI `plan`/`apply`/`providers lock`/工作区、JSON 格式与机器可读 UI 文档。
- 配置与依赖：`internal/configs/` 的配置树、模块、变量/本地值、后端、`moved`/`removed` 与 Provider 需求；`internal/depsfile/` 的锁文件模型与读写；`internal/getproviders/hash.go` 的哈希解析与计算；`internal/providercache/installer.go` 的 Provider 安装与哈希回写；`internal/command/` 的 `init`、`plan`、`apply`、后端选择/迁移/加密、`providers lock`、`unlock`、`state mv` 与工作区命令入口。
- 状态与后端：`internal/backend/local/` 的状态路径、运行准备、计划与应用；`internal/backend/remote-state/s3/` 的配置、工作区与远端客户端/锁；`internal/states/` 及其 `statefile`、`statemgr`、`remote` 子包的状态结构、v4 读写、本地备份/锁与远程状态管理。
- 计划、加密与执行：`internal/plans/` 的计划对象、变更与并发容器、计划文件读写与 protobuf 定义；`internal/encryption/` 的加密接口、配置、密钥提供者解析、AES-GCM 方法与 PBKDF2 提供者；`internal/tofu/` 的计划/应用/导入上下文、计划/应用/销毁/刷新节点与状态升级/移动；`internal/refactoring/` 的搬移执行与移除声明校验。

未复制整仓，未检出 Git 历史。排除范围包括：测试文件、生成代码与命令行补全、`go.mod`/`go.sum`/依赖树、`tools/`、CI/构建脚本、除 local 与 S3 外的其它后端实现、注册表/镜像协议客户端的其余实现、外部 KMS/OpenBao 等密钥提供者、`internal/encryption/base.go` 与注册表/未加密方法实现、CLI 视图与参数定义的其余代码、`internal/initwd`/`internal/getmodules` 的模块安装实现、`internal/tofu` 其余图节点、未选网页文档与其它 RFC、Provider 插件本体、第三方库。未归档部分在机制主文第 14 章与来源说明的已知缺口逐条列出。

## 文件清单

下表列出 90 个内容文件的相对路径（相对 `OpenTofu-v1.13.12/`）、字节数与行数；SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `CHANGELOG.md` | 16,540 | 179 |
| `LICENSE` | 16,405 | 357 |
| `README.md` | 4,476 | 57 |
| `docs/architecture.md` | 20,690 | 374 |
| `docs/destroying.md` | 10,409 | 361 |
| `docs/planning-behaviors.md` | 16,769 | 294 |
| `docs/state_encryption.md` | 17,712 | 309 |
| `internal/backend/local/backend.go` | 15,224 | 510 |
| `internal/backend/local/backend_apply.go` | 15,583 | 412 |
| `internal/backend/local/backend_local.go` | 22,308 | 568 |
| `internal/backend/local/backend_plan.go` | 10,298 | 288 |
| `internal/backend/remote-state/s3/backend.go` | 40,958 | 1,295 |
| `internal/backend/remote-state/s3/backend_state.go` | 6,120 | 244 |
| `internal/backend/remote-state/s3/client.go` | 19,797 | 692 |
| `internal/command/apply.go` | 16,023 | 441 |
| `internal/command/init.go` | 55,019 | 1,386 |
| `internal/command/meta_backend.go` | 64,149 | 1,675 |
| `internal/command/meta_backend_migrate.go` | 43,092 | 1,117 |
| `internal/command/meta_encryption.go` | 1,952 | 61 |
| `internal/command/plan.go` | 13,572 | 326 |
| `internal/command/providers_lock.go` | 22,005 | 504 |
| `internal/command/state_mv.go` | 20,843 | 613 |
| `internal/command/unlock.go` | 5,998 | 188 |
| `internal/command/workspace_command.go` | 2,057 | 78 |
| `internal/configs/backend.go` | 4,297 | 118 |
| `internal/configs/config.go` | 48,907 | 1,244 |
| `internal/configs/config_build.go` | 17,556 | 471 |
| `internal/configs/module.go` | 35,985 | 971 |
| `internal/configs/moved.go` | 2,735 | 94 |
| `internal/configs/named_values.go` | 26,168 | 760 |
| `internal/configs/provider_requirements.go` | 7,651 | 253 |
| `internal/configs/removed.go` | 4,708 | 144 |
| `internal/depsfile/locks.go` | 20,727 | 499 |
| `internal/depsfile/locks_file.go` | 18,674 | 512 |
| `internal/encryption/config/config.go` | 4,483 | 117 |
| `internal/encryption/encryption.go` | 4,217 | 131 |
| `internal/encryption/keyprovider.go` | 11,379 | 323 |
| `internal/encryption/keyprovider/pbkdf2/config.go` | 10,868 | 317 |
| `internal/encryption/keyprovider/pbkdf2/provider.go` | 2,513 | 92 |
| `internal/encryption/keyprovider/static/provider.go` | 1,758 | 52 |
| `internal/encryption/method/aesgcm/aesgcm.go` | 3,416 | 130 |
| `internal/encryption/plan.go` | 3,175 | 85 |
| `internal/encryption/state.go` | 5,556 | 148 |
| `internal/getproviders/hash.go` | 26,293 | 680 |
| `internal/plans/changes.go` | 26,618 | 702 |
| `internal/plans/changes_sync.go` | 8,355 | 230 |
| `internal/plans/internal/planproto/planfile.proto` | 18,071 | 464 |
| `internal/plans/plan.go` | 11,732 | 288 |
| `internal/plans/planfile/reader.go` | 11,538 | 320 |
| `internal/plans/planfile/tfplan.go` | 36,122 | 1,008 |
| `internal/plans/planfile/writer.go` | 6,554 | 192 |
| `internal/providercache/installer.go` | 33,406 | 854 |
| `internal/refactoring/move_execute.go` | 14,009 | 360 |
| `internal/refactoring/remove_statement.go` | 5,869 | 148 |
| `internal/states/remote/state.go` | 10,061 | 331 |
| `internal/states/state.go` | 22,059 | 658 |
| `internal/states/statefile/read.go` | 7,312 | 240 |
| `internal/states/statefile/version4.go` | 34,921 | 1,089 |
| `internal/states/statemgr/filesystem.go` | 17,245 | 605 |
| `internal/states/statemgr/locker.go` | 8,142 | 265 |
| `internal/states/sync.go` | 22,327 | 601 |
| `internal/tofu/context.go` | 14,068 | 416 |
| `internal/tofu/context_apply.go` | 17,018 | 411 |
| `internal/tofu/context_import.go` | 19,888 | 482 |
| `internal/tofu/context_plan.go` | 49,186 | 1,212 |
| `internal/tofu/evaluate.go` | 44,244 | 1,175 |
| `internal/tofu/graph_builder_apply.go` | 7,795 | 226 |
| `internal/tofu/graph_builder_plan.go` | 12,858 | 381 |
| `internal/tofu/node_resource_abstract_instance.go` | 143,260 | 3,473 |
| `internal/tofu/node_resource_apply_instance.go` | 22,381 | 565 |
| `internal/tofu/node_resource_destroy.go` | 10,425 | 292 |
| `internal/tofu/node_resource_plan_instance.go` | 31,874 | 859 |
| `internal/tofu/upgrade_resource_state.go` | 15,240 | 354 |
| `rfc/20250211-s3-locking-with-conditional-writes.md` | 9,481 | 137 |
| `website/docs/cli/commands/apply.mdx` | 7,576 | 144 |
| `website/docs/cli/commands/plan.mdx` | 22,235 | 418 |
| `website/docs/cli/commands/providers/lock.mdx` | 9,355 | 188 |
| `website/docs/cli/workspaces/index.mdx` | 8,303 | 72 |
| `website/docs/internals/json-format.mdx` | 40,144 | 838 |
| `website/docs/internals/machine-readable-ui.mdx` | 26,138 | 720 |
| `website/docs/language/files/dependency-lock.mdx` | 20,330 | 404 |
| `website/docs/language/import/index.mdx` | 8,356 | 189 |
| `website/docs/language/modules/develop/refactoring.mdx` | 16,536 | 475 |
| `website/docs/language/resources/behavior.mdx` | 17,886 | 323 |
| `website/docs/language/resources/provisioners/syntax.mdx` | 15,997 | 339 |
| `website/docs/language/settings/backends/configuration.mdx` | 11,651 | 224 |
| `website/docs/language/settings/backends/s3.mdx` | 39,917 | 727 |
| `website/docs/language/state/encryption.mdx` | 34,461 | 473 |
| `website/docs/language/state/locking.mdx` | 1,719 | 39 |
| `website/docs/language/values/variables.mdx` | 23,813 | 614 |

## 校验与复验

- 取得方式：稀疏浅克隆固定标签（`--depth 1 --branch v1.13.12 --filter=blob:none --sparse`，按路径检出 `internal` 选定子目录、`cmd`、`docs`、`rfc`、`website/docs`、`version` 等），仅取该标签文件，未检出历史与其它分支；取得日期 2026-12-21。`LICENSE` 标明 Mozilla Public License 2.0，并保留 OpenTofu Authors 与 HashiCorp 版权行。
- 复制与校验：从固定提交工作树按路径逐字节复制到 `OpenTofu-v1.13.12/`，以 Python `hashlib.sha256` 生成 `SHA256SUMS.txt`；复算时在 `上游原文/` 目录按清单中的相对路径（形如 `OpenTofu-v1.13.12/internal/tofu/context_plan.go`）重新计算并比较。
- 复验命令方向：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（Linux/GNU 环境），或在 PowerShell 中逐行解析 `SHA256SUMS.txt` 后用 `Get-FileHash -Algorithm SHA256` 比较；也可使用 Python 读取清单逐项比对。清单不包含本 README 与 `SHA256SUMS.txt` 自身。
- 体量与分组：90 个内容文件、43,995 行、1,735,541 字节；分组文件数/字节/行数见上表；逐文件明细见下方文件清单。单文件均小于 5 MB。

## 边界说明

- 原文行号均指固定提交中的原文件行号（1-based）；注释与主文中的行号引用以本目录同名文件核对。
- 代码字符未改动；逐段注释中的代码块为原文节选，遇到上游遗留标记注释或含上下文占位调用的行时拆段或跳过，具体见 [拆解注释索引](../拆解注释/README.md)。
- 上游随仓库文档（`docs/`、`website/docs/`）用于说明设计意图与用户可见默认值；与源码冲突时以固定提交源码为准，未读到的常量、未归档的 Provider/后端实现与运行时行为均不作为已验证结论。
- 本目录只保存上游原文与说明；本库补写的机制主文、五篇逐段注释、索引、检测映射与来源说明另页保存，互不修改。

<!-- kb-navigation:start -->

- [OpenTofu-v1.13.12/](OpenTofu-v1.13.12/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
