# GPO 与 SYSVOL（R-LAT-06）

- 服务：Active Directory 组策略（GPO）与 SYSVOL 共享 ｜ 端口：445/tcp、135/tcp、389/tcp、636/tcp ｜ 动作：读取 GPO 权限与报告、枚举 SYSVOL 中的组策略文件与凭据线索 ｜ 工具：PowerShell GroupPolicy/ActiveDirectory 模块、NetExec ｜ 适用系统与版本：Windows PowerShell 7.4.15（GroupPolicy/ActiveDirectory）、Kali GNU/Linux Rolling（NetExec 1.5.1） ｜ 前提：仅限明确授权的 AD 靶场；已获得域账号或只读权限；SYSVOL 可访问且安装 GroupPolicy/RSAT 模块 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<GPO_NAME>`、`<OUTPUT_FILE>`、`<SYSVOL_PATH>`、`<SEARCH_PATTERN>` ｜ 证据状态：文档核对

## 读取 GPO 权限与策略内容

`Get-GPOReport -Name <GPO_NAME> -ReportType Xml -Path <OUTPUT_FILE>`
条件：在已安装 GroupPolicy 模块的授权 Windows 管理主机上执行，且当前账号能读取目标 GPO 时使用。
作用：导出 `<GPO_NAME>` 的 XML 报告，用于检查计算机/用户配置、脚本、计划任务和首选项；报告反映策略定义，不能单凭报告断言某台主机已实际应用。

`Get-GPPermissions -Name <GPO_NAME> -All -Server <DC>`
条件：需要核对哪些用户、组或计算机对目标 GPO 具备读/写/链接等权限时使用。
作用：列出 `<GPO_NAME>` 的全部安全筛选与委派权限；权限读取本身不改配置，发现高权限主体后仍需结合组关系和实际链接范围判断影响。

`nxc smb <DC> -u <USER> -p <PASSWORD> -d <DOMAIN> -M gpp_privileges`
条件：已获得授权域账号并可访问域控 SMB 共享，且 NetExec 模块列表包含该模块时使用。
作用：枚举组策略首选项中与本地权限、用户权限分配相关的配置线索并输出摘要；模块名与参数以当前 NetExec 版本 `-h` 为准，不同版本可能标记移除或改名。

`nxc smb <DC> -u <USER> -p <PASSWORD> -d <DOMAIN> -M gpp_autologin`
条件：已获得授权域账号并只读检查组策略首选项中的自动登录配置线索时使用。
作用：从 SYSVOL 的组策略首选项文件提取自动登录相关的用户名、口令或配置字段提示；现代 Windows 默认对 `cpassword` 做 AES 保护，是否能恢复明文取决于域配置与文件内容，且口令线索应按授权范围处理。

## 检查 SYSVOL 文件与凭据线索

`grep -R -n "<SEARCH_PATTERN>" <SYSVOL_PATH>`
条件：已把授权范围内的 SYSVOL 以只读方式挂载或复制到本地分析目录，且 `<SEARCH_PATTERN>` 明确限定为待查字段或标记时使用。
作用：查找组策略 XML、INI 与脚本中的配置字段；本地复制只读分析可避免直接对共享目录产生写入或锁文件，查找结果要结合文件用途、权限与是否实际被主机应用进行判读。

判读：GPO 与 SYSVOL 的基础身份命令见 [GPO 与 SYSVOL](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/GPO与SYSVOL.md)，域信任与域控定位见 [域与信任](../Windows横向/域与信任.md)。`gpp_privileges`、`gpp_autologin` 等模块来自本机 NetExec 1.5.1 模块列表；真实 SYSVOL 路径结构与域环境强相关，测试前应记录共享目录和待查字段。

## 预期输出与失败分支

- `Get-GPOReport` 报模块未加载或找不到 GPO：确认 GroupPolicy 模块已安装、GPO 名称正确以及当前账号有读取权限。
- 非域主机或连接不到域控：本机 PowerShell 测试显示非域主机访问 Active Directory Web 服务会报“找不到运行 Active Directory Web 服务的默认服务器”；必须在授权域环境中重新验证。
- `Get-GPPermissions` 返回访问拒绝：检查 `<DC>` 的 RSAT 远程服务、LDAP/ADWS 可达性与账号权限。
- NetExec 模块无输出或报模块不存在：核对 `nxc smb -L` 的模块列表，版本变化可能移除旧模块；不要用不存在的模块名伪造证据。
- grep 无匹配：SYSVOL 可能经过筛选、已应用高级加密或字段名称不同；应核对文件路径、编码与搜索模式，不把无匹配直接判定为无凭据。

## 对应检测观测

- 域控：5136 组策略对象修改、5145/4624 共享访问、SMB 对 SYSVOL/NETLOGON 的访问记录。
- 文件系统：SYSVOL 内 XML、INI、脚本文件的读取审计，尤其是组策略首选项目录的批量访问。
- 终端：策略刷新事件、脚本与计划任务执行记录；测试仅做只读检查时不应出现策略变更。
- 网络：域控 SMB/ADWS 连接、异常时间点与异常主机对 SYSVOL 的访问。

## 来源与许可

- 本机核对 Windows PowerShell 7.4.15 的 GroupPolicy/ActiveDirectory 模块可用性与非域失败分支，以及 NetExec 1.5.1 `smb -L` 模块列表中的 `gpp_privileges`、`gpp_autologin`；未在真实域控读取 GPO/SYSVOL。
- 组策略首选项与 `cpassword` 说明参考 Microsoft Learn 与公开 GPP 安全研究；工具许可按 Microsoft、NetExec 各自上游条款执行。
