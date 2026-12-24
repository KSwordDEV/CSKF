# 上游原文说明：DLP 规避观测

本目录为 [DLP规避观测.md](../DLP规避观测.md) 的上游原文归档，取得日期 2026-12-24。文件逐字节复制自固定提交，未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（`<hash>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 来源项目：`redcanaryco/atomic-red-team`，来源 <https://github.com/redcanaryco/atomic-red-team>，固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（无 tag，depth 1 克隆 HEAD）。
- 许可：MIT（[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)，Copyright (c) 2018 Red Canary, Inc.）。**独立归档，不并入自写 MIT 内容。**
- 排除说明：未复制 `bin/` 二进制、压缩包、xlsm 宏文件与大于 5 MB 的文件；`T1567.002.yaml` 含上游示例账号与口令字段，未纳入归档，避免与真实凭据混淆。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `AtomicRedTeam/atomics/T1027/T1027.yaml` | T1027 测试 #5（VBA 宏经邮件外发）与 #6（VBA 宏经 HTTP POST）、Base64 解码、Unicode 命令行与压缩 JScript 定义。 |
| `AtomicRedTeam/atomics/T1027.013/T1027.013.yaml` | 编码/加密文件与口令压缩包解压执行测试定义（EICAR 测试串、zip 口令参数）。 |
| `AtomicRedTeam/atomics/T1027.018/T1027.018.yaml` | 不可见 Unicode（U+200B/U+200C/U+200D）文件名、环境变量与二进制名伪装测试定义。 |
| `AtomicRedTeam/atomics/T1048/T1048.yaml` | 压缩/加密管道与 DNS 分块隧道测试定义，用于分块与低慢外传观测。 |
| `AtomicRedTeam/LICENSE.txt` | 上游 MIT 许可原文。 |

## 复验与限制

- 在本目录执行 `sha256sum -c SHA256SUMS.txt` 可核对复制文件；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`。
- 上游测试定义仅作静态摘录，未在本机执行任何命令；ASCII smuggling 的 Unicode Tags 定义另见库内 [AI 数据外泄 README](../../../AI应用/AI数据外泄/README.md) 的上游归档。
