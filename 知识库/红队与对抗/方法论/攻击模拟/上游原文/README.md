# 上游原文说明：攻击模拟方法

本目录为 [攻击模拟/README.md](../README.md) 的上游原文归档，取得日期 2026-12-24。归档只含纯文本源码、测试 YAML、Navigator 图层与许可，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（6 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- Atomic Red Team：<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（`git clone --depth 1` 默认分支 HEAD，2026-12-24）。许可：MIT（[`atomic-red-team/LICENSE.txt`](atomic-red-team/LICENSE.txt)，`Copyright (c) 2018 Red Canary, Inc.`）。
- MITRE CALDERA：不在本目录重复归档，同库已有 [评估/上游原文/CALDERA](../../评估/上游原文/CALDERA/)（提交 `8c9808b888bb913323976ef8a1ecca18cd482945`，Apache-2.0，见 [评估/上游原文/README.md](../../评估/上游原文/README.md)）。
- MITRE Engenuity ATT&CK Evaluations 公开站点：<https://attackevals.mitre.org/>、<https://www.mitre.org/focus-areas/cybersecurity/attack-evaluations>，2026-12-24 抓取时分别返回 TLS 握手失败与 HTTP 403，**上游原文未取得**，本目录不伪造页面、版本或评测数据。
- 归档边界：Atomic Red Team 仓库约 1,397 个文件，仅复制本主题直接引用的 3 个测试定义、1 个 Navigator 图层示例、README 与 LICENSE；未复制二进制、`ExternalPayloads` 下载物、巨型索引（最大单文件 6.7 MB）与 git 元数据。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `atomic-red-team/LICENSE.txt` | MIT 许可原文。 |
| `atomic-red-team/README.md` | 项目定位、映射 ATT&CK 的测试库说明与获取入口。 |
| `atomic-red-team/atomics/T1059/T1059.yaml` | 单一原子测试的最简结构：`attack_technique`、`display_name`、`atomic_tests`、依赖检查、输入参数、执行器。 |
| `atomic-red-team/atomics/T1059.001/T1059.001.yaml` | 子技术 PowerShell 用例集合：多测试、下载依赖、`cleanup_command` 与提权要求示例。 |
| `atomic-red-team/atomics/T1003/T1003.yaml` | 凭据访问用例：`cleanup_command` 撤销注册表/文件改动、`elevation_required` 示例。 |
| `atomic-red-team/atomics/Indexes/Attack-Navigator-Layers/art-navigator-layer.json` | ATT&CK Navigator 图层示例，用于核对技术覆盖着色格式。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为上述提交号。
- 未安装 Invoke-Atomic、未运行 CALDERA 或任何原子测试，未执行 YAML 内命令；正文只做静态摘录与方法论补写，不得把上游测试字段写成靶场实测。
