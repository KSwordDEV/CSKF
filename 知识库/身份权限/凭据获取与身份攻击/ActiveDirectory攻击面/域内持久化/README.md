# AdminSDHolder 与 DSRM 等域内持久化机制

## 标题与范围

本专题拆解 Active Directory 中围绕受保护对象与 AdminSDHolder、SDProp 同步、目录服务恢复模式（DSRM）账户的两类持久化前提与变更审计。SID History 相关条目见 RED-HANDOFF 另列行，本页不重复。范围限于：受保护账户/组清单与继承禁用、AdminSDHolder 权限模板与同步周期、DSRM 账户与恢复模式、Windows LAPS 对 DSRM 口令的备份策略、以及可核对的审计事件与误报边界。

全部结论来自 Microsoft 官方文档固定提交的静态阅读，未搭建域环境、未修改任何 ACL、未执行同步或检测查询；证据状态为 `静态摘录`。既有操作卡可参考 [域权限维持](../../后渗透命令卡/域权限维持.md)，读卡时须按授权边界核对。

## 机制与材料拆解

### 1. 受保护对象与权限继承

- [Appendix-C--Protected-Accounts-and-Groups-in-Active-Directory.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/security-best-practices/Appendix-C--Protected-Accounts-and-Groups-in-Active-Directory.md) L17–L19 说明受保护对象是「special objects where permissions are set and enforced via an automatic process that ensures the permissions on the objects remain consistent」，且「These permissions remain even if you move the objects to different locations in Active Directory」；L24–L40 列出默认受保护账户与组，包括 `Account Operators`、`Administrator`、`Administrators`、`Backup Operators`、`Domain Admins`、`Domain Controllers`、`Enterprise Admins`、`Enterprise Key Admins`、`Key Admins`、`Krbtgt`、`Print Operators`、`Read-only Domain Controllers`、`Replicator`、`Schema Admins`、`Server Operators`。
- 同文件 L52 明确「Permissions inheritance is disabled on protected groups and accounts. Even if the accounts and groups are moved to different locations in the directory, they will not inherit permissions from their new parent objects. Inheritance is disabled on the AdminSDHolder object so that permission changes to the parent objects do not change the permissions of AdminSDHolder.」：普通 OU 委派不会自动影响受保护对象，这可能是预期防护，也可能掩盖异常 ACL 变更。
- [How-to-Configure-Protected-Accounts.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/How-to-Configure-Protected-Accounts.md) 与 [protected-users-security-group.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/security/credentials-protection-and-management/protected-users-security-group.md) 给出受保护账户的管理账户分离与 Protected Users 组相关建议，具体适用条件写卡时核对。

### 2. AdminSDHolder 模板与 SDProp 同步

- [Appendix-C](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/security-best-practices/Appendix-C--Protected-Accounts-and-Groups-in-Active-Directory.md) L42–L46 描述 AdminSDHolder：`CN=AdminSDHolder,CN=System,DC=<domain_component>,DC=<domain_component>`，作为受保护账户与组的「template」权限；默认所有者为域的 `Domain Admins` 组，`Enterprise Admins` 与 `Administrators` 可修改或取得所有权。
- 同文件 L48–L52 定义 SDProp：「SDProp is a process that runs every 60 minutes (by default) on the domain controller that holds the domain's PDC Emulator (PDCE)」，比较 AdminSDHolder 与受保护对象的权限，不一致则重置为 AdminSDHolder 的配置。
- L54–L58 说明可通过 PDCE 上 `HKLM\SYSTEM\CurrentControlSet\Services\NTDS\Parameters` 的 `AdminSDProtectFrequency` DWORD 调整间隔，范围 60–7200 秒，删除该键恢复 60 分钟；生产域不建议缩短，以免增加 LSASS 处理开销。L60–L62 说明可用 Ldp.exe 或 LDAP 修改脚本手动触发 SDProp（仅用于授权测试环境，本文不复述具体 LDAP 修改步骤）。
- **持久化前提的数学含义**：若具备修改 AdminSDHolder ACL 的权限，则后续 SDProp 周期会把该权限复制到受保护对象；由于同步是周期性的，改动与生效之间存在时间窗，窗口长度由默认 60 分钟或管理员设定值决定。检测须覆盖 AdminSDHolder 本身与后续受保护对象 ACL 变更两个层面。

