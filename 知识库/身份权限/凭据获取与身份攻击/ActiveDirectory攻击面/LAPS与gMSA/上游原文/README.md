# 上游原文归档说明（Windows LAPS 与 gMSA 凭据管理）

本目录保存本专题静态核对所引用的 Microsoft 官方公开文档真实文件副本，仅用于离线核对与引用；未改写原文。取得日期 **2026-12-24**，来源为 GitHub 公开仓库 `MicrosoftDocs/windowsserverdocs` 默认分支浅克隆，固定提交 `db40d428522dcc1565f485823e927190b391ca67`（无 tag，按固定提交归档）。

| 文件 | 说明 |
| --- | --- |
| [MicrosoftDocs-windowsserverdocs/LICENSE](MicrosoftDocs-windowsserverdocs/LICENSE) | 许可文本（CC BY 4.0） |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-concepts-overview.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-concepts-overview.md) | Windows LAPS 架构、后台轮询周期、`laps.dll`/`lapscsp.dll`/`lapspsh.dll`、旋转触发与 DSRM 备份 |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-technical-reference.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-technical-reference.md) | AD 架构扩展与权限：`msLAPS-Password`、`msLAPS-EncryptedPassword`、`msLAPS-PasswordExpirationTime`、`SearchFlags: 904` |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md) | `Microsoft/Windows/LAPS/Operational` 通道与 10003/10004/10005/10021 等关键事件 |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/group-managed-service-accounts-overview.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/group-managed-service-accounts-overview.md) | gMSA 与 KDS（`kdssvc.dll`）密码派生、成员主机获取当前与前一个密码值、Kerberos 加密类型 |
| [MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/manage-group-managed-service-accounts.md](MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/manage-group-managed-service-accounts.md) | `New-ADServiceAccount`、`PrincipalsAllowedToRetrieveManagedPassword`、KDS 根密钥（事件 4004）与前提条件 |

来源 URL：https://github.com/MicrosoftDocs/windowsserverdocs ；固定提交以本地浅克隆 `git rev-parse HEAD` 核验，临时克隆位于 `work/20261223-orchestrator/tmp/b05/` 且不入库。排除全部图片、嵌套 includes、旧版 MSP LAPS 独立安装包与其余页面。

## 许可边界

上游文档为 **CC BY 4.0，非 MIT 许可**：**独立归档，不并入自写 MIT 内容**；再分发须保留 `LICENSE` 与文档头部署名/许可说明，本库不作法律解释。

## 校验

6 个文件的 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，路径相对本目录（形如 `MicrosoftDocs-windowsserverdocs/LICENSE`）。所有文件均小于 5 MB，未运行任何域操作或检测查询。

<!-- kb-navigation:start -->

- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
