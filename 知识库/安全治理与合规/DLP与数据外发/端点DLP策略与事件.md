# 端点 DLP 策略与事件

适用系统与版本：Microsoft Purview 数据丢失防护（DLP）端点场景，文档口径为 2026-12 检索的 Microsoft Learn 版本；覆盖 Windows/macOS 设备上的可移动存储、打印、剪贴板与受控上传等通道 ｜ 权限与前提：合规中心只读角色（DLP 策略/规则查看、统一审核日志搜索、敏感信息类型查看）；不在真实终端执行阻断测试、不导出含原始敏感内容的策略样例 ｜ 完整命令：见 `## 完整命令`（`Connect-IPPSSession`、`Get-DlpCompliancePolicy`、`Get-DlpComplianceRule`、`Get-DlpSensitiveInformationType`、`Search-UnifiedAuditLog` 只读核对） ｜ 预期输出或字段样例：策略模式（测试/启用）与位置、规则敏感信息类型/阈值/阻断与通知配置、EDM 架构字段、端点事件活动名与用户/设备/文件路径/匹配 SIT/策略规则字段 ｜ 失败或空结果判据：无审计事件可能因统一审核日志未开启、许可/角色不足、设备未入选策略或事件延迟；策略处于测试显示模式时不阻断；EDM 需要先上传架构并哈希/填充主数据，否则规则无命中 ｜ 对应事件与日志字段：统一审核日志（`DLPInfo`/`DLPRuleMatch` 等记录类型与活动名写卡时核对）；端点活动字段如 `UserId`、`DeviceName`、`Platform`、`Activity`、`PolicyName`、`RuleName`、`SensitiveInformationType`、`FilePath`、`IsBlocked`（具体字段名与大小写以 Purview 审核日志 schema 核对） ｜ 来源与许可：Microsoft Purview DLP/EDM/端点 DLP 官方文档（<https://learn.microsoft.com/purview/>，2026-12 文档版，Microsoft 文档许可）；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-120`，补充 [网安法与个保法审计](../检查卡/网安法与个保法审计.md) 的数据外发与访问审计基线；前置分类分级见 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md)，网络出口侧见 [网络出口DLP检测映射](../DLP与数据外发/网络出口DLP检测映射.md)（同目录）。本卡不涉及真实租户配置修改。

## 适用系统与版本

- **端点 DLP（Endpoint DLP）**：Microsoft Purview 将 DLP 策略扩展到已载入/已加入的设备（Windows 10/11、macOS，具体支持版本与许可要求以 Microsoft Learn 文档为准）。策略由 `位置/平台`、规则（条件、操作、用户通知、覆盖策略等）组成；常见受控动作包括：
  - **可移动存储**（USB 等）：允许、审核、阻止复制/写入或阻止带外设类型；
  - **打印**：审核/阻止打印含敏感信息的文档（打印到本地/网络打印机）；
  - **剪贴板**：控制从受保护文档/应用复制到浏览器或未受控应用、阻止复制；
  - **上传到云服务/未允许应用**：基于设备上的浏览器/应用行为识别，按策略审计或阻止。
  - 实际可用动作、应用覆盖范围（受控浏览器/应用清单）与平台差异随版本演进，写卡时按当前官方文档核对。
- **敏感信息类型（SIT）与 EDM**：
  - 内置 SIT（如信用卡号、身份证件号、IBAN 等，按文档列表）与自定义 SIT（正则、关键词、置信度、支持与排除词等）。
  - **EDM（Exact Data Match，精确数据匹配）**：把敏感字段值在本地按盐值哈希后上传为 EDM 表，策略规则通过 EDM 架构（schema）描述的字段组合进行匹配；用于降低通用正则误报。EDM 的**架构 XML、哈希主数据上传、SIT 关联与刷新流程**以 Purview 文档为准；EDM 表通常需定期刷新，主数据变更不同步会导致漏报。**文档指纹（fingerprinting）**通过模板文件生成指纹用于检测相似敏感文档，支持的策略/负载范围（Exchange/SharePoint/OneDrive/端点等）与版本相关，写卡时核对当前官方文档；不要把指纹与 EDM 混为一谈。
