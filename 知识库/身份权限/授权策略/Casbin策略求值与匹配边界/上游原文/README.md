# 上游原文说明：Casbin v3.12.0

本目录是专题 [Casbin 策略求值与匹配边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `casbin/casbin` 标签 `v3.12.0`（提交 `4cd4e353ad9b4040d98aa58dd541a4fa5fec60a3`，提交日期 2026-11-22）的 90 个选定文件，按仓库相对路径原样保存在 `casbin-v3.12.0/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。

## 固定版本与许可

- 上游：<https://github.com/casbin/casbin>，标签 `v3.12.0`，提交 `4cd4e353ad9b4040d98aa58dd541a4fa5fec60a3`。该标签为轻量标签，`refs/tags/v3.12.0` 直接指向上述提交；`git rev-parse HEAD` 与 `git describe --tags --exact-match HEAD` 均返回该标签与提交。
- 根目录许可：Apache License 2.0。归档随附 `casbin-v3.12.0/LICENSE`（Apache License, Version 2.0, January 2004，12,602 字节、229 行）；根目录另保留 `NOTICE`（292 字节、8 行，含 Apache Casbin (Incubating)、Copyright 2026 The Apache Software Foundation 与 The casbin Authors 2017-2026）、`DISCLAIMER`（552 字节、5 行）、`README.md`（18,807 字节、307 行）、`go.mod`（196 字节、9 行，声明模块 `github.com/casbin/casbin/v3` 与 Go 1.13，并列出 `github.com/bmatcuk/doublestar/v4 v4.6.1`、`github.com/casbin/govaluate v1.10.1-0.20261119145852-7973ae37dc38`、`github.com/google/uuid v1.6.0`）与 `Makefile`（919 字节、29 行，含 `go test -race -v ./...`、benchmark 与 lint 目标）。
- 归档同时保留 `casbin-v3.12.0/conformance/README.md`（3,098 字节、73 行），用于核对 conformance 夹具与测试入口说明；该文件不包含测试数据本身。
- 上游代码、脚本与文档保持原样。`README.md` 首行包含上游注释标记原文，按原始字节归档，本专题未引用或摘录该行；其余归档文件同样按原始字节保存。本专题补写的机制主文、五篇逐段注释、注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。
- 上游代码的 Apache-2.0 条款与本库自写 Markdown 的 MIT 约定分别适用；本专题仅做静态阅读、源码文本分析与哈希核对，未安装、未编译、未运行 Casbin 或 Go 工具链，所有机制判断未执行、未实测。详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)。

## 选取与排除

- 选取原则：围绕“PERM 模型解析 → 断言与约束 → 策略 CSV 加载与排序 → `Enforcer.Enforce` 求值主链 → matcher 编译/缓存与内置匹配函数 → Effector → 角色管理器（默认/域/模式/条件）与 RBAC API → 适配器/Watcher/Dispatcher/缓存/日志 → 事务与并发 → 测试夹具与错误文本”这条主线，选取直接参与这些机制的源码、根目录许可与文档，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录、许可、文档与配置（9 个，44770 字节、971 行）：`LICENSE`、`NOTICE`、`DISCLAIMER`、`README.md`、`go.mod`、`Makefile`、`config/config.go`、`constant/constants.go`、`conformance/README.md`；
  - 模型、断言、约束与错误（7 个，45059 字节、1585 行）：`model/model.go`、`model/assertion.go`、`model/policy.go`、`model/constraint.go`、`model/function.go`、`errors/rbac_errors.go`、`errors/constraint_errors.go`；
  - Enforcer 求值、策略管理与事务（15 个，196319 字节、5997 行）：`enforcer.go`、`enforcer_interface.go`、`internal_api.go`、`management_api.go`、`policy_index.go`、`typed_name.go`、`util_log.go`、`enforcer_context.go`、`enforcer_synced.go`、`enforcer_cached.go`、`enforcer_transactional.go`、`transaction.go`、`transaction_buffer.go`、`transaction_commit.go`、`transaction_conflict.go`；
  - RBAC、Effector、Detector、工具与日志（14 个，132083 字节、4323 行）：`rbac/role_manager.go`、`rbac/context_role_manager.go`、`rbac/default-role-manager/role_manager.go`、`rbac_api.go`、`rbac_api_with_domains.go`、`effector/effector.go`、`effector/default_effector.go`、`detector/detector.go`、`detector/default_detector.go`、`util/builtin_operators.go`、`util/util.go`、`log/logger.go`、`log/default_logger.go`、`log/types.go`；
  - 持久化、适配器、Watcher 与缓存（17 个，38615 字节、1191 行）：`persist/adapter.go`、`persist/adapter_context.go`、`persist/adapter_filtered.go`、`persist/batch_adapter.go`、`persist/update_adapter.go`、`persist/watcher.go`、`persist/watcher_ex.go`、`persist/watcher_update.go`、`persist/dispatcher.go`、`persist/transaction.go`、`persist/cache/cache.go`、`persist/cache/default-cache.go`、`persist/cache/cache_sync.go`、`persist/cache/cache_concurrent.go`、`persist/file-adapter/adapter.go`、`persist/file-adapter/adapter_filtered.go`、`persist/string-adapter/adapter.go`；
  - 测试与示例夹具（28 个，239844 字节、6683 行）：`model/model_test.go`、`model_test.go`、`enforcer_test.go`、`error_test.go`、`enforcer_backslash_test.go`、`enforcer_cached_test.go`、`enforcer_synced_test.go`、`enforcer_context_test.go`、`constraint_test.go`、`rbac/default-role-manager/role_manager_test.go`、`rbac_api_test.go`、`util/builtin_operators_test.go`、`util/util_test.go`、`conformance_test.go`、`examples/basic_model.conf`、`examples/basic_policy.csv`、`examples/rbac_model.conf`、`examples/rbac_policy.csv`、`examples/rbac_with_domains_model.conf`、`examples/rbac_with_domains_policy.csv`、`examples/keymatch_model.conf`、`examples/keymatch_policy.csv`、`examples/ipmatch_model.conf`、`examples/ipmatch_policy.csv`、`examples/priority_model.conf`、`examples/priority_policy.csv`、`examples/rbac_with_deny_model.conf`、`examples/rbac_with_deny_policy.csv`；
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)）：固定提交全树共 338 个文件、2,047,524 字节、87,578 行；本次归档 90 个，未选 248 个。按顶层分布：`conformance` 88 个（`cases/`、`data/`、`typed_names.json` 等）、`examples` 83 个（其余模型与策略夹具）、根目录 53 个（如 `ai_api.go`、`frontend.go`、`frontend_old.go`、`enforcer_pool.go`、`enforcer_distributed.go`、`enforcer_cached_synced.go`、`enforcer_context_interface.go`、`enforcer_context_synced.go`、`rbac_api_context.go`、`rbac_api_synced.go`、`rbac_api_with_domains_context.go`、`rbac_api_with_domains_synced.go`、`go.sum`、`.golangci.yml` 及大量测试）、`persist` 10 个（Context 适配器变体、`adapter_mock.go` 与测试）、`.github` 9 个、`config` 2 个、`util` 2 个、`detector` 1 个。`examples/rbac_with_not_deny_model.conf` 含 CR 字节，已排除，不在 90 个归档内。`enforcer.go:70` 的 `aiConfig AIConfig` 字段所引用的 `AIConfig` 定义在未归档的 `ai_api.go` 中，本专题未臆造其内部实现。
- 测试夹具中已选 `examples/` 下 14 个模型/策略文件与 14 个 Go 测试文件（共 28 个）；其余测试、基准、conformance 数据与 CI/构建配置未复制。所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致。

## 分组体量

共 6 个分组、90 个文件、696,690 字节、20,750 行；单文件最大为 `rbac/default-role-manager/role_manager.go`（42,841 字节，1,412 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、文档与配置 | 9 | 44770 | 971 |
| 模型、断言、约束与错误 | 7 | 45059 | 1585 |
| Enforcer 求值、策略管理与事务 | 15 | 196319 | 5997 |
| RBAC、Effector、Detector、工具与日志 | 14 | 132083 | 4323 |
| 持久化、适配器、Watcher 与缓存 | 17 | 38615 | 1191 |
| 测试与示例夹具 | 28 | 239844 | 6683 |
| 合计 | 90 | 696,690 | 20,750 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>casbin-v3.12.0/<相对路径>`，按路径码点排序；它列出 `casbin-v3.12.0/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,332 字节，其 SHA-256 为 `5befcaeb990f1c2321b7083f9fc1ac717ae81916b5bd874d01f3baa03e3329b2`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；归档与自检脚本位于仓库外工作目录 `sub_casbin/` 与 session 工作区，不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `casbin-v3.12.0/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数，末尾是否有换行符单列）：

### 根目录、许可、文档与配置（9 个）

| 路径（相对 `上游原文/casbin-v3.12.0/`） | 字节 | 行数 | 末尾换行 |
| --- | ---: | ---: | --- |
| `LICENSE` | 12602 | 229 | 是 |
| `NOTICE` | 292 | 8 | 是 |
| `DISCLAIMER` | 552 | 5 | 是 |
| `README.md` | 18807 | 307 | 是 |
| `go.mod` | 196 | 9 | 是 |
| `Makefile` | 919 | 29 | 是 |
| `config/config.go` | 7034 | 277 | 是 |
| `constant/constants.go` | 1270 | 34 | 是 |
| `conformance/README.md` | 3098 | 73 | 是 |

### 模型、断言、约束与错误（7 个）

| 路径（相对 `上游原文/casbin-v3.12.0/`） | 字节 | 行数 | 末尾换行 |
| --- | ---: | ---: | --- |
| `model/model.go` | 11985 | 463 | 是 |
| `model/assertion.go` | 5407 | 204 | 是 |
| `model/policy.go` | 13991 | 482 | 是 |
| `model/constraint.go` | 8132 | 285 | 是 |
| `model/function.go` | 2215 | 69 | 是 |
| `errors/rbac_errors.go` | 1538 | 33 | 是 |
| `errors/constraint_errors.go` | 1791 | 49 | 是 |

### Enforcer 求值、策略管理与事务（15 个）

| 路径（相对 `上游原文/casbin-v3.12.0/`） | 字节 | 行数 | 末尾换行 |
| --- | ---: | ---: | --- |
| `enforcer.go` | 34239 | 1215 | 是 |
| `enforcer_interface.go` | 9675 | 184 | 是 |
| `internal_api.go` | 16068 | 571 | 是 |
| `management_api.go` | 20296 | 506 | 是 |
| `policy_index.go` | 6290 | 222 | 是 |
| `typed_name.go` | 3509 | 115 | 是 |
| `util_log.go` | 5043 | 169 | 是 |
| `enforcer_context.go` | 30496 | 877 | 是 |
| `enforcer_synced.go` | 24854 | 689 | 是 |
| `enforcer_cached.go` | 7052 | 268 | 是 |
| `enforcer_transactional.go` | 3724 | 124 | 是 |
| `transaction.go` | 17278 | 485 | 是 |
| `transaction_buffer.go` | 4575 | 134 | 是 |
| `transaction_commit.go` | 9185 | 301 | 是 |
| `transaction_conflict.go` | 4035 | 137 | 是 |

### RBAC、Effector、Detector、工具与日志（14 个）

| 路径（相对 `上游原文/casbin-v3.12.0/`） | 字节 | 行数 | 末尾换行 |
| --- | ---: | ---: | --- |
| `rbac/role_manager.go` | 4433 | 83 | 是 |
| `rbac/context_role_manager.go` | 2728 | 49 | 是 |
| `rbac/default-role-manager/role_manager.go` | 42841 | 1412 | 是 |
| `rbac_api.go` | 23132 | 736 | 是 |
| `rbac_api_with_domains.go` | 6256 | 204 | 是 |
| `effector/effector.go` | 1280 | 34 | 是 |
| `effector/default_effector.go` | 3052 | 111 | 是 |
| `detector/detector.go` | 1294 | 28 | 是 |
| `detector/default_detector.go` | 4959 | 153 | 是 |
| `util/builtin_operators.go` | 23741 | 805 | 是 |
| `util/util.go` | 10802 | 474 | 是 |
| `log/logger.go` | 1240 | 29 | 是 |
| `log/default_logger.go` | 4317 | 142 | 是 |
| `log/types.go` | 2008 | 63 | 是 |

### 持久化、适配器、Watcher 与缓存（17 个）

| 路径（相对 `上游原文/casbin-v3.12.0/`） | 字节 | 行数 | 末尾换行 |
| --- | ---: | ---: | --- |
| `persist/adapter.go` | 3836 | 122 | 是 |
| `persist/adapter_context.go` | 1906 | 42 | 是 |
| `persist/adapter_filtered.go` | 1221 | 32 | 是 |
| `persist/batch_adapter.go` | 1283 | 29 | 是 |
| `persist/update_adapter.go` | 1470 | 30 | 是 |
| `persist/watcher.go` | 1467 | 32 | 是 |
| `persist/watcher_ex.go` | 2296 | 43 | 是 |
| `persist/watcher_update.go` | 1389 | 29 | 是 |
| `persist/dispatcher.go` | 1838 | 36 | 是 |
| `persist/transaction.go` | 2410 | 61 | 是 |
| `persist/cache/cache.go` | 1557 | 42 | 是 |
| `persist/cache/default-cache.go` | 1821 | 72 | 是 |
| `persist/cache/cache_sync.go` | 1970 | 89 | 是 |
| `persist/cache/cache_concurrent.go` | 3061 | 113 | 是 |
| `persist/file-adapter/adapter.go` | 4293 | 157 | 是 |
| `persist/file-adapter/adapter_filtered.go` | 3960 | 159 | 是 |
| `persist/string-adapter/adapter.go` | 2837 | 103 | 是 |

### 测试与示例夹具（28 个）

| 路径（相对 `上游原文/casbin-v3.12.0/`） | 字节 | 行数 | 末尾换行 |
| --- | ---: | ---: | --- |
| `model/model_test.go` | 4528 | 164 | 是 |
| `model_test.go` | 36070 | 834 | 是 |
| `enforcer_test.go` | 30819 | 835 | 是 |
| `error_test.go` | 9068 | 357 | 是 |
| `enforcer_backslash_test.go` | 6014 | 180 | 是 |
| `enforcer_cached_test.go` | 5851 | 170 | 是 |
| `enforcer_synced_test.go` | 21384 | 537 | 是 |
| `enforcer_context_test.go` | 6647 | 235 | 是 |
| `constraint_test.go` | 7743 | 336 | 是 |
| `rbac/default-role-manager/role_manager_test.go` | 20681 | 620 | 是 |
| `rbac_api_test.go` | 35454 | 930 | 是 |
| `util/builtin_operators_test.go` | 31820 | 772 | 是 |
| `util/util_test.go` | 11797 | 288 | 是 |
| `conformance_test.go` | 9368 | 295 | 是 |
| `examples/basic_model.conf` | 194 | 11 | 否 |
| `examples/basic_policy.csv` | 42 | 2 | 否 |
| `examples/rbac_model.conf` | 223 | 14 | 否 |
| `examples/rbac_policy.csv` | 121 | 5 | 否 |
| `examples/rbac_with_domains_model.conf` | 261 | 14 | 否 |
| `examples/rbac_with_domains_policy.csv` | 173 | 6 | 否 |
| `examples/keymatch_model.conf` | 212 | 11 | 否 |
| `examples/keymatch_policy.csv` | 165 | 7 | 否 |
| `examples/ipmatch_model.conf` | 201 | 11 | 否 |
| `examples/ipmatch_policy.csv` | 59 | 2 | 否 |
| `examples/priority_model.conf` | 223 | 14 | 否 |
| `examples/priority_policy.csv` | 287 | 12 | 否 |
| `examples/rbac_with_deny_model.conf` | 260 | 14 | 否 |
| `examples/rbac_with_deny_policy.csv` | 179 | 7 | 否 |

### 无末尾换行文件（14 个，按原始字节保留）

以下 14 个文件在固定提交中本身没有末尾换行符，归档按原始字节保留，未补换行；其余 76 个归档文件以 LF 结尾。不得把这 14 个文件与其余文件混同描述为统一带末尾换行，也不得为统一格式而追加换行，否则 SHA-256 将与清单不符：

- `examples/basic_model.conf`（194 字节、11 行，末尾无换行符）
- `examples/basic_policy.csv`（42 字节、2 行，末尾无换行符）
- `examples/rbac_model.conf`（223 字节、14 行，末尾无换行符）
- `examples/rbac_policy.csv`（121 字节、5 行，末尾无换行符）
- `examples/rbac_with_domains_model.conf`（261 字节、14 行，末尾无换行符）
- `examples/rbac_with_domains_policy.csv`（173 字节、6 行，末尾无换行符）
- `examples/keymatch_model.conf`（212 字节、11 行，末尾无换行符）
- `examples/keymatch_policy.csv`（165 字节、7 行，末尾无换行符）
- `examples/ipmatch_model.conf`（201 字节、11 行，末尾无换行符）
- `examples/ipmatch_policy.csv`（59 字节、2 行，末尾无换行符）
- `examples/priority_model.conf`（223 字节、14 行，末尾无换行符）
- `examples/priority_policy.csv`（287 字节、12 行，末尾无换行符）
- `examples/rbac_with_deny_model.conf`（260 字节、14 行，末尾无换行符）
- `examples/rbac_with_deny_policy.csv`（179 字节、7 行，末尾无换行符）

## 引用与未执行声明

- 需要按行号核对源码时，从 `casbin-v3.12.0/<路径>` 打开对应归档文件；专题主文、五篇注释与检测映射中的行号均以本固定提交为准。归档只包含选定的 90 个文件，未归档模块内部实现与行号不在本专题结论范围内。
- 引用入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[SHA256SUMS.txt](SHA256SUMS.txt) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/Casbin策略求值与匹配边界.md)。
- 本目录仅做静态阅读、静态源码与文档归档，未安装、未编译、未构建、未运行 Casbin、Go 工具链、任何示例或测试/求值/诊断命令，未执行、未实测任何 Casbin 行为，也没有从上游内容 URL 下载任何额外资源。本 README 与 `SHA256SUMS.txt` 的核对仅为文件字节与 SHA-256 计算。

<!-- kb-navigation:start -->

- [casbin-v3.12.0/](casbin-v3.12.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
