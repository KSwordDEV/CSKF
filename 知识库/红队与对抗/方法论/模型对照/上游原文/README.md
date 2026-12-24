# 上游原文说明：攻击模型逐项对照

本目录为 [模型映射.md](../模型映射.md) 的上游原文归档，取得时间 2026-12-24。逐字节保存官方 PDF、HTML 与 PTES 原文文件，用于离线核对阶段名称、定义与条款；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（7 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源、版本与许可

| 项目/文档 | 来源 URL | 版本/标识 | 许可与归档边界 |
| --- | --- | --- | --- |
| Lockheed Martin CKC | <https://www.lockheedmartin.com/content/dam/lockheed-martin/rms/documents/cyber/Gaining_the_Advantage_Cyber_Kill_Chain.pdf>；入口 <https://www.lockheedmartin.com/en-us/capabilities/cyber/cyber-kill-chain.html> | 2015-06 白皮书（PDF 13 页，SHA-256 83991409…） | 版权归 Lockheed Martin，未声明开放内容许可；独立归档，不并入自写 MIT 内容 |
| Unified Kill Chain | <https://www.unifiedkillchain.com/assets/The-Unified-Kill-Chain.pdf>；站点 <https://www.unifiedkillchain.com/> | 2023-02-23 白皮书（PDF 18 页，SHA-256 AAA0059A…） | 版权归 Paul Pols，未声明开放内容许可；独立归档，不并入自写 MIT 内容 |
| PTES 原文镜像 `pentest-standard/docs` | <https://github.com/pentest-standard/docs>；原站点 <http://pentest-standard.org> | commit `48d01db07d3c690326d9729f7c5db0bd03bd99b9` | GNU Free Documentation License 1.2（见 `PTES-docs/LICENSE-GFDL-1.2`）；独立归档，不并入自写 MIT 内容 |

ATT&CK 15 战术部分未重复归档，引用库内 `../../../../方法论/ATT&CK/上游原文/`（`mitre-attack/attack-stix-data` 标签 `v20.2`，提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`，MITRE ATT&CK 许可）。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `LockheedMartin-CKC/CKC.pdf` | 7 阶段名称、p3 断链表述、p4–p10 攻击者/防守者动作原文。 |
| `LockheedMartin-CKC/cyber-kill-chain.html` | 官方入口页面，含 PDF 链接与 CKC 定位说明。 |
| `UnifiedKillChain/UKC.pdf` | p1 18 阶段编号表、p5 设计来源表、p6–p9 In/Through/Out 三段与循环说明。 |
| `UnifiedKillChain/unifiedkillchain.html` | 官方站点页面，含 Getting In / Hacking Through / Taking It Out 三段概览。 |
| `PTES-docs/Main_Page` | `:3` 七节总述、`:5` v1.0 与 levels 说明、`:8-14` 七阶段清单。 |
| `PTES-docs/README.md` | 非官方镜像说明与 GFDL-1.2 复制声明。 |
| `PTES-docs/LICENSE-GFDL-1.2` | PTES 原文许可全文。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash -Algorithm SHA256` 逐项比对。
- HTML 中的脚本与外部资源未执行，仅作离线文字核对；PDF 按页码引用，正文只摘录定义与阶段表，不把模型阶段当作可直接执行的攻击步骤。