- **审计事件**：Purview 统一审核日志记录 DLP 事件与端点活动，端点 DLP 事件通常通过统一审核日志/活动资源管理器 API 查询；具体 RecordType、Operations 枚举与字段路径随产品版本调整（写卡时核对）。

## 权限与前提

- 使用具有合规中心/安全与合规 PowerShell 只读权限的账号（如 Security Reader / Compliance Reader / View-Only Audit Logs 等角色，实际角色名写卡时核对），连接前确认目标租户 `<TENANT_ID>` 与 `<USER>` 为授权测试/自查范围。
- 只读核对以下对象：DLP 策略列表与规则配置、SIT/EDM 架构清单（不含明文敏感值）、统一审核日志导出（保存到受控目录 `<EXPORT_DIR>`）。
- 占位符：`<TENANT_ID>`、`<USER>`、`<POLICY_NAME>`、`<DEVICE_NAME>`、`<FILE_PATH>`、`<LOG_PATH>`、`<EVENT_ID>`、`<START_DATE>`、`<END_DATE>`。
- 不在本卡运行 `New-DlpCompliancePolicy`/`Set-*` 等写操作；策略参数名随模块版本变化，创建/变更须在隔离测试租户并由授权管理员按当前文档操作。

## 完整命令

1. 连接合规 PowerShell 并只读导出 DLP 策略与规则配置（ExchangeOnlineManagement 模块；命令以当前模块帮助为准）：

```powershell
# 安装/导入模块并连接安全与合规中心（交互登录，不在脚本中写明文口令）
Import-Module ExchangeOnlineManagement
Connect-IPPSSession -UserPrincipalName '<USER>'
# 策略概览：名称、模式、优先级、位置与最近修改
Get-DlpCompliancePolicy | Select-Object Name, Mode, Priority, ExchangeLocation, SharePointLocation, OneDriveLocation, TeamsLocation, WhenChanged |
    Format-Table -AutoSize
# 指定策略规则：条件、敏感信息类型与阈值、操作/阻断与通知方向（按要求导出到受控目录）
Get-DlpComplianceRule -Policy '<POLICY_NAME>' |
    Select-Object Name, Priority, Disabled, BlockAccess, NotifyUser, ReportSeverityLevel, WhenChanged |
    Format-List
Get-DlpComplianceRule -Policy '<POLICY_NAME>' | ConvertTo-Json -Depth 8 |
    Set-Content -LiteralPath '<EXPORT_DIR>\dlp_rules_<POLICY_NAME>.json' -Encoding UTF8
# 敏感信息类型与 EDM 相关对象（对象名随模块版本核对；不导出匹配值）
Get-DlpSensitiveInformationType | Select-Object Name, Publisher, Description | Sort-Object Name |
    Format-Table -AutoSize
```

2. 统一审核日志只读检索（先小时间窗验证字段，再扩大到目标时间窗）：

```powershell
# 按时间窗检索 DLP 相关记录；RecordType/Operations 枚举以租户当前审核 schema 为准（写卡时核对）
$start = '<START_DATE>'; $end = '<END_DATE>'
Search-UnifiedAuditLog -StartDate $start -EndDate $end -ResultSize 100 -RecordType DLPInfo |
    Select-Object CreationDate, UserIds, Operations, RecordType, ResultIndex |
    Format-Table -AutoSize
# 导出详细记录到受控目录并在本地按策略/设备聚合（AuditData 为 JSON 字符串，字段名按实际核对）
Search-UnifiedAuditLog -StartDate $start -EndDate $end -ResultSize 500 -RecordType DLPInfo |
    Select-Object CreationDate, UserIds, Operations, AuditData |
    Export-Clixml -LiteralPath '<EXPORT_DIR>\dlp_audit_sample.xml'
```

3. 离线事件字段快速核对（把导出的 JSON/CSV 放本地后运行，只输出汇总计数与字段缺失，不打印文件内容）：

