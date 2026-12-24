# Historian（PI/AVEVA）与工程站备份访问控制基线

适用系统与版本：AVEVA PI System（PI Data Archive、PI AF、PI Interfaces/Connectors、PI Web API、PI Vision，版本以现场为准）；Windows 工程站（PLC/SCADA 编程软件与备份共享）；Windows 事件日志、Sysmon、`icacls`、`Get-SmbShareAccess`、`auditpol` ｜ 权限与前提：仅授权实验台/隔离环境的只读审计；读取 PI 服务/日志目录/备份共享权限与工程站审计事件；不修改 PI 点/归档、不执行归档写入/回填、不改 ACL/共享、不恢复生产备份 ｜ 完整命令：见「完整命令」，覆盖 PI 服务与归档/日志目录盘点、备份共享 ACL 与任务、配置/权限变更事件查询 ｜ 预期输出或字段样例：PI 服务状态、归档 `*.dat` 列表、备份共享 ACL、计划任务信息、Windows 4624/4670/4688/5140/5145/4663 等事件、PI 消息日志条目 ｜ 失败或空结果判据：权限不足、事件审计未启用（缺 4663/5145）、共享/路径不存在、时间窗错误会产生空结果；空结果不等于无访问或未变更 ｜ 对应事件与日志字段：Windows 4624/4625/4648/4670/4672/4688/4720/4722/4738/4663/4656/5140/5145/1102；Sysmon 1/3/11/13/23；PI 消息日志（`<PI_LOG_DIR>`）与归档目录 `<PI_ARCHIVE_DIR>`；备份任务日志 `<BACKUP_LOG>`；占位符 `<PI_SERVER>`、`<PI_ARCHIVE_DIR>`、`<PI_LOG_DIR>`、`<BACKUP_PATH>`、`<SHARE_NAME>`、`<USER>`、`<LOG_PATH>` ｜ 来源与许可：AVEVA PI System 公开文档与安全配置指南目录、Microsoft Windows/SMB/审计策略与 Sysmon 文档、NIST SP 800-82r3 与 IEC 62443 备份/访问控制主题（公开目录）、库内 [PLC与SCADA平台/README.md](README.md)、[SiemensTIA与WinCC.md](SiemensTIA与WinCC.md)；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用范围与事实边界

- 适用对象：过程工业/电力/制造 Historian 数据层与工程站备份链路。Historian 以 AVEVA PI System 为例（PI Data Archive 存储时序归档，PI AF 存储资产模型，PI Interfaces/Connectors 采集数据）；工程站包括安装编程软件（如 TIA Portal、Studio 5000、Sysmac Studio、WinCC 等）并访问备份共享的 Windows 主机。
- AVEVA PI System 的组件名、日志/归档路径、身份映射与审计配置随版本与部署（独立服务器/高可用/云）变化；本页按公开文档的常见部署写核对项，具体路径、工具名（如 `pibackup`/`pidiag`/PI System Explorer 导出）与配置项字段写卡时按现场版本手册核对。
- 备份方案不只一种：文件级备份（归档目录/备份共享）、数据库/Historian 自带备份、虚拟机快照与异地复制；本页聚焦“备份访问控制、采集/归档账号权限、配置变更日志”，不规定具体备份产品。
- 安全边界：仅用于授权实验台/隔离环境与离线审计；不写入/回填 PI 归档、不修改 PI 点/Identity 权限、不改备份共享 ACL、不执行恢复操作、不连接生产 Historian 做写入测试。

## 权限与基线模型

### 采集账号与归档写入

