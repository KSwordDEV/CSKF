# 上游原文（BlackLotus 与 dbx 撤销）

本目录保存 R-DEEP-054 所引用的上游原文与官方公开文档，取得时间 2026-12-24。原文与补写分开；本库自写内容采用 MIT，第三方材料按各自许可独立归档，不并入自写 MIT 内容。

## 开源仓库

- 来源：`microsoft/secureboot_objects`，https://github.com/microsoft/secureboot_objects
- 固定提交：`81b51ff1a4bcbba9f61464df6c2d9413b86f687d`（无 tag，取 2026-12-24 的 main HEAD）
- 许可：BSD-2-Clause-Patent（见 `microsoft-secureboot_objects/License.txt`）
- 文件说明：
  - `microsoft-secureboot_objects/Readme.md`：KEK/DB/DBX 发布形式与语义化版本说明。
  - `microsoft-secureboot_objects/PostSignedObjects/Readme.md`：DB2024/DBX2024 与 PCA 2011 撤销、SVN 及误刷导致不可启动的警示。

## 官方公开文档（HTML 原文，未转写）

| 文件 | 原始 URL | 抓取日期 | 许可与条件 |
| --- | --- | --- | --- |
| `文档/KB5025885.html` | https://support.microsoft.com/en-us/topic/kb5025885-how-to-manage-the-windows-boot-manager-revocations-for-secure-boot-changes-associated-with-cve-2023-24932-41a975df-beb2-40c1-99a3-b3ff139f832d | 2026-12-24 | Microsoft 文档使用条款，仅作引用与离线查阅，独立归档 |
| `文档/KB5016061.html` | https://support.microsoft.com/en-us/topic/kb5016061-secure-boot-db-and-dbx-variable-update-events-37e47cf8-608b-4a87-8175-bdead630eb69 | 2026-12-24 | 同上 |
| `文档/OEM-SecureBoot.html` | https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-secure-boot | 2026-12-24 | 同上 |

MSRC 博客页面（`msrc.microsoft.com` 的 BlackLotus/CVE-2023-24932 指引）为 JavaScript 渲染页，抓取所得仅为空壳导航，未作为原文存档；相关结论改以 KB5025885 中的官方表述为准。

## 校验

`SHA256SUMS.txt` 列出本目录全部已复制/抓取文件，格式为 `<SHA256>  <相对路径>`；校验命令在 `上游原文` 目录内执行 `Get-FileHash` 或 `sha256sum -c SHA256SUMS.txt`。
