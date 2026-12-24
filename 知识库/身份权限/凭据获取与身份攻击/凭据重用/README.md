# 凭据重用

本专题讨论“同一口令/凭据跨系统重复使用”带来的风险链：从单一系统的口令猜测或喷洒，扩展到 AD、Entra ID、VPN、邮件、SSO 与云服务之间的**凭据重用（Credential Reuse）**、**撞库（Credential Stuffing）**与**密码喷洒（Password Spraying）**评估边界，并给出限速差异、验证边界与检测观测。上游材料在 [上游原文/](上游原文/README.md)，包括 DomainPasswordSpray、OWASP Cheat Sheet Series 与 Sigma 规则。本文只做静态阅读，未运行喷洒脚本、未尝试任何凭据、未下载或验证泄露数据。

## 概念区分与链式关系

OWASP [Credential_Stuffing_Prevention_Cheat_Sheet.md](上游原文/OWASP-CheatSheetSeries/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.md) 第 9–11 行给出三种模式的界定：

| 类型 | 上游定义（摘录） | 评估侧重 |
| --- | --- | --- |
| Brute Force | “Testing multiple passwords from dictionary or other source against a single account.” | 单账户的多次口令尝试 |
| Credential Stuffing | “Testing username/password pairs obtained from the breach of another site.” | 跨站泄露的“用户名+口令”对在其他系统重放 |
| Password Spraying | “Testing a single weak password against a large number of different accounts.” | 少量弱口令、大量账户、低调速率 |

“重用链”通常表现为：某外部站点泄露的凭据在其他系统（企业 SSO、VPN、邮箱、域账户、云控制台）仍有效；或同一弱口令在多个内部系统中复用，使攻击者在一处获得入口后横向扩展。评估时要区分**被动泄露验证**（泄露库碰库）与**主动在线尝试**（喷洒/撞库），两者的授权、限速与日志证据完全不同。

## 机制与材料拆解

### 1. 域内喷洒的限速实现：DomainPasswordSpray

[dafthack/DomainPasswordSpray 的 DomainPasswordSpray.ps1](上游原文/DomainPasswordSpray/DomainPasswordSpray.ps1) 展示了如何在**不触发账户锁定**的假设下组织轮次：

- 默认 `UserList` 为空时调用 `Get-DomainUserList -RemoveDisabled -RemovePotentialLockouts`（第 171–174 行）；若外部传入 `$UserList`，代码明确注释“do not check for lockout thresholds”并打印警告（第 177–179 行），意味着自定义列表会跳过锁定保护检查，是评估限速假设差异的直接证据。
- `Get-DomainUserList` 读取域的 `lockoutthreshold`（第 366 行）并查询 `(objectclass=msDS-PasswordSettings)` 细粒度策略中的 `msds-lockoutthreshold`（第 376–389 行），取最小阈值作为 `$SmallestLockoutThreshold`。
- 过滤临近锁定账户时（第 453–486 行）：对每个用户读取 `badpwdcount`、`badpasswordtime`，计算 `$attemptsuntillockout = $SmallestLockoutThreshold - $userbadcount`，仅当“距上次失败已超过观察窗口”或“剩余尝试次数大于 1”才加入列表（第 476–482 行）。
- 轮次间隔：`Get-ObservationWindow`（第 565–572 行）从 `lockoutObservationWindow`（FILETIME 大整数除以 `-600000000`）换算分钟；主循环在每个口令轮次之间执行 `Countdown-Timer -Seconds (60*$observation_window + $Fudge)`（第 240 行），`$Fudge` 默认 10 秒（第 128 行）。
- 单轮尝试由 `Invoke-SpraySinglePassword`（第 500 行）完成：对每个用户使用 `System.DirectoryServices.DirectoryEntry($Domain,$User,$Password)`（第 543 行）检查认证是否成功，成功时写入 `$OutFile "$User`:$Password"`（第 548 行）；`$Delay`/`$Jitter` 控制每个用户间的随机延迟（第 557–560 行）。

这些细节说明：域内喷洒的“安全上限”来自域密码策略的锁定阈值与观察窗口，而不是工具自身固定值；一旦目标域锁定阈值更小、观察窗口更短（或精细策略更严），工具计算会失效，且实际锁定行为会出现在域控制器事件中。

### 2. 降低凭证有效性的系统性防线：OWASP

OWASP 将 MFA 列为最强防线，并引用 Microsoft 分析“可阻止 99.9% 的账户妥协”（[Credential_Stuffing_Prevention_Cheat_Sheet.md](上游原文/OWASP-CheatSheetSeries/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.md) 第 15 行）。MFA 可按风险触发：新设备/IP、异常国家、代理/VPN、尝试登录多账户的 IP、单 IP/网段的大流量脚本登录（第 17–24 行）；企业应用还可对可信 IP 段做 allowlist（第 31 行）。无 MFA 时的替代防线与边界：

