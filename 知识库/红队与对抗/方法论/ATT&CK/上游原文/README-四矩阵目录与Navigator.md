# 上游原文说明：ATT&CK 四矩阵目录与 Navigator layer v4.5

本目录为 [四矩阵目录.md](../四矩阵目录.md) 的上游原文归档，取得日期 2026-12-24。文件逐字节复制自固定版本，未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（`<hash>  <相对路径>` 两空格分隔，本文件条目与 Defense Impairment 专题共用一份校验清单）。

## 固定版本、来源与许可

- 结构化数据：`mitre-attack/attack-stix-data`，来源 <https://github.com/mitre-attack/attack-stix-data>，标签 `v20.2`，提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`。版本对照另静态核对 `v18.1`（`7ad8a86f41edc91dd37de0487b0c2f44ae3a3af7`）与 `v19.2`（`6cda5ad8462c79e14fbb872f4e09059b18e0cfc4`）。许可 MITRE ATT&CK 许可（[LICENSE.txt](attack-stix-data-v20.2/LICENSE.txt)，要求复现 MITRE 版权与许可声明），**独立归档，不并入自写 MIT 内容**。
- Navigator 规范：`mitre-attack/attack-navigator`，来源 <https://github.com/mitre-attack/attack-navigator>，提交 `a7496a7a5a1e70c4fee64342a81bf1cc6388e55f`（`nav-app/package.json` 版本 `5.3.2`）。许可 Apache-2.0（[LICENSE.txt](attack-navigator/LICENSE.txt)），**独立归档，不并入自写 MIT 内容**。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `attack-stix-data-v20.2/LICENSE.txt` | MITRE ATT&CK 许可原文。 |
| `attack-stix-data-v20.2/README.md` | 上游仓库说明与版本口径。 |
| `attack-stix-data-v20.2/index.md` | 各矩阵与版本索引说明。 |
| `attack-navigator/LICENSE.txt` | Apache-2.0 许可原文。 |
| `attack-navigator/layers/spec/v4.5/layerformat.md` | Navigator layer v4.5 JSON 字段规范与示例。 |
| `attack-navigator/nav-app/src/app/classes/filter.ts` | Navigator 5.3.2 过滤器平台字段反序列化与旧平台名向后兼容映射（`:81-103`）。 |

## 排除说明与复验

- `enterprise-attack/enterprise-attack.json` 在 v20.2 为 55,674,127 字节、`ics-attack/ics-attack.json` 为 5,293,527 字节、`mobile-attack/mobile-attack.json` 为 6,144,331 字节，均超过单文件 5 MB 上限，未复制；正文中的战术 ID、技术 ID、平台集合与改号映射均从上述固定提交的同名 STIX 文件静态读取并摘录。
- 在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> describe --tags --exact-match`（attack-stix-data）应为 `v20.2`，`git -C <克隆目录> rev-parse HEAD`（attack-navigator）应为 `a7496a7a5a1e70c4fee64342a81bf1cc6388e55f`。
- 未在本机启动 Navigator，layer 示例中的评分仅作字段结构示意。
