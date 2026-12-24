# 上游原文说明：Atomic Red Team 收集/暂存测试定义

- 来源：<https://github.com/redcanaryco/atomic-red-team>，固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（`git clone --depth 1` 后 `git rev-parse HEAD`），取得时间 2026-12-24。
- 许可：MIT License（全文见 [LICENSE.txt](LICENSE.txt)）。第三方原文**独立归档，不并入自写 MIT 内容**。
- 校验：`SHA256SUMS.txt` 覆盖 4 个 YAML 与 `LICENSE.txt`，路径相对本目录。

## 文件说明

| 相对路径 | 内容 | 上游仓库内原始路径 |
| --- | --- | --- |
| `LICENSE.txt` | MIT 许可证 | `LICENSE.txt` |
| `atomics/T1074.001/T1074.001.yaml` | `T1074.001` 测试定义（`input_arguments`、`executor.command`、`cleanup_command`） | `atomics/T1074.001/T1074.001.yaml` |
| `atomics/T1560.001/T1560.001.yaml` | `T1560.001` 测试定义（`input_arguments`、`executor.command`、`cleanup_command`） | `atomics/T1560.001/T1560.001.yaml` |
| `atomics/T1115/T1115.yaml` | `T1115` 测试定义（`input_arguments`、`executor.command`、`cleanup_command`） | `atomics/T1115/T1115.yaml` |
| `atomics/T1113/T1113.yaml` | `T1113` 测试定义（`input_arguments`、`executor.command`、`cleanup_command`） | `atomics/T1113/T1113.yaml` |

## 使用限制

YAML 内部分测试默认从 `raw.githubusercontent.com` 拉取脚本或写入 `%TEMP%` 以外的路径，**不得在生产或未授权主机直接执行**；主文档仅引用特定测试段并标注行号与安全替代条件，未在本机执行任何测试。