- 多角色应用应对管理员等高风险角色单独要求 MFA（第 37 行）。
- 单一防线可能被击败，客户端指纹或 JavaScript 挑战可能被伪造，需要分层（第 41 行）。
- CAPTCHA 与 IP 缓解（含双向流量、分布式代理/反代观察，需注意共享出口）；存储账户 IP 历史并在风险 IP 出现时锁定/通知（第 53–69 行）。
- 设备指纹、连接指纹（如 TLS 特征）、不可预测用户名、多步登录、要求 JavaScript 并阻断无头浏览器、降级/Proof-of-Work、泄露密码筛查（Pwned Passwords）以及用户通知（第 71–133 行）。
- 用户枚举会降低后续撞库的请求量、提高隐蔽性，多步登录设计需避免帮助枚举（第 107 行）。

[Authentication_Cheat_Sheet.md](上游原文/OWASP-CheatSheetSeries/cheatsheets/Authentication_Cheat_Sheet.md) 的阈值建议：启用 MFA 时短于 8 字符的口令视为弱，未启用 MFA 时短于 15 字符视为弱（第 36–37 行）；使用 Pwned Passwords 或本地部署库做泄露口令筛查（第 48–49 行）；避免周期性强制改密，改为事件驱动轮换（第 43 行）；修改口令需活动会话与当前凭据（第 74–78、112 行）。[Multifactor_Authentication_Cheat_Sheet.md](上游原文/OWASP-CheatSheetSeries/cheatsheets/Multifactor_Authentication_Cheat_Sheet.md) 给出 MFA 形态与实施条件，可与本页上述风险触发策略配合。

### 3. 跨系统重用的限速与验证边界

同一口令在不同系统中的“失败语义”不同：AD 域账户有明确 `lockoutthreshold`、`lockoutObservationWindow` 与 `badpwdcount`；Entra ID/VPN/Web 应用通常表现为 Identity Protection 风险、账户锁定或自适应限流；云服务还会按 IP/应用维度节流。评估时不得把单系统策略简单外推到全企业：

- **在线验证边界**：撞库与喷洒会真实发出认证请求，可能锁定账户、触发告警、留下源 IP。只能在明确授权的隔离/测试账户范围内设计最小验证，记录速率与停止条件；不得使用真实泄露库对生产系统批量尝试。
- **离线验证边界**：若持有合法获取的哈希或泄露数据，可在隔离环境做离线匹配或与本地口令策略比对，但要遵守取证与隐私要求，不复制真实凭据到公共文档。
- **统一策略缺口**：同一口令在 SSO、VPN、邮件、域与云之间复用，会使“外部系统泄露 → 内部系统可用”成为现实；口令泄露后的强制轮换与全局会话撤销应覆盖所有接入面。
- **日志可见性差异**：域内失败集中在 4625（以及域控上的 4771/4776）；Entra 侧在登录日志与 Identity Protection；Web 侧需应用自身日志与 WAF；跨系统关联通常靠账户标识、源 IP 与时间窗做归一化。

Sigma 规则提供三类检测起点：

- [azure_identity_protection_password_spray.yml](上游原文/sigma/rules/cloud/azure/identity_protection/azure_identity_protection_password_spray.yml)：`riskEventType: 'passwordSpray'`，级别 `high`（第 18、22 行）。
- [azure_account_lockout.yml](上游原文/sigma/rules/cloud/azure/signin_logs/azure_account_lockout.yml)：登录日志 `ResultType: 50053`，级别 `medium`（第 18、22 行）。
- [proc_creation_win_dsacls_password_spray.yml](上游原文/sigma/rules/windows/process_creation/proc_creation_win_dsacls_password_spray.yml)：`Image` 以 `\\dsacls.exe` 结尾或 `OriginalFileName` 为 `DSACLS.EXE`，且 `CommandLine` 同时包含 `/user:` 与 `/passwd:`（第 20–25 行），级别 `medium`；这是利用 `dsacls` 对目录对象批量设置口令的线索，而非普通管理命令。

## 检测观测与核对清单