```powershell
# 假设已将 AuditData 解析为对象数组 events.json，统计策略/规则/活动与字段缺失
$events = Get-Content -LiteralPath '<EXPORT_DIR>\dlp_events.json' -Raw | ConvertFrom-Json
$events | Group-Object Activity, PolicyName, RuleName |
    Sort-Object Count -Descending | Select-Object -First 20 Count, Name |
    Format-Table -AutoSize
$events | Where-Object { -not $_.DeviceName -or -not $_.SensitiveInformationType } |
    Measure-Object | Select-Object Count
```

## 预期输出或字段样例

策略配置样例（合成值，仅示意只读导出结构）：

```json
{
  "Name": "<POLICY_NAME>",
  "Mode": "Enable",
  "Priority": 0,
  "WhenChanged": "2026-12-20T08:00:00Z",
  "Rules": [
    {
      "Name": "<RULE_NAME>",
      "Disabled": false,
      "BlockAccess": true,
      "NotifyUser": "Block",
      "ReportSeverityLevel": "High",
      "ContentContainsSensitiveInformation": [
        {"name": "<SIT_OR_EDM_NAME>", "minCount": 1, "minConfidence": 85}
      ]
    }
  ]
}
```

端点 DLP 审核事件合成样例（字段以实际 `AuditData` 为准）：

```json
{
  "CreationDate": "2026-12-24T03:15:00Z",
  "UserIds": "<USER>",
  "Operation": "<ENDPOINT_DLP_ACTIVITY>",
  "RecordType": "DLPInfo",
  "AuditData": {
    "DeviceName": "<DEVICE_NAME>",
    "Platform": "Windows",
    "Activity": "<COPY_TO_REMOVABLE_STORAGE_OR_PRINT_OR_CLIPBOARD>",
    "PolicyName": "<POLICY_NAME>",
    "RuleName": "<RULE_NAME>",
    "SensitiveInformationType": "<SIT_NAME>",
    "FilePath": "<FILE_PATH>",
    "IsBlocked": true
  }
}
```

EDM 架构 XML 示意（字段结构以 Purview 文档/门户生成格式为准，不直接复制到生产）：

```xml
<EdmSchema>
  <Entity Name="<EDM_ENTITY>" Description="<EDM_DESCRIPTION>">
    <Field Name="<FIELD_1>" Type="String" Searchable="true" />
    <Field Name="<FIELD_2>" Type="String" Searchable="false" />
  </Entity>
</EdmSchema>
```

## 失败或空结果判据

- `Get-DlpCompliancePolicy` 无输出或连接失败：核对模块版本、账号角色、租户与许可；无策略可能表示未部署端点 DLP，而非端点无敏感数据外发。
- 策略 `Mode` 为测试/显示模式：即使命中规则也只生成事件/提示，不阻断；评估阻断效果前先确认策略模式、范围与规则 `Disabled` 状态。
- 统一审核日志为空：核对统一审核日志是否开启、时间窗是否超过保留期、`RecordType` 是否使用当前枚举；先跑 24 小时小窗口抽样，字段缺失多为 schema 版本变化或导出解析丢字段。
- EDM 规则不命中：核对 EDM 表是否已上传/刷新、架构字段与主数据列是否一致、SIT 与 EDM 实体是否正确关联、哈希盐/敏感字段标准化（大小写、空白、编码）是否与业务数据一致；主数据长期未刷新会漏报新客户数据。
- 指纹/分类器误报与漏报：模板文档相似度阈值过低会命中大量格式相似但无敏感信息的文件；阈值过高则漏报。上线初期应以审核模式统计 2–4 周命中样本（仅看字段/规则，不在普通工单传播原文），再调阈值和通道动作。
- 设备未上报/策略未下发：事件中缺少某设备分布，先核对设备是否已加入、客户端健康状态与策略分发延迟（按官方文档核对），不能直接判定设备合规。

## 对应事件与日志字段