### 3. DSRM 账户与恢复模式

- DSRM 是域控制器在目录服务未启动时用于恢复的本地管理员账户，其口令与域内普通账户口令分离；该账户是否由 Windows LAPS 统一管理需核对策略。
- [laps-management-policy-settings.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-policy-settings.md) L239–L248 写明 `### ADBackupDSRMPassword`：`Use this setting to enable backup of the DSRM account password on Windows Server Active Directory domain controllers.`，取值 `1`/`0` 且「This setting defaults to *0* (False)」；并强调「This setting is ignored unless `ADPasswordEncryptionEnabled` is configured to True and all other prerequisites are met.」。L223 还指出备份 DSRM 口令时 `ADPasswordEncryptionTarget` 被忽略，默认目标为域控制器所在域的 `Domain Admins` 组。
- **核对要点**：DSRM 口令若未纳入 LAPS 托管，需另行核对定期轮换与保管流程；若启用 `ADBackupDSRMPassword`，需核对加密开关与读取权限（参见 [LAPS与gMSA](../LAPS与gMSA/README.md)）。本专题不描述离线恢复或利用 DSRM 登录的具体步骤。

### 4. 变更时序与判定逻辑

1. **基线时刻**：记录 `CN=AdminSDHolder,CN=System,...` 的 `nTSecurityDescriptor`、所有者、受保护对象集合及 PDCE 的 `AdminSDProtectFrequency`。
2. **改动时刻**：对 AdminSDHolder ACL 的写入（如 5136/4670）是根因事件；其主体权限须与既有委派和变更工单对照。
3. **同步窗口**：SDProp 默认每 60 分钟在 PDCE 运行一次，因此受保护对象上的 ACL 变化通常滞后于 AdminSDHolder 变化；若两者同时出现且主体一致，应先追查模板修改而非逐个受保护对象。
4. **结果判定**：只有「受保护对象新增了非预期可写/可改密/可改组成员权限」且「该权限能跨过 SDProp 重置」才构成持久化证据；单次临时 ACL 改动被 60 分钟后重置仍应作为入侵尝试保留告警。
5. **DSRM 分支**：DSRM 口令的持久化价值来自其独立于域账户口令的恢复能力；判定须核对 `ADBackupDSRMPassword` 是否启用、加密目标主体是否被过度授权，以及是否按策略轮换。

### 5. 加固与恢复核对

- 收敛对 `AdminSDHolder` 有写权限的主体至最小集合，避免把普通委派组或运维组纳入；默认所有者为 `Domain Admins`，`Enterprise Admins` 与 `Administrators` 亦可修改或取得所有权（Appendix-C L46）。
- 保持受保护对象与 AdminSDHolder 的继承禁用状态，不通过移动 OU 的方式试图「继承」更严格的权限；权限变更应在模板层审批后统一生效。
- 在生产域保持 `AdminSDProtectFrequency` 默认 60 分钟或删除该注册表键，避免缩短间隔导致 PDCE 上 LSASS 处理开销上升（Appendix-C L58）。
- 对 DSRM 口令启用 Windows LAPS 托管时，同时核对 `ADPasswordEncryptionEnabled=True` 与 `ADBackupDSRMPassword=1`，并限制 `msLAPS-EncryptedDSRMPassword` 的读取主体；未启用时核对独立保管与轮换记录。
- 恢复操作（如移除异常 ACE、重置受保护对象权限、轮换 DSRM 口令）须在授权变更窗口内执行，先导出基线用于回滚，并复核 SDProp 下一周期是否保持一致。

