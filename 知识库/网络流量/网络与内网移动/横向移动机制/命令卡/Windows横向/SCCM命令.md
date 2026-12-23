# SCCM 与站点管理命令（R-WIN-25）

- 服务：Microsoft Endpoint Configuration Manager（SCCM/MECM）站点管理、WMI 与 SQL 查询 ｜ 端口：135/tcp（RPC）、445/tcp（SMB）、1433/tcp（SCCM SQL Server，按环境）、80/tcp 或 443/tcp（管理点 HTTP/HTTPS）、8530/tcp 或 8531/tcp（WSUS/管理点常见端口，按部署） ｜ 动作：枚举设备、集合与应用程序，核对集合成员、查询站点数据库和管理类，验证授权部署路径 ｜ 工具：Configuration Manager PowerShell cmdlets（`Get-CMDevice`、`Get-CMCollection`、`Get-CMCollectionMember`、`Add-CMDeviceCollectionDirectMembershipRule`、`Start-CMApplicationDeployment`）、`Get-CimInstance`、`sqlcmd` ｜ 适用系统与版本：安装了 Configuration Manager 控制台/模块的 Windows PowerShell；Windows 10/11/Server 内置 CIM/WMI；Microsoft SQL Server `sqlcmd`（如已安装） ｜ 前提：已获授权 SCCM/端点管理测试范围；具有站点读取或管理权限；管理点/RPC/WMI/SQL 按实际部署可达 ｜ 占位符：`<SCCM_SERVER>`、`<SITE_CODE>`、`<COLLECTION>`、`<COLLECTION_ID>`、`<RESOURCE_ID>`、`<DEVICE>`、`<APPLICATION>`、`<QUERY>`、`<SCCM_SQL_SERVER>`、`<SCCM_DB>` ｜ 证据状态：文档核对

## Configuration Manager PowerShell 查询

`Get-CMDevice -Name '<DEVICE>' | Select-Object Name,ResourceID,DeviceOS`
条件：已连接 Configuration Manager PowerShell 管理环境，需要定位指定授权测试设备时使用。
作用：返回设备名称、资源 ID 与操作系统，供后续集合和部署查询使用。
`Get-CMCollection -Name '<COLLECTION>' | Select-Object Name,CollectionID,MemberCount`
条件：需要核对集合名称、ID 和成员数时使用。
作用：读取集合对象属性；`Get-CMCollection` 需在已加载 Configuration Manager 模块的 PowerShell 会话执行。
`Get-CMCollectionMember -CollectionName '<COLLECTION>' | Select-Object -First 20 Name,ResourceID`
条件：需要查看集合成员列表且集合规模较大时使用。
作用：限制返回前 20 条用于核对；`-First 20` 应在获取列表后限制输出，避免拉取过大结果。
`Add-CMDeviceCollectionDirectMembershipRule -CollectionName '<COLLECTION>' -ResourceId <RESOURCE_ID>`
条件：仅在已获书面授权的 SCCM 靶场需要验证直接成员规则时使用。
作用：向集合添加指定资源 ID 的直接成员规则；这是修改操作，应保存原集合成员并在测试后移除。默认集合不允许添加直接成员规则，且需从站点 PowerShell 上下文运行。
`Add-CMDeviceCollectionDirectMembershipRule -CollectionId '<COLLECTION_ID>' -ResourceId <RESOURCE_ID>`
条件：已知集合 ID 时可替代 `-CollectionName` 的授权测试场景使用。
作用：按集合 ID 添加直接成员规则；避免在名称相近的集合上误操作。

## 应用程序与部署核对

`Get-CMApplication | Where-Object { $_.LocalizedDisplayName -eq '<APPLICATION>' } | Select-Object LocalizedDisplayName,PackageID`
条件：需要核对目标应用名称与 PackageID 时使用。
作用：过滤应用程序对象并显示标识字段；输出可保存到工单证据。
`Start-CMApplicationDeployment -CollectionName '<COLLECTION>' -Name '<APPLICATION>' -DeployPurpose Available`
条件：仅在授权 SCCM 靶场验证应用程序部署流程时使用。
作用：向指定集合创建或更新应用部署；属于高影响修改操作，执行前确认测试集合、部署目标和回滚计划。

## WMI/CIM 与站点数据库查询