- 采集账号：PI Interface/Connector 与采集网关使用专用服务账号或 PI Identity/Mapping，最小权限（仅写入授权点位/源系统只读采集），禁止交互登录、禁止域管理员/本地管理员权限、口令独立且按策略轮换；采集节点应固定主机与来源网段。
- 归档写入：PI Data Archive 的写入权限通过 PI 用户/组/Identity、点位安全与映射控制；只允许批准的接口节点、工程师站（受控窗口）与回填作业写入；人工点写入、批量回填、归档编辑（PI Archive Editor/DataLink 写模式）需工单与双人复核（视组织要求）。
- 管理员与特权账号：PI Server 管理员、PI AF 管理员、备份管理员与 Windows 本地管理员分离，职责分离；共享账号禁用；远程访问（RDP/VPN/跳板）限定来源并记录。
- 工程站：编程软件账号与 Windows 账号最小权限；不共用管理员；工程文件/项目目录受版本管理或备份策略保护；USB/可移动介质受控；工程站网络位置与访问 PLC/Historian/备份共享的路径有白名单。
- 备份访问控制：备份共享使用专用备份账号读写（最小权限，禁止 `Everyone`/匿名/普通用户可写），仅备份主机与批准的管理员可访问；备份文件加密/离线副本/异地保留；备份任务变更需审批；恢复演练在隔离环境验证且留记录。
- 配置变更日志：PI AF 模型/属性/模板变更、PI Data Archive 点/安全/接口配置变更、Windows 备份共享/目录 ACL 变更、计划任务变更、用户/组变更均需可追溯；记录时间、操作者、来源主机、变更前后摘要/工单号。

## 完整命令

```powershell
# 1) PI 相关服务与归档/日志目录只读盘点（在授权服务器或跳板机执行）
Get-Service | Where-Object { $_.Name -match 'PI|piaf|pimsg|piarch' } | Select-Object Name,Status,StartType,DisplayName
Get-ChildItem <PI_ARCHIVE_DIR> -Filter *.dat -ErrorAction SilentlyContinue |
  Select-Object Name,Length,LastWriteTime | Sort-Object LastWriteTime -Descending | Select-Object -First 20
Get-ChildItem <PI_LOG_DIR> -ErrorAction SilentlyContinue |
  Select-Object Name,Length,LastWriteTime | Sort-Object LastWriteTime -Descending | Select-Object -First 20

# 2) 备份共享与目录 ACL（只读）
Get-SmbShare | Select-Object Name,Path,Description
Get-SmbShareAccess -Name <SHARE_NAME>
icacls <BACKUP_PATH>
Get-SmbSession | Select-Object ClientComputerName,ClientUserName,NumOpens,SecondsExists

# 3) 备份任务与执行结果
Get-ScheduledTask | Where-Object { $_.TaskName -match 'backup|PI|historian' } |
  Select-Object TaskName,TaskPath,State
Get-ScheduledTaskInfo -TaskName <TASK_NAME> -TaskPath <TASK_PATH>
schtasks /query /fo LIST /v | Select-String -Pattern 'Backup|Historian|PI|Archive' -Context 0,3

# 4) 备份访问、ACL 变更、账号与进程审计（时间窗按现场调整）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4625,4648,4670,4672,4688,4720,4722,4738,4663,4656,5140,5145,1102; StartTime=[datetime]'<START_TIME>'; EndTime=[datetime]'<END_TIME>'} -MaxEvents 1000 |
  Where-Object { $_.Message -match '<SHARE_NAME>|<BACKUP_PATH>|<PI_ARCHIVE_DIR>|<PI_LOG_DIR>|<USER>' } |
  Select-Object TimeCreated, Id, ProviderName, Message | Format-Table -Wrap

# 5) Sysmon 线索（若部署 Sysmon：进程、网络、文件创建、注册表、删除）
Get-WinEvent -LogName 'Microsoft-Windows-Sysmon/Operational' -MaxEvents 1000 |
  Where-Object { $_.Id -in 1,3,11,13,23 -and $_.Message -match '<BACKUP_PATH>|<PI_ARCHIVE_DIR>|pibackup|pidiag|piconfig' } |
  Select-Object TimeCreated, Id, Message

# 6) 当前审计策略（确认 4663/5145 等是否具备产生条件；只读）
auditpol /get /category:*
```

```bash
# 可选：PI/Linux 侧日志目录与归档时间线（若部署于 Linux 或共享导出目录）
ls -l <PI_ARCHIVE_DIR> 2>/dev/null | tail -20
grep -Ei 'backup|restore|write|access|denied|error|identity|mapping' <PI_LOG_DIR>/<PI_LOG_FILE> 2>/dev/null | tail -100
stat -c '%n %s %y' <PI_ARCHIVE_DIR>/*.dat 2>/dev/null | tail -20
```

