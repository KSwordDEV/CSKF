# GPO 与 SYSVOL 权限检查（B-IDN-06）

适用系统与版本：Windows Server 2016/2019/2022/2025 Active Directory；PowerShell 5.1 + RSAT `ActiveDirectory`/`GroupPolicy` 模块；`icacls`、`gpresult`、`Get-Acl`、`Select-String` ｜ 权限与前提：域只读查询权限读取 GPO 对象、链接与 ACL；对 `\\<DOMAIN>\SYSVOL` 的读权限以检查脚本与 GPP XML；事件日志读取权限；不修改 GPO 链接、ACL 或 SYSVOL 文件 ｜ 完整命令：`Get-GPO -All | Select-Object DisplayName,Id,Owner,ModificationTime`、`Get-ADOrganizationalUnit -Filter * -Properties gPLink,gPOptions | Select-Object DistinguishedName,gPLink,gPOptions`、`icacls "\\<DOMAIN>\SYSVOL\<DOMAIN>\Policies"`、`Get-ChildItem "\\<DOMAIN>\SYSVOL\<DOMAIN>\Policies" -Recurse -File -Include '*.xml','*.ps1','*.bat','*.cmd','*.vbs' | Select-String -Pattern 'cpassword' -List` ｜ 预期输出或字段样例：`gPLink=[LDAP://CN={<GPO_GUID>},CN=Policies,CN=System,DC=<DOMAIN>;0]`（`0` 启用未强制，`1` 强制，`2` 禁用，`3` 强制并禁用）；`gPOptions=1` 表示阻止继承；`cpassword=` 命中即为遗留 GPP 凭据明文可逆风险；`NT AUTHORITY\Authenticated Users:(RX)` 为常见 SYSVOL 读取 ACE ｜ 失败或空结果判据：SYSVOL 访问被拒需核对域控共享权限与 DFSR 状态；`gPLink` 为空表示该 OU 无直接链接 GPO（仍可能从上级继承）；GPP `cpassword` 无命中不代表无其他明文凭据（脚本、计划任务、数据源配置需单独核查）；KB2962486 阻止新建但不会自动清除历史 GPP XML ｜ 对应事件与日志字段：DC Security 5136（GPO 目录对象修改，字段 `ObjectDN`、`AttributeLDAPDisplayName`、`Value`，含 `gPLink`、`gPCMachineExtensionNames`、`gPCUserExtensionNames`）、5145（SYSVOL 网络共享对象访问检查）、4663/4670（若已启用对象访问审核，覆盖 SYSVOL 文件读取与权限变更）；`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：Microsoft GPO/SYSVOL/组策略首选项凭据文档（Microsoft 文档许可）、MS-GPPREF 规范、库内 GPO 与 SYSVOL 命令卡｜ 证据状态：文档核对

相关攻击面见库内 [GPO与SYSVOL](../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/GPO与SYSVOL.md) 与 [GPO与SYSVOL横向](../网络流量/网络与内网移动/横向移动机制/命令卡/横向命令卡/GPO与SYSVOL.md)。

## 适用系统与版本

- Windows Server 2016 及以上 GPO 与 SYSVOL（DFSR 复制）；GPO 对象在 AD `CN=Policies,CN=System,<DOMAIN_DN>`，文件系统副本在 `\\<DOMAIN>\SYSVOL\<DOMAIN>\Policies\{<GPO_GUID>}`。
- `gPLink` 条目格式 `[LDAP://CN={<GPO_GUID>},CN=Policies,CN=System,DC=<DOMAIN>;<FLAGS>]`，`FLAGS`：`0` = 已启用未强制、`1` = 已启用并强制（Enforced）、`2` = 已禁用、`3` = 禁用并强制；OU 的 `gPOptions=1` 表示「阻止继承」（Block Inheritance），强制链接可穿透阻止继承。
- 编辑权限核查对象：GPO 目录对象 ACL（`WriteProperty`、`WriteDacl`、`WriteOwner`、`CreateChild`、`GenericAll`、对 `gPCMachineExtensionNames`/`gPCUserExtensionNames` 的写入）与 SYSVOL 对应文件夹 NTFS ACL；低权限主体获得上述权限可植入启动脚本、计划任务或首选项凭据。
- 组策略首选项（GPP）遗留 `cpassword`：旧版 GPP XML（`Groups.xml`、`Scheduledtasks.xml`、`Services.xml`、`DataSources.xml`、`Printers.xml`、`Drives.xml`）使用 AES 加密并以公开密钥材料写入 `cpassword` 属性，属可离线还原的凭据；Microsoft KB2962486（2014）后不再允许新设此类凭据，但历史 GPO 可能仍存在。

## 权限与前提

- 只读查询 GPO、OU 链接与 ACL；对 SYSVOL 只读遍历，不删除或修改 GPP XML 与脚本。
- 检查 `cpassword` 时只输出命中文件名与 XML 路径，不把 `cpassword` 属性值或还原出的口令写入日志、正式卡或工单。
- 域控 SYSVOL 共享权限与 DFSR 复制状态异常会造成部分 DC 上看到的策略文件不一致，核对时记录所连接的 DC（`<DC_HOST>`）。
- 输出中的 GPO 名称、OU 与脚本路径可能含敏感信息，示例统一用占位符。

## 完整命令

### 1. GPO 清单、链接与强制状态

```powershell
Import-Module ActiveDirectory, GroupPolicy
# 全部 GPO 的拥有者与修改时间；审查 Owner 是否为非预期主体
Get-GPO -All | Select-Object DisplayName,Id,Owner,CreationTime,ModificationTime | Format-Table -AutoSize

# OU 链接与继承阻止状态；优先排查指向高权限 OU（域根、DC OU、特权服务器 OU）的链接
Get-ADOrganizationalUnit -Filter * -Properties gPLink,gPOptions |
  Select-Object DistinguishedName,gPLink,gPOptions | Format-List

# 导出全部 GPO 的 XML 报告便于离线核对设置项（目录需预先存在）
Get-GPOReport -All -ReportType Xml -Path <GPO_REPORT_DIR>
Select-String -Path '<GPO_REPORT_DIR>\*.xml' -Pattern 'cpassword|Script|ScheduledTask|RunAs'
```

### 2. GPO 目录对象 ACL（编辑权限）

```powershell
# GPO 对象位于域命名上下文；筛选非内置高权限主体的 Allow ACE
$domainDN = (Get-ADDomain).DistinguishedName
Get-GPO -All | ForEach-Object {
  $gpo = $_
  $dn = "CN={$($gpo.Id)},CN=Policies,CN=System,$domainDN"
  (Get-Acl "AD:$dn").Access |
    Where-Object { $_.AccessControlType -eq 'Allow' -and
      $_.ActiveDirectoryRights -match 'Write|CreateChild|Delete|FullControl|ExtendedRight' -and
      $_.IdentityReference -notmatch 'Domain Admins|Enterprise Admins|SYSTEM|Administrator' } |
    Select-Object @{n='GPO';e={$gpo.DisplayName}},IdentityReference,ActiveDirectoryRights,InheritanceType,ObjectAceType
} | Format-Table -AutoSize
```

### 3. SYSVOL 权限、脚本与 GPP 凭据检索

```powershell
# SYSVOL 根目录与 Policies 目录的有效 NTFS ACL；核对 Authenticated Users 是否仅 RX
icacls "\\<DOMAIN>\SYSVOL\<DOMAIN>\Policies"
icacls "\\<DOMAIN>\SYSVOL\<DOMAIN>\scripts"

# 列出启动/登录脚本目录中的可执行脚本与文件时间
Get-ChildItem "\\<DOMAIN>\SYSVOL\<DOMAIN>\scripts" -Recurse -File -ErrorAction SilentlyContinue |
  Select-Object FullName,Length,LastWriteTime

# 在 Policies 下检索 GPP cpassword 属性；-List 每个文件只报一次，不输出属性值
Get-ChildItem "\\<DOMAIN>\SYSVOL\<DOMAIN>\Policies" -Recurse -File -Include '*.xml' -ErrorAction SilentlyContinue |
  Select-String -Pattern 'cpassword\s*=' -List |
  Select-Object Path,LineNumber
```

参数就地说明：`icacls` 不带 `/grant` 等写参数时为只读展示；`Select-String -List` 仅输出命中文件与行号，避免把 `cpassword` 值回显到终端；`-Include` 需与 `-Recurse` 合用。

### 4. 生效策略结果与变更事件

```cmd
:: 在目标主机输出应用的 GPO 列表与安全设置摘要
gpresult /r /scope computer
```

```powershell
# GPO 对象修改与 SYSVOL 共享访问事件（需已启用相应审核子类别）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=5136,5145,4663,4670} -MaxEvents 200 |
  Where-Object { $_.Message -match 'Policies|SYSVOL|gPLink|gPCMachineExtensionNames' } |
  Select-Object TimeCreated,Id,ProviderName,Message
```

## 预期输出或字段样例

- GPO 清单合成输出：`DisplayName=<GPO_NAME>; Id=<GPO_GUID>; Owner=<DOMAIN>\Domain Admins; ModificationTime=<TIMESTAMP>`。
- OU 链接合成输出：`gPLink=[LDAP://CN={<GPO_GUID>},CN=Policies,CN=System,DC=<DOMAIN>;0]; gPOptions=0`；出现 `;1` 表示强制链接，出现在域根或 DC OU 且非预期主体可编辑时应重点核查。
- ACL 合成输出：`GPO=<GPO_NAME>; IdentityReference=<DOMAIN>\<LOW_PRIV_GROUP>; ActiveDirectoryRights=WriteProperty`；SYSVOL 合成输出：`<DC>\SYSVOL\<DOMAIN>\Policies NT AUTHORITY\Authenticated Users:(RX)`。
- GPP 命中合成输出：`Path=\\<DOMAIN>\SYSVOL\<DOMAIN>\Policies\{<GPO_GUID>}\User\Preferences\Groups\Groups.xml; LineNumber=1`；命中即按遗留明文可逆凭据事件处置（轮换凭据并清理历史 GPP 项）。
- 事件合成字段：`5136`、`ObjectDN=CN={<GPO_GUID>},CN=Policies,...`、`AttributeLDAPDisplayName=gPCMachineExtensionNames`；`5145`、`ShareName=SYSVOL`、`RelativeTargetName=<DOMAIN>\Policies\{<GPO_GUID>}\...`、`AccessMask=0x120089`。

## 失败或空结果判据

- **SYSVOL 路径访问被拒**：`Access is denied` 可能是 DFSR 未同步、深层 ACL 限制或当前账户缺少读权限；在指定 `<DC_HOST>` 上以只读审计账户复核，不把访问失败记为「无脚本/无凭据」。
- **`gPLink` 为空**：OU 无直接链接 GPO，不代表无策略生效；结合 `gpresult /r` 与上级 OU/站点/域链接判断继承链。
- **`cpassword` 无命中**：只说明当前可读 DC 的 GPP XML 中无该属性；脚本、计划任务 XML、注册表首选项或其他配置文件中的明文凭据需另行检索，且部分 DC 可能因复制延迟缺少最近修改的文件。
- **ACL 筛选无输出**：低权限写入可能经嵌套组间接授予（如用户属于具备写权限的自定义组）；对可疑 ACE 中的组继续展开成员（见 [域账户与特权组](域账户与特权组.md)），不能直接判定无越权编辑路径。
- **5136/5145/4663 无事件**：审核子类别未启用（核查 `auditpol /get /subcategory:"Directory Service Changes"` 与 `"File Share"`/`"File System"`）或日志已轮转；空日志不等于无变更。

## 对应事件与日志字段

- DC Security 日志 `<LOG_PATH>`：事件 ID `5136`（目录对象修改；GPO 对象属性 `gPLink`、`gPCMachineExtensionNames`、`gPCUserExtensionNames`、ACL 变更）、`5145`（网络共享对象访问检查；`ShareName=SYSVOL`、`RelativeTargetName`、`AccessMask`）、`4663`/`4660`/`4670`（启用文件系统与权限审核时的文件读取/删除/权限变更）。字段 `ObjectDN`、`AttributeLDAPDisplayName`、`SubjectUserName`、`SubjectDomainName`、`ShareName`、`RelativeTargetName`、`AccessMask`。
- `gpresult /r` 与 `Get-GPOReport` 输出字段：`DisplayName`、`Id`、`Owner`、`GPO Name`、`Applied Order`、`Enforced`、`Disabled`、`gPLink`、`gPOptions`。
- GPP XML 路径特征：`...\Preferences\Groups\Groups.xml`、`...\Preferences\Scheduled_Tasks\Scheduledtasks.xml`、`...\Preferences\Services\Services.xml`、`...\Preferences\Data_Sources\DataSources.xml`、`...\Preferences\Printers\Printers.xml`、`...\Preferences\Drives\Drives.xml`；敏感属性 `cpassword`（出现即异常），只记录路径不记录值。
- 占位符：`<DOMAIN>`、`<DC_HOST>`、`<GPO_GUID>`、`<GPO_REPORT_DIR>`、`<GPO_NAME>`、`<LOW_PRIV_GROUP>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 来源与许可

- Microsoft Docs: Group Policy Objects / `gPLink` / `gPOptions` / SYSVOL Permissions（Microsoft），https://learn.microsoft.com/windows-server/manage/group-policy/group-policy-overview ；版本：Windows Server 2016+ 文档，写卡时核对；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：GPO 链接、强制、继承与 SYSVOL ACL。
- Microsoft Docs: MS-GPPREF / Group Policy Preferences `cpassword` and KB2962486（Microsoft），https://learn.microsoft.com/openspecs/windows_protocols/ms-gppref/ ；版本：写卡时核对；取得时间 2026-12-24；许可：Microsoft 文档许可（Open Specifications 文档条款写卡时核对）；适用条件：GPP XML 中 `cpassword` 的加密与停用背景。
- Microsoft Security Advisory / KB2962486: Credentials must not be stored in Group Policy Preferences，https://support.microsoft.com/kb/2962486 ；版本：2014；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：阻止新设 GPP 凭据但不清除历史 XML。
- 本库命令卡 [GPO与SYSVOL](../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/GPO与SYSVOL.md) 与 [GPO与SYSVOL横向](../网络流量/网络与内网移动/横向移动机制/命令卡/横向命令卡/GPO与SYSVOL.md)；许可：本库原创内容 MIT；适用条件：对照查询口径与检测映射。

## 证据状态

证据状态：文档核对

命令与字段依据 Microsoft 文档与库内既有命令卡整理，未连接真实域控读取 GPO/SYSVOL 或事件日志；示例输出为合成示意。
