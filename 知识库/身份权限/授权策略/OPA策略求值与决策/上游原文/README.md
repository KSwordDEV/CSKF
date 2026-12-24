# 上游原文说明：OPA v1.23.3

本目录是专题 [OPA 策略求值与决策](../README.md) 的上游原文归档。内容为 GitHub 仓库 `open-policy-agent/opa` 标签 `v1.23.3`（提交 `709b0ad609bf523d997db014361069a2e2ba56c2`，提交日期 2026-12-16）的 90 个选定文件，按仓库相对路径原样保存在 `OPA-v1.23.3/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。

## 固定版本与许可

- 上游：<https://github.com/open-policy-agent/opa>，标签 `v1.23.3`，提交 `709b0ad609bf523d997db014361069a2e2ba56c2`。`git rev-parse HEAD` 与 `git describe --tags --exact-match HEAD` 均返回该标签与提交。
- 根目录许可：Apache License 2.0。归档随附 `OPA-v1.23.3/LICENSE`（Apache License, Version 2.0, January 2004，11,358 字节、202 行）；根目录另保留 `README.md`（9,132 字节、109 行）与 `go.mod`（5,319 字节、119 行，声明模块 `github.com/open-policy-agent/opa` 与 Go 1.26.0）。
- 归档同时保留 `OPA-v1.23.3/CHANGELOG.md`（678,702 字节、10,691 行），其中 `1.23.3` 条目记录五项安全修复（GHSA-5g9p-48c5-fv9h、GHSA-7f3v-xhx9-r8wj、GHSA-3vxw-p2w9-mgrj、GHSA-j899-53v3-qr3r、GHSA-23v7-jj5x-3vqm），用于核对版本差异与受影响范围；该文件另有历史版本的变更记录，本专题仅引用与机制相关的条目。
- 上游代码、脚本与文档保持原样；本专题补写的机制主文、五篇逐段注释、注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游代码的 Apache-2.0 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)。

## 选取与排除

- 选取原则：围绕“Rego 解析与 AST 编译 → 查询准备与 topdown 求值 → undefined/默认值/否定/冲突与内置函数 → 存储、loader 与 bundle 读取/验签/激活 → 插件管理器、日志、discovery 与 REST 客户端 → Runtime/SDK/CLI → 服务路由、鉴权与决策日志”这条主线，选取直接参与这些机制的源码、根目录许可与文档，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录、许可与文档（16 个，根目录、许可与 `docs/docs/` 文档）：`CHANGELOG.md`、`LICENSE`、`README.md`、`docs/docs/configuration.md`、`docs/docs/kubernetes/index.md`、`docs/docs/management-bundles/index.md`、`docs/docs/management-decision-logs.md`、`docs/docs/policy-language.md`、`docs/docs/policy-reference/keywords/default.md`、`docs/docs/policy-reference/keywords/if.md`、`docs/docs/policy-reference/keywords/not.md`、`docs/docs/policy-testing.md`、`docs/docs/rest-api.md`、`docs/docs/security.md`、`docs/docs/storage.md`、`go.mod`；
  - AST 解析与编译（14 个，`v1/ast/`（含 `location/`））：`v1/ast/builtins.go`、`v1/ast/capabilities.go`、`v1/ast/check.go`、`v1/ast/compile.go`、`v1/ast/errors.go`、`v1/ast/index.go`、`v1/ast/location/location.go`、`v1/ast/parser.go`、`v1/ast/parser_ext.go`、`v1/ast/policy.go`、`v1/ast/rego_v1.go`、`v1/ast/rego_version.go`、`v1/ast/term.go`、`v1/ast/unify.go`；
  - Rego 与 topdown 求值、内置函数（25 个，`v1/rego/`、`v1/topdown/`、兼容包装 `rego/rego.go` 与 `topdown/topdown.go`）：`rego/rego.go`、`topdown/topdown.go`、`v1/rego/compile/compile.go`、`v1/rego/rego.go`、`v1/rego/resultset.go`、`v1/topdown/aggregates.go`、`v1/topdown/arithmetic.go`、`v1/topdown/bindings.go`、`v1/topdown/builtins.go`、`v1/topdown/builtins/builtins.go`、`v1/topdown/cache.go`、`v1/topdown/cache/cache.go`、`v1/topdown/casts.go`、`v1/topdown/comparison.go`、`v1/topdown/errors.go`、`v1/topdown/eval.go`、`v1/topdown/http.go`、`v1/topdown/json.go`、`v1/topdown/net.go`、`v1/topdown/query.go`、`v1/topdown/save.go`、`v1/topdown/stacktrace.go`、`v1/topdown/strings.go`、`v1/topdown/trace.go`、`v1/topdown/walk.go`；
  - 存储、加载与 bundle（16 个，`v1/storage/`、`v1/loader/`、`v1/bundle/`、`v1/download/`）：`v1/bundle/bundle.go`、`v1/bundle/file.go`、`v1/bundle/hash.go`、`v1/bundle/keys.go`、`v1/bundle/sign.go`、`v1/bundle/store.go`、`v1/bundle/verify.go`、`v1/download/download.go`、`v1/loader/errors.go`、`v1/loader/loader.go`、`v1/storage/disk/disk.go`、`v1/storage/inmem/ast.go`、`v1/storage/inmem/inmem.go`、`v1/storage/inmem/txn.go`、`v1/storage/interface.go`、`v1/storage/storage.go`；
  - 插件、服务、运行时与命令行（19 个，`cmd/`、`v1/plugins/`、`v1/runtime/`、`v1/sdk/`、`v1/server/`）：`cmd/build.go`、`cmd/eval.go`、`cmd/run.go`、`v1/plugins/bundle/config.go`、`v1/plugins/bundle/plugin.go`、`v1/plugins/discovery/discovery.go`、`v1/plugins/logs/encoder.go`、`v1/plugins/logs/eventBuffer.go`、`v1/plugins/logs/mask.go`、`v1/plugins/logs/plugin.go`、`v1/plugins/logs/status/status.go`、`v1/plugins/plugins.go`、`v1/plugins/rest/auth.go`、`v1/plugins/rest/rest.go`、`v1/runtime/runtime.go`、`v1/sdk/opa.go`、`v1/server/authorizer/authorizer.go`、`v1/server/server.go`、`v1/server/types/types.go`；
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/OPA策略求值与决策.md)）：仓库其余源码与子目录（顶层或 `v1/` 下的 `compile/`、`ir/`、`wasm/`、`capabilities/`、`config/`、`cover/`、`debug/`、`dependencies/`、`features/`、`format/`、`hooks/`、`keys/`、`logging/`、`metrics/`、`profiler/`、`refactor/`、`repl/`、`resolver/`、`schemas/`、`test/`、`tester/`、`tracing/`、`types/`、`util/`、`version/` 等未选部分，以及 `ast/`、`bundle/`、`cmd/`、`download/`、`loader/`、`plugins/`、`rego/`、`runtime/`、`sdk/`、`server/`、`storage/`、`topdown/` 中未选文件）；其余 `docs/` 页面；`test/`、`e2e/`、`features/` 等测试与夹具；构建与 CI 配置（`Makefile`、`Dockerfile`、`.github/`、`.golangci.yaml` 等）、`go.sum`、`main.go`、`main_windows.go`、`schemas/`、`builtin_metadata.json`、`capabilities.json` 等；二进制、生成物与 `SECURITY_AUDIT.pdf`；第三方依赖；远端服务与数据 URL。
- 测试、夹具、生成物与超限文件均未复制。所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致。

## 分组体量

共 5 个分组、90 个文件、3,315,399 字节、97,228 行；单文件最大为 `CHANGELOG.md`（678,702 字节，10,691 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与文档 | 16 | 1,188,200 | 22,986 |
| AST 解析与编译 | 14 | 834,282 | 29,614 |
| Rego 与 topdown 求值、内置函数 | 25 | 547,379 | 19,473 |
| 存储、加载与 bundle | 16 | 258,164 | 9,166 |
| 插件、服务、运行时与命令行 | 19 | 487,374 | 15,989 |
| 合计 | 90 | 3,315,399 | 97,228 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>OPA-v1.23.3/<相对路径>`，按归档清单顺序排列；它列出 `OPA-v1.23.3/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,037 字节，其 SHA-256 为 `06141bee009a59359b42f0d16954cd720315eb4026e6accff9a73a9d3307590c`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录 `sub_opa/`，不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `OPA-v1.23.3/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录、许可与文档（16 个）