## 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对动作 |
| --- | --- | --- |
| AdminSDHolder ACL 变更 | 安全审计 `5136`（A directory service object was modified）、`4670`（Permissions on an object were changed）、`4662`（An operation was performed on an object），对象 DN 含 `CN=AdminSDHolder,CN=System` | 合法权限调整与 SDProp 自身写操作也可能触发 5136；需核对主体、被修改属性（`nTSecurityDescriptor`）与变更前后 ACE，并与变更工单比对。见 [Appendix-L--Events-to-Monitor.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/plan/Appendix-L--Events-to-Monitor.md) L146、L153、L335。 |
| 受保护对象 ACL/成员变更 | `5136`、`4670`、`4738`（A user account was changed）、`4756`（通用组成员变更），对象为受保护账户或组 | 常规账号维护、组策略与身份治理工具会产生同类事件；结合 SDProp 60 分钟周期与主体权限区分「AdminSDHolder 变更后的同步」与「孤立 ACL 改动」。见 Appendix-L L192、L207。 |
| SDProp 频率异常 | `AdminSDProtectFrequency` 注册表值变化；PDCE 上 LSASS 负载与目录复制元数据 | 值本身合法范围为 60–7200 秒，改 short interval 可能出于排障；需核对变更审批与 PDCE 角色归属。 |
| DSRM 口令管理 | `Microsoft/Windows/LAPS/Operational` 中的策略事件与密码更新确认；`ADBackupDSRMPassword` 策略生效值 | 未启用 DSRM 备份时无相应 LAPS 事件属正常；仅凭事件存在不能推断口令强度或保管合规。 |

ATT&CK ID：AdminSDHolder/DSRM Persistence 的具体 technique 与子技术编号在本批未逐项核对官方 ATT&CK 页面，写卡时核对（不预填 ID）。

核对清单（静态核对动作，未执行）：
1. 核对域内 `AdminSDHolder` 当前 ACL 与预期基线，记录主体、权限与 ACE 顺序。
2. 核对 PDC Emulator 角色与 `AdminSDProtectFrequency` 是否有效或已被删除。
3. 核对受保护对象清单与继承禁用状态，识别被误移出/误移入受保护集合的对象。
4. 核对 DSRM 口令是否纳入 Windows LAPS 或等效托管流程，以及加密读取权限范围。
5. 核对 `4662`/`4670`/`5136`/`4738` 审计策略是否开启（含目录服务访问子类别），否则上述信号不可见。

### 审计前提与已知盲区

- 事件 4662/4670/5136/4738 依赖「审核目录服务访问」「审核对象访问」「审核账户管理」等子类别开启；未开启时无法从安全日志回溯 ACL 变更，不能据此判定「无变更」。
- 4662 记录对象操作与属性/扩展权限 GUID，但需开启 `Audit: Force audit policy subcategory settings` 与相应对象级 SACL 才能覆盖目标对象；具体字段取值写卡时核对。
- 5136 的 `nTSecurityDescriptor` 变更可能与 SDProp 同步、组策略或身份治理工具产生的高频合法写入混在一起；缺少变更前基线时难以区分「新增 ACE」与「恢复默认 ACE」。
- 本专题未核对 5136/4670 在 Windows Server 2016/2019/2022/2025 各版本上的子类别与字段差异，写卡时核对。

### 核对记录字段建议

每次基线核对记录：域与 PDCE 角色、`AdminSDProtectFrequency` 有效值、`AdminSDHolder` 所有者与 ACE 列表、受保护对象数量与异常成员、DSRM 口令托管方式与加密读取主体、审计子类别开启状态、以及所依据的官方文档路径与行号。差异项须标「与基线一致 / 待核实 / 需变更审批」，不把单次快照当作长期合规结论。

## 来源与许可

- 来源项目/文档：MicrosoftDocs/windowsserverdocs（https://github.com/MicrosoftDocs/windowsserverdocs），固定提交 `db40d428522dcc1565f485823e927190b391ca67`，无 tag；归档 5 篇 Markdown + [LICENSE](上游原文/MicrosoftDocs-windowsserverdocs/LICENSE)，逐文件说明见 [上游原文/README.md](上游原文/README.md)，SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 取得时间：2026-12-24；许可 CC BY 4.0，**独立归档，不并入自写 MIT 内容**；本专题自写中文说明采用 MIT。
- 适用条件：仅用于授权隔离域环境的防御核查与教学，不提供可直接用于真实域的 ACL 修改或 DSRM 利用步骤；事件 ID 与子类别在目标 Windows Server 版本上的差异写卡时核对。
- 证据状态：`静态摘录`。仅核对固定提交官方文档，未搭建域、未修改 ACL、未执行 SDProp 或日志查询。
