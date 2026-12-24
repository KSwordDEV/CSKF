# 上游原文归档说明（AdminSDHolder / DSRM 域内持久化）

本目录保存本专题静态核对所引用的 Microsoft 官方公开文档真实文件副本，仅用于离线核对与引用；未改写原文。取得日期 **2026-12-24**，来源为 GitHub 公开仓库 `MicrosoftDocs/windowsserverdocs` 默认分支浅克隆，固定提交 `db40d428522dcc1565f485823e927190b391ca67`（无 tag，按固定提交归档）。

| 文件 | 说明 |
| --- | --- |
| [MicrosoftDocs-windowsserverdocs/LICENSE](MicrosoftDocs-windowsserverdocs/LICENSE) | 许可文本（CC BY 4.0） |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/security-best-practices/Appendix-C--Protected-Accounts-and-Groups-in-Active-Directory.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/security-best-practices/Appendix-C--Protected-Accounts-and-Groups-in-Active-Directory.md) | 受保护账户与组清单、AdminSDHolder 模板、SDProp 默认 60 分钟同步与 `AdminSDProtectFrequency` |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/How-to-Configure-Protected-Accounts.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/How-to-Configure-Protected-Accounts.md) | 受保护账户配置与 PAW 管理账户分离建议 |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/Appendix-L--Events-to-Monitor.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/Appendix-L--Events-to-Monitor.md) | 需监控的 AD 事件清单（含 4662、4738 等） |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-policy-settings.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-policy-settings.md) | Windows LAPS 策略设置，含 `ADBackupDSRMPassword` 与加密前提 |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/security/credentials-protection-and-management/protected-users-security-group.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/security/credentials-protection-and-management/protected-users-security-group.md) | Protected Users 安全组说明 |

来源 URL：https://github.com/MicrosoftDocs/windowsserverdocs ；固定提交以本地浅克隆 `git rev-parse HEAD` 核验，临时克隆位于 `work/20261223-orchestrator/tmp/b05/` 且不入库。排除全部图片、嵌套 includes 与其余 AD DS 页面。

## 许可边界

上游文档为 **CC BY 4.0，非 MIT 许可**：**独立归档，不并入自写 MIT 内容**；再分发须保留 `LICENSE` 与文档头部署名/许可说明，本库不作法律解释。

## 校验

6 个文件的 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，路径相对本目录（形如 `MicrosoftDocs-windowsserverdocs/LICENSE`）。所有文件均小于 5 MB，未运行任何域操作或检测查询。

<!-- kb-navigation:start -->

- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
