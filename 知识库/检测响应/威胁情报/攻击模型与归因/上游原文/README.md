# 上游原文说明：APT 追踪与归因结构化字段

本目录为 [APT追踪与归因.md](../APT追踪与归因.md) 的上游原文归档，取得日期 2026-12-24。文件逐字节复制自固定提交，未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（`<hash>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 来源项目：`oasis-open/cti-stix2-json-schemas`，来源 <https://github.com/oasis-open/cti-stix2-json-schemas>，固定提交 `9af1db41b7b86c06324f899649ae83480134f66e`（depth 1 克隆 HEAD）。
- 许可：BSD-3-Clause 风格（[LICENSE](cti-stix2-json-schemas/LICENSE)，Copyright (c) [2016], OASIS Open；要求保留版权与免责声明）。**独立归档，不并入自写 MIT 内容。**
- 关联公开数据（仅核对结构与行号，未复制含归属结论的活动正文）：`mitre/cti` 标签 `ATT&CK-v20.2`（提交 `136ba750978a18886b2b64903ee4190d8472b910`）与 `mitre-attack/attack-stix-data` 标签 `v20.2`（提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`），许可 MITRE ATT&CK 许可。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `cti-stix2-json-schemas/LICENSE` | 上游许可原文。 |
| `cti-stix2-json-schemas/schemas/common/core.json` | `confidence`（0–100 整数）等公共属性定义。 |
| `cti-stix2-json-schemas/schemas/sdos/threat-actor.json` | 威胁主体 SDO 字段与开放词表定义。 |
| `cti-stix2-json-schemas/schemas/sdos/intrusion-set.json` | 入侵集合 SDO 字段定义。 |
| `cti-stix2-json-schemas/schemas/sdos/campaign.json` | 活动 SDO 字段定义。 |
| `cti-stix2-json-schemas/schemas/sdos/report.json` | 报告 SDO 与 `object_refs` 关联字段定义。 |
| `cti-stix2-json-schemas/schemas/sros/relationship.json` | `relationship_type`、`source_ref`、`target_ref` 与时间窗定义。 |

## 复验与限制

- 在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为 `9af1db41b7b86c06324f899649ae83480134f66e`。
- 归档仅含 STIX 2.1 规范 JSON Schema，不含任何真实 IOC、真实目标或政治归因结论；未在本机开展归因调查或采集真实告警。
