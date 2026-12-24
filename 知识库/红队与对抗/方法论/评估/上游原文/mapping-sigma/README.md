# 上游原文说明：Sigma 规则族与 ATT&CK 标签映射示例（覆盖映射用）

- 来源：<https://github.com/SigmaHQ/sigma>，固定提交 `7e5653f48a85fd2e12f79f2ead7451776e49dce0`，取得时间 2026-12-24。
- 许可：规则采用 **Detection Rule License (DRL) 1.1**（见 [LICENSE.SigmaHQ](LICENSE.SigmaHQ) 与 [LICENSE.Detection.Rules.md](LICENSE.Detection.Rules.md)，后者来自 `Detection-Rule-License` 仓库提交 `bcbdc605172d00390572cd774ba395ec9e975dfc`）。**非 MIT：独立归档，不并入自写 MIT 内容**。使用或分享时保留 `author`、`id`/URI 与 DRL 说明。

## 文件说明

前四个文件通过 `related` 字段互相引用（`71ff406e-...`、`daf7eb81-...`、`b7a3c9a3-...`、`85a8e5ba-...`），并都在 `references` 指向 Atomic Red Team `T1074.001`，是「ATT&CK ↔ Atomic ↔ Sigma 多 logsource 规则族」的直接实例；第五个映射 `T1486` 与文件重命名遥测，第六个展示 `service: sysmon` + `EventID: 16` 的直接事件 ID 匹配：

- `rules/windows/powershell/powershell_classic/posh_pc_susp_zip_compress.yml`
- `rules/windows/powershell/powershell_module/posh_pm_susp_zip_compress.yml`
- `rules/windows/powershell/powershell_script/posh_ps_susp_zip_compress.yml`
- `rules/windows/process_creation/proc_creation_win_powershell_zip_compress.yml`
- `rules/windows/file/file_rename/file_rename_win_ransomware.yml`
- `rules/windows/sysmon/sysmon_config_modification.yml`