`Get-CimInstance -ComputerName '<SCCM_SERVER>' -Namespace 'root\sms\site_<SITE_CODE>' -ClassName SMS_R_System | Select-Object -First 20 Name,ResourceID`
条件：已获授权且能够访问 SCCM 提供程序 WMI/CIM 命名空间，需要使用不依赖 Configuration Manager 模块的读取方式时使用。
作用：查询站点发现设备记录；`root\sms\site_<SITE_CODE>` 需替换为实际站点代码。
`Get-CimInstance -ComputerName '<SCCM_SERVER>' -Namespace 'root\sms\site_<SITE_CODE>' -ClassName SMS_Collection | Select-Object -First 20 Name,CollectionID,MemberCount`
条件：需要从 WMI 枚举集合对象时使用。
作用：读取集合名称、ID 和成员数；访问权限与命名空间可用性需按实际站点核对。
`Get-CimInstance -ComputerName '<SCCM_SERVER>' -Namespace 'root\sms\site_<SITE_CODE>' -ClassName SMS_Application | Where-Object { $_.LocalizedDisplayName -eq '<APPLICATION>' } | Select-Object LocalizedDisplayName,PackageID`
条件：需要从 WMI 核对应用程序对象时使用。
作用：过滤目标应用并输出标识字段；与 PowerShell 模块查询结果可交叉验证。
`sqlcmd -S '<SCCM_SQL_SERVER>' -d '<SCCM_DB>' -Q "<QUERY>"`
条件：已获授权只读查询 SCCM 站点数据库，且本机有 `sqlcmd` 和数据库连接权限时使用。
作用：执行站点数据库查询；应使用只读账号并严格限制查询范围，禁止导出非授权数据。

## 本机测量与判读说明

本机 Windows PowerShell 7.4.15 未安装 Configuration Manager 模块，已核对 `Get-CMDevice`、`Get-CMCollection`、`Add-CMDeviceCollectionDirectMembershipRule` 命令不存在；`Get-CimInstance` 查询 `root\sms` 命名空间返回 `无效命名空间`，说明当前主机没有 SCCM 提供程序。`Add-CMDeviceCollectionDirectMembershipRule` 的 `-CollectionName`/`-ResourceId` 与 `-CollectionId`/`-ResourceId` 参数组合已按 Microsoft Learn 文档核对；实际执行需在授权 SCCM 站点驱动的 PowerShell 上下文验证。本卡证据按文档核对。

## 预期输出与失败分支

- `The term 'Get-CMDevice' is not recognized`：未加载 Configuration Manager 模块或当前主机不是 SCCM 管理终端。
- `Unable to connect to the site provider`、`SMS Provider` 错误：站点提供程序不可达、权限不足或命名空间/站点代码错误；核对 `<SCCM_SERVER>` 与 `<SITE_CODE>`。
- `无效命名空间`（`Invalid namespace`）：当前主机未安装 SCCM 提供程序或 `root\sms` 不存在；这是非站点主机的常见结果。
- `Access denied`、`Access is denied`：当前账户缺少集合、设备或站点对象的读取/管理权限。
- `Add-CMDeviceCollectionDirectMembershipRule` 报默认集合限制、缺少参数或站点上下文错误：默认集合不允许直接成员规则；应从站点驱动的 PowerShell 会话运行并核对 `-CollectionName`/`-CollectionId`。
- `Start-CMApplicationDeployment` 报部署失败或集合不可部署：集合/应用不存在、账户无权限或部署策略拒绝；记录失败结果，不重复修改生产对象。
- `sqlcmd` 连接失败或登录错误：SQL 服务不可达、实例名/端口错误、账号权限不足或加密设置不匹配；使用只读授权账号核对。

## 对应检测观测

- SCCM 管理审计：站点服务器上的管理状态消息、配置管理器审计日志、管理点 IIS 日志和提供程序访问事件；关注批量设备/集合/应用查询与异常部署。
- 目录与集合变更：集合直接成员规则变更、应用部署创建/更新、站点角色或管理账号修改；这些操作应在变更管理中有工单，且默认集合规则变化应重点告警。
- 网络：135/tcp、445/tcp、1433/tcp、80/443/tcp、8530/8531/tcp 的管理流量；管理点与站点服务器连接基线；异常主机突然访问 SCCM SQL 或 SMS Provider 端口需要复核。
- 端点：PowerShell 脚本块日志、`ConfigurationManager` 模块调用、`sqlcmd` 进程与查询文本、`Add-CMDeviceCollectionDirectMembershipRule`/`Start-CMApplicationDeployment` 事件；结合 EDR 关联同一账户短时间内枚举设备与修改集合的行为。

## 来源与许可

- Microsoft Learn Configuration Manager cmdlets 文档：`Get-CMDevice`、`Get-CMCollection`、`Get-CMCollectionMember`、`Add-CMDeviceCollectionDirectMembershipRule`（`-CollectionName`/`-CollectionId` 与 `-ResourceId` 参数、默认集合限制）、`Start-CMApplicationDeployment`（2026-12-23 核对）。
- Microsoft Configuration Manager WMI 提供程序命名空间 `root\sms\site_<SITE_CODE>` 与 `SMS_R_System`、`SMS_Collection`、`SMS_Application` 类文档；Windows 10 Pro 本机非站点命名空间错误核对。
- Microsoft SQL Server `sqlcmd` 文档；本机未安装 SCCM 站点或 SQL Server 实例，实际执行需在授权靶场验证。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [Windows Impacket PSExec](impacket-PSExec.md) ｜ [横向检测映射](../../检测映射.md) ｜ [Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