| 观测面 | 信号/字段 | 误报边界 | 备注 |
| --- | --- | --- | --- |
| 域认证失败 | 安全日志 4625 的账户、状态码、源工作站/IP；域控 4771/4776；4657 难以直接观测 | 密码过期、映射驱动器旧凭据、服务账户配置错误 | 关注“大量不同账户、同一口令轮次、失败后有少量成功”的形态 |
| 账户锁定 | 4740 锁定事件；Entra `ResultType: 50053` | 用户遗忘密码、改名/同步问题 | 与 4625 间隔和观察窗口比对，判断是否接近阈值 |
| 喷洒节奏 | 失败时间间隔近似域观察窗口 + `Fudge`；每轮账户集合高度重叠 | 自动化监控/合成探测可使用固定间隔 | 需结合源 IP/主机与账户集合重叠度 |
| 跨系统关联 | 同一 `SamAccountName`/UPN 在域、Entra、VPN、SSO 的认证结果与源 IP | 同名不同人（尤其在多目录/外部租户） | 先归一化账户命名空间与租户 ID |
| 云 Identity Protection | `riskEventType: passwordSpray`、风险级别、位置/IP、用户列表 | 共享 NAT 出口、企业代理、批量登录测试 | 结合 `AppId`、`ClientAppUsed` 与登录成功率 |
| 进程线索 | `dsacls.exe` 命令行含 `/user:` 与 `/passwd:`；其他批量目录写入工具 | 管理员脚本批量维护对象 ACE/口令 | 检查父进程、执行账户、目标对象范围与变更单 |
| Web 撞库 | 失败/成功登录比、单 IP/子网多账户、设备/连接指纹、UA 异常、时序脚本特征 | 共享出口、爬虫与登录测试 | 需要应用日志与 WAF/网关日志互补 |

核对清单：

1. 列出所有“同一身份可接入的系统”（AD、Entra、SSO、VPN、邮件、云控制台），核对口令策略、MFA 与锁定参数是否一致，标出未启用 MFA 或阈值更宽的系统。
2. 确认域密码策略与细粒度策略的最小锁定阈值与观察窗口；如使用自定义锁定名单，确认不会跳过临近锁定排除逻辑。
3. 检查是否存在泄露口令筛查（Pwned Passwords / 自建库）与泄露后的强制轮换、会话撤销流程；避免周期性强制改密。
4. 核对高风险角色（管理员、服务账户、远程接入）是否独立要求 MFA，服务账户是否依赖口令登录而非证书/托管身份。
5. 建立跨系统失败认证的关联规则与基线：同一账户短时间内跨多个系统失败、同一源 IP 对大量账户尝试、失败后紧接成功，均需人工复核。
6. 在授权评估中明确速率与停止条件，只使用回环/私网/文档网段与测试账户，不把泄露库或真实凭据写入记录。

ATT&CK 参考：口令猜测/喷洒对应 T1110 系列（T1110.001 Password Guessing、T1110.003 Password Spraying），多系统有效账户利用可能对应 T1078 系列；具体子技术与版本在写卡时核对。

## 来源与许可

| 来源 | 固定版本 | 取得日期 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| dafthack/DomainPasswordSpray（[上游原文/DomainPasswordSpray/](上游原文/DomainPasswordSpray/DomainPasswordSpray.ps1)） | `7c4b3ea421facc264a4898199f4fabb5697bda00`（2024-07-11） | 2026-12-24 | 仓库 `LICENSE` 为 MIT；脚本头注写 BSD 3-Clause，两处不一致 | 仅阅读限速与锁定计算逻辑；未运行脚本。许可声明不一致时按更严格声明处理 |
| OWASP/CheatSheetSeries（[上游原文/OWASP-CheatSheetSeries/](上游原文/OWASP-CheatSheetSeries/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.md)） | `43afc3e61edbd454d7ac72597a95602bd13d16f0`（2026-12-23） | 2026-12-24 | CC-BY-SA-4.0 | 非 MIT，**独立归档，不并入自写 MIT 内容**；保留署名与相同方式共享 |
| SigmaHQ/sigma（[上游原文/sigma/](上游原文/sigma/rules/cloud/azure/identity_protection/azure_identity_protection_password_spray.yml)） | `7e5653f48a85fd2e12f79f2ead7451776e49dce0`（2026-12-22） | 2026-12-24 | DRL-1.1 | 非 MIT，**独立归档，不并入自写 MIT 内容** |

完整文件清单与校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本页原创文字采用 MIT。证据状态：**静态摘录**。相邻阅读：[口令攻击与凭据复用](../口令攻击与凭据复用/README.md)、[口令猜测与喷洒-T1110.md](../口令猜测与喷洒-T1110.md)、[Entra ID 攻击链](../EntraID攻击链/README.md)、[凭据命令卡](../命令卡/凭据命令卡/README.md)。示例中的域、账户与口令均使用 `<DOMAIN>`、`<USER>`、`<PASSWORD>` 占位符，地址仅用文档网段。
