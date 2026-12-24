# 上游原文：Ne0nd0g/merlin（Merlin 源码架构拆解）

本目录保存从 Ne0nd0g/merlin 固定 tag 中选定的 Go 源码、proto、配置与许可文件，未修改任何字节，用于支撑本专题的静态阅读与行号引用。目录内同时给出 `SHA256SUMS.txt`（30 个文件的 SHA-256）。

## 来源与版本

| 项目 | 内容 |
| --- | --- |
| 上游仓库 | https://github.com/Ne0nd0g/merlin.git |
| 发布者 | Russel Van Tuyl（Merlin 项目） |
| 固定标签 | `v2.2.2`（带注释标签对象 `2deeb96c304503ef63e96a6c2a84eccac51425e6`） |
| 固定提交 | `93d6898783014a1ef301466cafe8cc4cc340b969`（`git clone --depth 1 --branch v2.2.2` 检出后 `git rev-parse HEAD` 与 `git describe --tags --exact-match HEAD` 核对） |
| 许可 | GPL-3.0（GNU General Public License Version 3，见 `merlin/LICENSE`；源码文件头声明 “GNU General Public License … version 3 … or any later version”） |
| 取得日期 | 2026-12-24 |
| 取得方式 | `git ls-remote --tags` 核对标签 → `git clone --depth 1 --branch v2.2.2` 到 `work/20261223-orchestrator/tmp/merlin` → 按路径复制原文字节 → `Get-FileHash -Algorithm SHA256` 生成清单 |
| 版权 | 各源码文件头保留 `Copyright (C) 2024 Russel Van Tuyl` 及 GPLv3 声明 |

说明：任务交接中预先记录的 `7675f4d2a3153d42077bda47d2503d4edd9a414f` 实为 `v2.2.1^{}` 的提交；本次以 `git ls-remote --tags` 与本地 clone 核对，最新稳定 tag `v2.2.2` 指向 `93d6898783014a1ef301466cafe8cc4cc340b969`，归档以该提交为准。

## 选取范围

共 30 个文件、351,943 字节（不含本 README 与 `SHA256SUMS.txt`），全部位于 `merlin/` 下，保留上游相对路径；单文件最大 38,794 字节（`docs/CHANGELOG.MD`），均小于 5 MB。

| 领域 | 已归档文件 |
| --- | --- |
| 许可与元数据 | `LICENSE`、`README.MD`、`AGENTS.md`、`go.mod` |
| 服务端入口与基础 | `main.go`、`pkg/core/core.go`、`pkg/servers/servers.go` |
| HTTP 基础设施与协议 | `pkg/servers/http/{http,handler,jwt,tls}.go`（涵盖 HTTP/1.1、HTTPS、H2C、HTTP/2、HTTP/3/QUIC、JWT、X.509） |
| 监听器抽象与实现 | `pkg/listeners/listeners.go`、`pkg/listeners/http/{http,jwt}.go`、`pkg/listeners/{tcp/udp/smb}/*.go`（同名 `tcp.go`、`udp.go`、`smb.go`） |
| 任务与状态 | `pkg/jobs/jobs.go`、`pkg/jobs/memory/memory.go` |
| 服务层 | `pkg/services/listeners/listeners.go`、`pkg/services/message/message.go`、`pkg/services/job/job.go`、`pkg/services/rpc/{rpc,agent}.go` |
| 认证与载荷变换 | `pkg/authenticators/opaque/opaque.go`、`pkg/transformer/encrypters/jwe/jwe.go` |
| 操作端契约 | `pkg/rpc/rpc.proto` |
| 文档与回归说明 | `docs/CHANGELOG.MD`、`test/smoke/README.md`、`test/e2e/main.go` |

## 排除范围与未归档项

- 该仓库是 **Merlin 服务端**（Go module `github.com/Ne0nd0g/merlin/v2`），不存在 `cmd/merlin-server`、`cmd/merlin-agent` 目录；服务端入口为根目录 `main.go`。
- **植入体、CLI、消息库、文档站的源码分别在独立仓库**：`Ne0nd0g/merlin-agent`、`Ne0nd0g/merlin-cli`、`Ne0nd0g/merlin-message`、`Ne0nd0g/merlin-documentation`（见 `README.MD:41-48` 与 `AGENTS.md:43-51`）。本专题不复制这些仓库，因此 `pkg/` 下没有 WebSocket、WinRM 或 agent 侧 HTTP/2、HTTP/3 客户端实现；相关差异在 [机制与源码拆解.md](../机制与源码拆解.md) 与 [检测映射.md](../检测映射.md) 中说明。
- 未选 `data/modules/` 下能力模块 JSON、`pkg/modules/` 载荷工具、`pkg/rpc/rpc.pb.go` 与 `rpc_grpc.pb.go` 生成代码、`*/memory/` 大部分仓储实现、测试文件、CI、Dockerfile 与图片。
- 未编译、未运行任何服务端、agent 或回归脚本，未验证运行时行为。

## 校验

`SHA256SUMS.txt` 每行为 `<64 位小写 hex><两个空格><相对本目录路径>`（路径以 `merlin/` 开头），共 30 条，由 PowerShell `Get-FileHash -Algorithm SHA256` 生成，复验结果 30/30 一致、0 不一致、0 未登记文件。

## 许可与使用边界

归档为 GPL-3.0 未修改原文，保留 `merlin/LICENSE` 与各文件版权声明；二次分发或衍生作品须遵守 GPLv3。本专题与同级的 [Sliver源码架构](../../Sliver源码架构/README.md) 并列，均为独立上游原文归档，不并入本库自写 MIT 文件。材料仅用于授权的红队演练、检测工程与防御学习。

<!-- kb-navigation:start -->

- [merlin/](merlin/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