- `OPA-v1.23.3/CHANGELOG.md` — 678,702 字节 / 10,691 行
- `OPA-v1.23.3/LICENSE` — 11,358 字节 / 202 行
- `OPA-v1.23.3/README.md` — 9,132 字节 / 109 行
- `OPA-v1.23.3/docs/docs/configuration.md` — 128,524 字节 / 1,435 行
- `OPA-v1.23.3/docs/docs/kubernetes/index.md` — 9,600 字节 / 291 行
- `OPA-v1.23.3/docs/docs/management-bundles/index.md` — 73,052 字节 / 1,627 行
- `OPA-v1.23.3/docs/docs/management-decision-logs.md` — 21,136 字节 / 316 行
- `OPA-v1.23.3/docs/docs/policy-language.md` — 118,658 字节 / 3,820 行
- `OPA-v1.23.3/docs/docs/policy-reference/keywords/default.md` — 538 字节 / 17 行
- `OPA-v1.23.3/docs/docs/policy-reference/keywords/if.md` — 1,201 字节 / 38 行
- `OPA-v1.23.3/docs/docs/policy-reference/keywords/not.md` — 4,577 字节 / 182 行
- `OPA-v1.23.3/docs/docs/policy-testing.md` — 19,798 字节 / 732 行
- `OPA-v1.23.3/docs/docs/rest-api.md` — 73,726 字节 / 2,476 行
- `OPA-v1.23.3/docs/docs/security.md` — 23,444 字节 / 702 行
- `OPA-v1.23.3/docs/docs/storage.md` — 9,435 字节 / 229 行
- `OPA-v1.23.3/go.mod` — 5,319 字节 / 119 行

