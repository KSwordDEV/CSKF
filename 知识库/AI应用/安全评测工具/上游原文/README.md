# 上游原文说明：AI 评测工具（garak、promptfoo、PyRIT）

本目录归档 [安全评测工具](../README.md) 引用的三个开源评测框架原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `NVIDIA-garak/` | `NVIDIA/garak`，<https://github.com/NVIDIA/garak> | `c4f36935c6420af192cd3668bb9b785e8284653d` | Apache-2.0（`LICENSE`） | 独立归档，不并入自写 MIT 内容；CLI/报告结构以固定提交为准 |
| `promptfoo/` | `promptfoo/promptfoo`，<https://github.com/promptfoo/promptfoo> | `48d7fa5a499cc085656485c9461fc1e28ec352ba` | MIT（`LICENSE`，Copyright (c) Promptfoo 2025） | 独立归档，不并入自写 MIT 内容；配置与输出键名以固定提交为准 |
| `microsoft-PyRIT/` | `microsoft/PyRIT`，<https://github.com/microsoft/PyRIT> | `1bc779fe7994e98c75fdad55d2de66d52e50421c` | MIT（`LICENSE`，Copyright (c) Microsoft Corporation） | 独立归档，不并入自写 MIT 内容；Scanner/配置语义以固定提交为准 |

## 文件说明

- `NVIDIA-garak/`：`LICENSE`、`README.md`、`garak/cli.py`（命令行入口、报告与配置参数装配）、`garak/report.py`（评测结果汇总/评分与报告协议）。
- `promptfoo/`：`LICENSE`、`README.md`、`site/docs/red-team/index.md`（红队评测与插件组织）、`site/docs/configuration/outputs.md`（输出文件与报告格式配置）。
- `microsoft-PyRIT/`：`LICENSE`、`README.md`、`doc/scanner/0_scanner.md`（Scenario/Target/Configuration 三要素、`pyrit_scan`/`pyrit_shell` 与 `--datasets`）、`doc/getting_started/configuration.md`（目标与评分器配置）。

## 排除范围与校验

未复制各框架的 `vendor/`、依赖锁文件、模型权重、数据集与测试夹具；未安装或运行任何工具。相关越狱探针与 Unicode 检测源码分别归档在 [越狱技术族](../../越狱技术族/上游原文/README.md) 与 [AI数据外泄](../../AI数据外泄/上游原文/README.md)，未重复复制。单文件均小于 5 MB。

复验方式：在本目录运行 `sha256sum -c SHA256SUMS.txt`，或逐文件对照 [SHA256SUMS.txt](SHA256SUMS.txt)。
