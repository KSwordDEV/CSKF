# 上游原文归档说明（凭据重用）

本目录保存凭据跨系统重用、撞库与喷洒专题引用的上游文件副本，仅用于离线核对与引用。取得日期 **2026-12-24**；未改写上游内容；归档文件均小于 5 MB。

## 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- | --- |
| `DomainPasswordSpray/` | dafthack/DomainPasswordSpray；https://github.com/dafthack/DomainPasswordSpray | `7c4b3ea421facc264a4898199f4fabb5697bda00`（2024-07-11） | 仓库根 `LICENSE` 为 MIT（[LICENSE](DomainPasswordSpray/LICENSE)）；脚本头注写 `License: BSD 3-Clause`，两处声明不一致 | `README.md`、`DomainPasswordSpray.ps1`、`LICENSE` |
| `OWASP-CheatSheetSeries/` | OWASP/CheatSheetSeries；https://github.com/OWASP/CheatSheetSeries | `43afc3e61edbd454d7ac72597a95602bd13d16f0`（2026-12-23） | CC-BY-SA-4.0（[LICENSE.md](OWASP-CheatSheetSeries/LICENSE.md)） | `cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.md`、`Authentication_Cheat_Sheet.md`、`Multifactor_Authentication_Cheat_Sheet.md`、`LICENSE.md` |
| `sigma/` | SigmaHQ/sigma；https://github.com/SigmaHQ/sigma | `7e5653f48a85fd2e12f79f2ead7451776e49dce0`（2026-12-22） | DRL-1.1（[LICENSE](sigma/LICENSE)） | `rules/cloud/azure/identity_protection/azure_identity_protection_password_spray.yml`、`rules/cloud/azure/signin_logs/azure_account_lockout.yml`、`rules/windows/process_creation/proc_creation_win_dsacls_password_spray.yml`、`LICENSE` |

OWASP 文本为 CC-BY-SA-4.0、Sigma 规则为 DRL-1.1，均为非 MIT 上游，**独立归档，不并入自写 MIT 内容**；再分发时保留署名、许可与相同方式共享要求。DomainPasswordSpray 许可声明存在不一致，归档同时保留 `LICENSE` 与脚本头注原文，不做改写；引用与改用时按更严格声明处理。

## 内容说明

- `DomainPasswordSpray/DomainPasswordSpray.ps1`：`Invoke-DomainPasswordSpray` 的默认用户列表生成、禁用/临近锁定账户过滤、`lockoutthreshold` 与细粒度密码策略 `msDS-PasswordSettings` 读取、`lockoutObservationWindow` 轮次间隔、`Delay/Jitter` 与单密码多用户尝试逻辑。
- `OWASP-CheatSheetSeries/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.md`：区分暴力破解、撞库与喷洒，列出 MFA、CAPTCHA、IP 缓解、设备/连接指纹、多步登录、泄露密码筛查与用户通知等防线。
- `Authentication_Cheat_Sheet.md` 与 `Multifactor_Authentication_Cheat_Sheet.md`：口令长度/封禁列表建议与 MFA 防护背景。
- Sigma 规则：`riskEventType: passwordSpray`、Azure `ResultType: 50053`（锁定）与 Windows `dsacls.exe` 命令行含 `/user:` + `/passwd:` 的喷洒线索。

## 校验

在 `上游原文` 目录执行 `sha256sum -c SHA256SUMS.txt`，预期每行 `OK`；清单共 11 个文件。

## 引用与边界

- 仅做文档与源码静态阅读；未运行 DomainPasswordSpray、未对任何域或在线服务尝试凭据、未下载或验证泄露凭据。
- 主文只讨论授权评估中的条件、限速差异、验证边界与检测；不提供针对第三方系统的撞库/喷洒目标清单或真实凭据。
- 上游脚本与文档中的示例域名、账号、密码均为上游文本，本库正文示例替换为 `<DOMAIN>`、`<USER>`、`<PASSWORD>` 等占位符与文档网段。