| 来源与占位 | 事件/记录 | 关键字段 | 用途与注意点 |
| --- | --- | --- | --- |
| Purview 统一审核日志 `<LOG_PATH>` | 记录类型 `DLPInfo` 与 DLP 活动（实际 RecordType/Operations 按租户 schema 核对） | `CreationDate`、`UserIds`、`Operations`、`RecordType`、`AuditData`（策略/规则/SIT/设备/路径/是否阻止等） | DLP 命中、用户覆盖/误报反馈与处置证据；导出到受控目录脱敏 |
| 端点活动（混合在审核/设备事件中） | 打印、复制到可移动存储、剪贴板复制、上传到云服务等（活动名写卡时核对） | `DeviceName`、`Platform`、`Activity`、`FilePath`、`FileSize`、`PolicyName`、`RuleName`、`SensitiveInformationType`、`SensitiveInformationCount`、`IsBlocked`、`UserAction` | 对应通道策略；`FilePath` 可能含个人信息，对外报告用脱敏路径或哈希 |
| 策略/规则变更 | 合规中心配置变更事件（审核日志/管理员操作日志，写卡时核对） | `UserIds`、`Operations`、`PolicyName`、`RuleName`、变更前后配置 | 检测规则被禁用、阈值被放宽、作用域缩小等绕过 |
| 设备/客户端状态 | 设备载入、策略分发、客户端异常（Purview 设备/报表，具体事件写卡时核对） | `DeviceName`、`HealthStatus`、`LastSyncTime`、`PolicyAssignment` | 判断空结果是否为设备未纳入策略或停止上报 |

规则方向（检测映射，文档核对级，未实测）：

1. **敏感外发被阻断/未阻断事件**：按 `Activity` 分组统计同一 `UserIds` 在 10 分钟内命中 `SensitiveInformationType` 的次数，达到阈值且 `IsBlocked=false`（仅审核/用户覆盖）时告警；误报来自研发使用测试数据、财务批量打印等，需用测试目录/设备白名单与策略豁免台账排除。
2. **策略或规则被弱化**：`Mode` 从启用改为测试、规则 `Disabled=true`、EDM/SIT 被移除、作用域排除设备组，且无变更单；是典型的 DLP 绕过方向。
3. **高危通道集中出现**：同一设备/用户在短时间窗内连续出现剪贴板复制 + 上传到未允许应用 + 可移动存储写入，且涉及高置信 SIT/EDM；常见误报是系统迁移/备份，应核对设备用途与变更窗口。
4. **EDM 表陈旧/客户端离线**：EDM 刷新时间超过约定周期、设备 `LastSyncTime` 长期不更新，作为控制有效性告警而非个人违规告警。

## 来源与许可

- Microsoft Purview 官方文档：数据丢失防护（DLP）概述与策略/规则、端点 DLP 入门与场景、EDM（Exact Data Match）与指纹说明、敏感信息类型、统一审核日志与活动（<https://learn.microsoft.com/purview/dlp-learn-about-dlp>、<https://learn.microsoft.com/purview/endpoint-dlp-learn-about>、<https://learn.microsoft.com/purview/sit-learn-about-exact-data-match-based-sits>，Microsoft 文档许可；2026-12 检索口径，具体页面路径、支持平台/动作与字段写卡时核对）。
- Microsoft Security & Compliance PowerShell：`Get-DlpCompliancePolicy`、`Get-DlpComplianceRule`、`Get-DlpSensitiveInformationType`、`Search-UnifiedAuditLog` 文档（<https://learn.microsoft.com/powershell/exchange/>，Microsoft 文档许可；模块版本与参数以当前 `Get-Help` 核对）。
- 取得时间与版本：2026-12-24；按官方文档静态核对，未连接真实 Microsoft 365/Purview 租户，未执行策略读取或审核日志查询。
- 许可：本卡自写正文、映射与命令示例采用 MIT；Microsoft 文档与产品文档沿用各自许可。适用条件：授权租户只读自查与检测规则设计，不构成合规审计结论。
- 证据状态：文档核对