### AST 解析与编译（14 个）

- `OPA-v1.23.3/v1/ast/builtins.go` — 125,080 字节 / 3,747 行
- `OPA-v1.23.3/v1/ast/capabilities.go` — 10,522 字节 / 336 行
- `OPA-v1.23.3/v1/ast/check.go` — 51,208 字节 / 1,831 行
- `OPA-v1.23.3/v1/ast/compile.go` — 258,907 字节 / 8,893 行
- `OPA-v1.23.3/v1/ast/errors.go` — 3,437 字节 / 152 行
- `OPA-v1.23.3/v1/ast/index.go` — 87,339 字节 / 2,969 行
- `OPA-v1.23.3/v1/ast/location/location.go` — 4,266 字节 / 152 行
- `OPA-v1.23.3/v1/ast/parser.go` — 110,424 字节 / 4,281 行
- `OPA-v1.23.3/v1/ast/parser_ext.go` — 26,292 字节 / 989 行
- `OPA-v1.23.3/v1/ast/policy.go` — 48,156 字节 / 1,924 行
- `OPA-v1.23.3/v1/ast/rego_v1.go` — 5,945 字节 / 207 行
- `OPA-v1.23.3/v1/ast/rego_version.go` — 5,766 字节 / 203 行
- `OPA-v1.23.3/v1/ast/term.go` — 92,382 字节 / 3,694 行
- `OPA-v1.23.3/v1/ast/unify.go` — 4,558 字节 / 236 行

### Rego 与 topdown 求值、内置函数（25 个）

- `OPA-v1.23.3/rego/rego.go` — 23,498 字节 / 681 行
- `OPA-v1.23.3/topdown/topdown.go` — 9,948 字节 / 288 行
- `OPA-v1.23.3/v1/rego/compile/compile.go` — 13,455 字节 / 456 行
- `OPA-v1.23.3/v1/rego/rego.go` — 91,624 字节 / 3,143 行
- `OPA-v1.23.3/v1/rego/resultset.go` — 2,703 字节 / 102 行
- `OPA-v1.23.3/v1/topdown/aggregates.go` — 9,440 字节 / 343 行
- `OPA-v1.23.3/v1/topdown/arithmetic.go` — 7,725 字节 / 272 行
- `OPA-v1.23.3/v1/topdown/bindings.go` — 11,928 字节 / 495 行
- `OPA-v1.23.3/v1/topdown/builtins.go` — 8,659 字节 / 216 行
- `OPA-v1.23.3/v1/topdown/builtins/builtins.go` — 9,710 字节 / 345 行
- `OPA-v1.23.3/v1/topdown/cache.go` — 9,221 字节 / 399 行
- `OPA-v1.23.3/v1/topdown/cache/cache.go` — 19,566 字节 / 682 行
- `OPA-v1.23.3/v1/topdown/casts.go` — 3,922 字节 / 135 行
- `OPA-v1.23.3/v1/topdown/comparison.go` — 1,660 字节 / 40 行
- `OPA-v1.23.3/v1/topdown/errors.go` — 5,437 字节 / 192 行
- `OPA-v1.23.3/v1/topdown/eval.go` — 155,294 字节 / 5,833 行
- `OPA-v1.23.3/v1/topdown/http.go` — 44,285 字节 / 1,501 行
- `OPA-v1.23.3/v1/topdown/json.go` — 10,687 字节 / 393 行
- `OPA-v1.23.3/v1/topdown/net.go` — 1,587 字节 / 64 行
- `OPA-v1.23.3/v1/topdown/query.go` — 22,266 字节 / 653 行
- `OPA-v1.23.3/v1/topdown/save.go` — 18,362 字节 / 724 行
- `OPA-v1.23.3/v1/topdown/stacktrace.go` — 9,599 字节 / 336 行
- `OPA-v1.23.3/v1/topdown/strings.go` — 28,870 字节 / 1,090 行
- `OPA-v1.23.3/v1/topdown/trace.go` — 23,760 字节 / 930 行
- `OPA-v1.23.3/v1/topdown/walk.go` — 4,173 字节 / 160 行

