# 上游原文：容器运行时检测

本目录保存 [容器运行时检测](../README.md) 引用的上游原文副本，原文与补写分开；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 2026-12-24，方式均为 `git clone --depth 1 --filter=blob:none --sparse` 后按路径稀疏检出。

| 项目目录 | 来源 URL | 固定 commit | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `falco-rules/` | https://github.com/falcosecurity/rules | `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428` | Apache-2.0（`LICENSE`） | `rules/falco_rules.yaml`（`Detect release_agent File Container Escapes`、`Debugfs Launched in Privileged Container`、`PTRACE attached to process` 等稳定规则）；`rules/falco-incubating_rules.yaml`（`Change thread namespace`、`Change namespace privileges via unshare`、`Launch Privileged Container`、`Mount Launched in Privileged Container`、`Contact cloud metadata service from container` 等孵化规则）；`registry.yaml`（规则包与版本登记） |
| `moby/` | https://github.com/moby/moby | `4a555486e7a70eed2330c516d68953c5a9898b34` | Apache-2.0（`LICENSE`） | `daemon/seccomp_linux.go`（`WithSeccomp` 与默认/自定义 seccomp 配置加载分支）；`daemon/oci_linux.go`（Linux OCI 规范生成与特权/能力配置入口） |

适用条件：上游规则为通用规则集，用于推导自写规则与误报语料；上线前须按现场内核、容器运行时和资产基线回归，原文未修改。
