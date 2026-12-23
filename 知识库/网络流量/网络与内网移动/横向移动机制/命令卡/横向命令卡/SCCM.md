# SCCM 管理面（R-LAT-07）

- 服务：Microsoft Configuration Manager（SCCM/MECM）站点服务器与客户端策略 ｜ 端口：80/tcp、443/tcp、445/tcp、135/tcp、8530/tcp、10123/tcp ｜ 动作：枚举 SCCM 站点线索、查询集合并验证设备集合成员规则 ｜ 工具：NetExec、PowerShell ConfigurationManager 模块、CIM/WMI ｜ 适用系统与版本：Kali GNU/Linux Rolling（NetExec 1.5.1）、Windows PowerShell 7.4.15（ConfigurationManager 模块） ｜ 前提：仅限明确授权的 SCCM 靶场；已获得只读或测试账号；需要站点驱动或管理员上下文；本机 Windows 未安装 ConfigurationManager 模块 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<SITE_SERVER>`、`<SITE_CODE>`、`<COLLECTION_NAME>`、`<DEVICE_RESOURCE_ID>`、`<NAMESPACE>` ｜ 证据状态：文档核对

## 枚举站点线索与集合

`nxc smb <DC> -u <USER> -p <PASSWORD> -d <DOMAIN> -M sccm-recon6`
条件：已获得授权域账号并可访问网络内的 SMB 服务，且 NetExec 当前版本模块列表包含 `sccm-recon6` 时使用。
作用：通过 SMB 与相关协议探测 SCCM 基础信息和管理点线索；输出中的服务端标识与站点名称应结合管理点、边界网络和授权范围复核。

`Get-CMDevice -CollectionName <COLLECTION_NAME> -SiteCode <SITE_CODE>`
条件：在已安装 ConfigurationManager 控制台的授权管理主机上，以连接站点的 PowerShell 驱动器（如站点代码对应的驱动器）执行，且账号可读取集合时使用。
作用：列出指定集合中的设备对象，确认集合范围、资源 ID 与设备名称；需要站点连接上下文，普通 PowerShell 会话未连接 SCCM 时会报驱动器或模块错误。

`Get-CMCollection -Name <COLLECTION_NAME> -SiteCode <SITE_CODE>`
条件：需要先确认集合存在、成员数量与限制集合关系时使用。
作用：读取目标集合对象及其属性；集合本身可能包含多层包含关系，应结合成员规则和站点权限判断集合的实际影响范围。

`Get-CimInstance -Namespace '<NAMESPACE>' -ClassName 'SMS_Collection' -ComputerName <SITE_SERVER>`
条件：在授权测试主机上验证站点服务器 WMI 命名空间可达，且账号具备远程 WMI 查询权限时使用。
作用：直接通过 CIM/WMI 查询 SMS 集合对象，作为 PowerShell 模块的替代观察面；`<NAMESPACE>` 需填写实际站点 WMI 命名空间，命名空间不存在或权限不足时返回相应错误。

## 验证集合成员规则变更

`Add-CMDeviceCollectionDirectMembershipRule -CollectionName <COLLECTION_NAME> -ResourceId <DEVICE_RESOURCE_ID>`
条件：仅在授权 SCCM 靶场中验证集合成员规则变更，且已记录初始成员、审批恢复步骤与测试设备时执行。
作用：为指定集合添加直接成员规则并返回规则对象；默认集合不能添加直接成员规则，执行前必须先确认目标不是默认集合，测试结束后按变更记录恢复设备成员关系。

判读：SCCM 基础配置与客户端命令见 [SCCM 命令](../Windows横向/SCCM命令.md)。本机 PowerShell 探针未发现 SCCM cmdlet，且对 `root/sms` 命名空间查询返回无效命名空间，因此本卡仅作命令文档核对；`Add-CMDeviceCollectionDirectMembershipRule` 的参数组合已按 Microsoft Learn 语法核对（`-CollectionName` 与 `-ResourceId`/`-Resource` 组合，或 `-CollectionId` 与 `-ResourceId` 组合）。

## 预期输出与失败分支

- PowerShell 报 `Get-CMDevice`/`Get-CMCollection` 不存在：未安装 ConfigurationManager 模块或未导入站点模块；需在 SCCM 管理主机执行。
- 报未连接到站点驱动器：先连接站点驱动器或指定 `-SiteCode`；普通 PowerShell 会话没有 SCCM 提供程序上下文。
- WMI 查询报无效命名空间或拒绝访问：核对 `<NAMESPACE>`、站点服务器名称、防火墙与 WMI 权限。
- 添加成员规则报默认集合或权限错误：默认集合禁止直接成员规则；仅对授权测试集合操作，并保留恢复记录。
- 网络超时或 SMB 不可达：检查管理点/站点服务器端口、防火墙、名称解析与测试网段限制。

## 对应检测观测

- SCCM 站点：集合属性、成员规则变更与管理员操作审计；关注非变更窗口的集合写入。
- Windows：WMI 远程查询日志、SMB 管理共享与 TCP 445/135 连接、ConfigurationManager 客户端策略请求。
- 域控：测试账号认证事件、异常主机对站点服务器的访问。
- 网络：管理点 80/443/8530、客户端端口 10123 与站点服务器之间的异常流量。

## 来源与许可

- 本机核对 Windows PowerShell 7.4.15 中 SCCM cmdlet 缺失与 `root/sms` WMI 命名空间错误，核对 NetExec 1.5.1 模块列表中的 `sccm-recon6`；Microsoft Learn 核对了 `Add-CMDeviceCollectionDirectMembershipRule` 的参数组合与默认集合限制。
- SCCM 文档与 cmdlet 许可归 Microsoft 所有；NetExec 按上游许可执行。
