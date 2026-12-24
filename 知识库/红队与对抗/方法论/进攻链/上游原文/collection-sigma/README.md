# 上游原文说明：Sigma 收集与暂存检测规则

- 规则来源：<https://github.com/SigmaHQ/sigma>，固定提交 `7e5653f48a85fd2e12f79f2ead7451776e49dce0`，取得时间 2026-12-24（`git clone --depth 1`）。
- 许可说明文本来源：<https://github.com/SigmaHQ/Detection-Rule-License>，固定提交 `bcbdc605172d00390572cd774ba395ec9e975dfc`，文件 `LICENSE.Detection.Rules.md`。
- 许可：SigmaHQ 仓库规则采用 **Detection Rule License (DRL) 1.1**（Sigma 规格本身为 Public Domain，见 [LICENSE.SigmaHQ](LICENSE.SigmaHQ)；DRL 1.1 全文见 [LICENSE.Detection.Rules.md](LICENSE.Detection.Rules.md)）。**非 MIT 许可：独立归档，不并入自写 MIT 内容**。
- DRL 1.1 适用条件：
  - 分享规则（含修改版）时须保留规则内的 `author` 署名、规则集或具体规则的 URI 超链接，并注明采用 DRL 且尽可能附上 DRL 全文或链接。
  - 在数据上运行规则时，基于匹配产生的告警消息须保留规则内的 `author` 署名。主文档引用时保留作者字段与规则 ID。
- 校验：`SHA256SUMS.txt` 含 6 条规则与 2 份许可说明。

## 文件说明

- `rules/windows/powershell/powershell_classic/posh_pc_susp_zip_compress.yml`
- `rules/windows/process_creation/proc_creation_win_7zip_exfil_dmp_files.yml`
- `rules/linux/process_creation/proc_creation_lnx_clipboard_collection.yml`
- `rules/windows/powershell/powershell_script/posh_ps_capture_screenshots.yml`
- `rules/cloud/m365/threat_management/microsoft365_pst_export_alert.yml`
- `rules/cloud/azure/identity_protection/azure_identity_protection_inbox_forwarding_rule.yml`