参数就地说明：`Get-Service`/`Get-ChildItem` 只读列出 PI 服务与归档/日志文件；`Get-SmbShareAccess` 与 `icacls` 读取共享级和 NTFS 级权限；`Get-SmbSession` 查看当前 SMB 会话（客户端/账号/打开数）；`Get-ScheduledTaskInfo` 读取上次/下次运行与结果；`Get-WinEvent` 按事件 ID 与时间窗筛选，`-MaxEvents` 限制量；`auditpol /get` 只读确认为何某些事件未出现。

## 预期输出或字段样例

- PI 服务与目录样例（合成）：`PI Data Archive` 服务为 `Running`；归档文件 `<PI_ARCHIVE_DIR>/<ARCHIVE_NAME>.dat`，`LastWriteTime` 规律递增；日志 `<PI_LOG_DIR>/<PI_LOG_FILE>` 出现启动、接口连接、写入拒绝/身份映射失败记录。
- 共享 ACL 样例（合成）：

```text
Name                 Path                 Account             Rights
BACKUP$              E:\Backup            <DOMAIN>\svc-backup  Full
BACKUP$              E:\Backup            <DOMAIN>\backup-adm  Modify
BACKUP$              E:\Backup            Everyone             Read   ← 需整改（示例）
```

- 事件样例：`4624` 登录类型 3（网络 SMB）来自备份主机、登录类型 10（RDP）；`4648` 显式凭据登录；`5140`/`5145` 访问 `<SHARE_NAME>` 与文件；`4663` 对备份/归档文件写入；`4670` 权限变更；`4688` 运行 `robocopy`/`pibackup`/`piconfig`（如开启命令行审计）；`4720`/`4738` 账号变更；`1102` 日志清空。
- 备份任务样例：`LastRunTime=2026-12-24 01:00:00`、`LastTaskResult=0`（成功）、下次运行时间；结果非 0 或长期未运行按备份缺口记录。
- 配置变更字段样例：`change_time`、`operator=<USER>`、`source_host=<ENG_HOST>`、`object=<PI_POINT|AF_TEMPLATE|SHARE_ACL|TASK>`、`before=<HASH_OR_SUMMARY>`、`after=<HASH_OR_SUMMARY>`、`ticket=<TICKET>`。

## 失败或空结果判据

- 读取 `<PI_ARCHIVE_DIR>`/`<PI_LOG_DIR>` 报 `Access denied`/路径不存在：权限不足、路径非默认（如高可用/自定义安装）或服务未安装；核对部署文档与目录归属，记录“无法核对”，不修改权限。
- `Get-SmbShareAccess` 报找不到共享：共享名错误、SMB1/SMB3 配置不同或已迁移；先 `Get-SmbShare` 列出现有共享再核对。
- 事件查询为空：`<START_TIME>`/`<END_TIME>` 时区或时间窗错误、日志已轮转/清除、源主机未审计，或 `4663`/`5145` 需要对象访问/详细文件共享审计策略（SACL/`auditpol`）才会产生；空结果不等于无访问，需用 `auditpol /get /category:*` 与现有日志大小核对。
- `Get-ScheduledTaskInfo` 报任务不存在：任务名/路径错误或备份由第三方工具（Veeam 等）调度；记录实际工具与日志位置。
- 日志/备份任务显示非 0 退出码或上次运行时间远超计划：备份异常；按备份恢复目标与保留策略核对，不修改计划任务。
- 仅有服务运行而无归档更新时间：可能无采集写入或写入失败；结合 PI 接口/连接器日志与点位质量码判断，不把服务 Running 当作采集正常。

## 对应事件与日志字段