### 存储、加载与 bundle（16 个）

- `OPA-v1.23.3/v1/bundle/bundle.go` — 59,188 字节 / 2,042 行
- `OPA-v1.23.3/v1/bundle/file.go` — 16,586 字节 / 598 行
- `OPA-v1.23.3/v1/bundle/hash.go` — 3,657 字节 / 152 行
- `OPA-v1.23.3/v1/bundle/keys.go` — 6,015 字节 / 200 行
- `OPA-v1.23.3/v1/bundle/sign.go` — 4,001 字节 / 130 行
- `OPA-v1.23.3/v1/bundle/store.go` — 40,927 字节 / 1,357 行
- `OPA-v1.23.3/v1/bundle/verify.go` — 8,694 字节 / 285 行
- `OPA-v1.23.3/v1/download/download.go` — 14,083 字节 / 485 行
- `OPA-v1.23.3/v1/loader/errors.go` — 2,735 字节 / 118 行
- `OPA-v1.23.3/v1/loader/loader.go` — 25,068 字节 / 906 行
- `OPA-v1.23.3/v1/storage/disk/disk.go` — 29,749 字节 / 1,054 行
- `OPA-v1.23.3/v1/storage/inmem/ast.go` — 7,484 字节 / 306 行
- `OPA-v1.23.3/v1/storage/inmem/inmem.go` — 13,369 字节 / 497 行
- `OPA-v1.23.3/v1/storage/inmem/txn.go` — 14,442 字节 / 633 行
- `OPA-v1.23.3/v1/storage/interface.go` — 8,306 字节 / 264 行
- `OPA-v1.23.3/v1/storage/storage.go` — 3,860 字节 / 139 行

### 插件、服务、运行时与命令行（19 个）

- `OPA-v1.23.3/cmd/build.go` — 16,037 字节 / 431 行
- `OPA-v1.23.3/cmd/eval.go` — 30,680 字节 / 954 行
- `OPA-v1.23.3/cmd/run.go` — 20,704 字节 / 485 行
- `OPA-v1.23.3/v1/plugins/bundle/config.go` — 7,788 字节 / 260 行
- `OPA-v1.23.3/v1/plugins/bundle/plugin.go` — 26,703 字节 / 919 行
- `OPA-v1.23.3/v1/plugins/discovery/discovery.go` — 18,253 字节 / 634 行
- `OPA-v1.23.3/v1/plugins/logs/encoder.go` — 17,244 字节 / 512 行
- `OPA-v1.23.3/v1/plugins/logs/eventBuffer.go` — 8,378 字节 / 312 行
- `OPA-v1.23.3/v1/plugins/logs/mask.go` — 9,500 字节 / 432 行
- `OPA-v1.23.3/v1/plugins/logs/plugin.go` — 43,986 字节 / 1,461 行
- `OPA-v1.23.3/v1/plugins/logs/status/status.go` — 1,379 字节 / 56 行
- `OPA-v1.23.3/v1/plugins/plugins.go` — 44,600 字节 / 1,500 行
- `OPA-v1.23.3/v1/plugins/rest/auth.go` — 30,938 字节 / 1,030 行
- `OPA-v1.23.3/v1/plugins/rest/rest.go` — 11,442 字节 / 403 行
- `OPA-v1.23.3/v1/runtime/runtime.go` — 50,819 字节 / 1,464 行
- `OPA-v1.23.3/v1/sdk/opa.go` — 25,227 字节 / 791 行
- `OPA-v1.23.3/v1/server/authorizer/authorizer.go` — 9,674 字节 / 336 行
- `OPA-v1.23.3/v1/server/server.go` — 92,515 字节 / 3,308 行
- `OPA-v1.23.3/v1/server/types/types.go` — 21,507 字节 / 701 行

## 引用与未执行声明

- 需要按行号核对源码时，从 `OPA-v1.23.3/<路径>` 打开对应归档文件；专题主文、五篇注释与检测映射中的行号均以本固定提交为准。归档只包含选定的 90 个文件，未归档模块内部实现与行号不在本专题结论范围内。
- 本目录仅做静态阅读、静态源码与文档归档，未安装、未编译、未构建、未运行 OPA、`opa` 命令行、SDK、服务、插件、Wasm 或任何测试/求值/查询命令，未执行、未实测任何 OPA 行为，也没有从上游内容 URL 下载任何远端资源或 bundle。本 README 与 `SHA256SUMS.txt` 的核对仅为文件字节与 SHA-256 计算。

<!-- kb-navigation:start -->

- [OPA-v1.23.3/](OPA-v1.23.3/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