- Windows 安全日志：`4624`（`LogonType` 3/10/4、`TargetUserName`、`IpAddress`）、`4625`（失败登录）、`4648`（显式凭据）、`4670`（权限更改）、`4672`（特权分配）、`4688`（新进程与命令行，需开启命令行审计）、`4663`/`4656`（对象访问，需 SACL）、`5140`/`5145`（网络共享访问与详细文件审核）、`4720`/`4722`/`4738`（账号创建/启用/修改）、`1102`（审计日志清除）；系统日志服务/共享/任务相关事件按现场核对。
- Sysmon：`1`（ProcessCreate，含父进程与命令行）、`3`（NetworkConnect）、`11`（FileCreate）、`13`（RegistryEvent）、`23`（FileDelete）；日志路径 `Microsoft-Windows-Sysmon/Operational`。
- PI System 日志：PI Data Archive/接口/服务消息日志（`<PI_LOG_DIR>`）、PI AF 配置变更/审计（如启用）、备份/归档操作日志；字段建议 `timestamp`、`host`、`source_service`、`event_type`、`point/object`、`user/identity`、`result`、`error_code`。
- 备份日志：备份任务名/作业号、开始/结束时间、源/目标路径、文件数/大小、校验/哈希、结果码、操作者/调度账号；日志位置 `<BACKUP_LOG>`。
- 规则方向：非备份账号/非备份主机在维护窗口外访问或写入备份共享/归档目录；ACL 或共享权限变更（尤其新增 `Everyone`/普通用户写权限）；备份计划任务被修改/禁用或长期未成功；采集账号交互登录（RDP/控制台）或加入管理员组；PI 管理员/PI Identity 权限集中变更；X 小时外归档文件被非采集进程改写；审计日志清空或审计策略变更。Sigma/KQL 可按上述事件 ID 与字段实现，关联账号、来源主机与工单。

## 误报与调优

- 计划内备份窗口、保留清理、归档文件滚动、接口故障后的自动回填（backfill）会产生文件更新与高流量；与备份/采集作业时间表核对。
- 高可用切换、Historian 服务器迁移、DR 演练、虚拟机快照/异地复制会产生归档访问与大量文件变更；纳入演练窗口。
- IT/厂商远程维护会使用 RDP 与管理员账号；限定来源与工单，避免把正常运维直接判为攻击。
- 备份账号可能需要遍历/读取多目录，权限粒度需在功能与最小权限间平衡；基线以“专用账号+仅备份主机+审批”为主，不简单追求最小到不可运行。
- 文案与日志路径随 PI 版本/安装方式变化；规则字段采用可配置映射，不硬编码单一服务器名或盘符。

## 来源与许可

- 来源 1：AVEVA PI System 官方文档与安全配置指南目录（https://docs.aveva.com/ 或 AVEVA PI System 文档站点），包括 PI Data Archive、PI AF、PI Interfaces/Connectors、安全与身份映射主题；版本以现场为准；取得 2026-12-24；许可 AVEVA 文档版权，仅引用公开组件名与观测方向。
- 来源 2：Microsoft Windows 事件日志、SMB 共享/权限（`Get-SmbShareAccess`）、`icacls`、`auditpol`、计划任务与 Sysmon 官方文档（https://learn.microsoft.com/）；取得 2026-12-24；许可 Microsoft 文档条款。
- 来源 3：NIST SP 800-82r3《Guide to Operational Technology (OT) Security》（公开目录与摘要，备份/访问控制/审计主题）与 IEC 62443-3-3 备份与访问控制主题（公开摘要）；取得 2026-12-24；许可 NIST 公共领域与 IEC 标准版权（未复制正文）。
- 来源 4：库内 [PLC与SCADA平台/README.md](README.md)、[SiemensTIA与WinCC.md](SiemensTIA与WinCC.md)、[Schneider与MELSEC.md](Schneider与MELSEC.md)、[Studio5000与FactoryTalk.md](Studio5000与FactoryTalk.md) 的工程站与平台日志背景。
- 自写正文：项目补写，MIT 许可；适用条件：仅用于授权实验台/隔离环境与离线审计的 Historian/工程站备份访问控制核对；不写入归档、不改 ACL/共享、不恢复备份、不连接生产系统做写测试；组件路径与工具名写卡时按现场版本手册复核。
- 证据状态：文档核对（命令与字段对照 Microsoft/AVEVA 官方文档与公开安全指南，未在真实 PI/工程站环境执行）。
