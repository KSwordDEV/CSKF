# ACL 与 BloodHound 路径（R-LAT-05）

- 服务：Active Directory ACL、对象权限与 BloodHound 关系图采集 ｜ 端口：389/tcp、636/tcp、445/tcp、135/tcp ｜ 动作：采集域关系图、枚举对象权限、只读检查 DACL 与委派关系 ｜ 工具：`bloodhound-python`、`bloodhound-ce-python`、`nxc`、`impacket-dacledit` ｜ 适用系统与版本：Kali GNU/Linux Rolling（BloodHound Python 采集器、NetExec 1.5.1、Impacket 0.13.1） ｜ 前提：仅限明确授权的 AD 靶场；已获得只读或测试账号；LDAP 与 SMB 可达；采集数据只用于授权分析 ｜ 占位符：`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<DC_IP>`、`<NAMESPACE_SERVER>`、`<OUTPUT_PREFIX>`、`<TARGET_DN>`、`<PRINCIPAL>` ｜ 证据状态：文档核对

## 采集关系图与读取 ACL

`bloodhound-python -d <DOMAIN> -u <USER> -p <PASSWORD> -ns <NAMESPACE_SERVER> -dc <DC_IP> -c All --zip -op <OUTPUT_PREFIX>`
条件：已获得授权域账号，且域控 LDAP、DNS 名称解析可达时使用。
作用：按 `All` 集合方法采集用户、组、计算机、ACL、信任与远程访问关系并打包为 zip；`All` 不包含 LoggedOn 等需要目标主机采集的方法，缺项应补充指定 `-c` 采集或说明未覆盖。

`bloodhound-ce-python -d <DOMAIN> -u <USER> -p <PASSWORD> -ns <NAMESPACE_SERVER> -dc <DC_IP> -c All --zip -op <OUTPUT_PREFIX>`
条件：使用 BloodHound Community Edition 数据模型，且已安装 CE 采集器时使用。
作用：按 CE 版本支持的集合方法采集关系图；CE 与 Legacy 的部分边类型和节点属性命名不同，导入前应核对目标 BloodHound 版本。

`nxc ldap <DC_IP> -u <USER> -p <PASSWORD> -d <DOMAIN> --bloodhound -c All`
条件：已安装 NetExec 且 LDAP/SMB 可达，需要从 Linux 侧直接采集 BloodHound 数据时使用。
作用：调用 LDAP BloodHound 采集并输出压缩数据；采集范围、认证方式与 `bloodhound-python` 可能有差异，应以实际输出文件为准。

`impacket-dacledit '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC_IP> -target-dn <TARGET_DN> -principal <PRINCIPAL> -action read`
条件：已明确授权只读检查某个对象的目标权限，并知道对象 DN 与待核对主体时使用。
作用：读取目标对象 DACL 中与 `<PRINCIPAL>` 相关的 ACE，辅助确认 BloodHound 图中的写权限边；`read` 不改写 ACL，写入操作必须另行审批并准备恢复。

判读：Windows 侧的 ACL 查询命令见 [ACL 查询](../Windows横向/ACL查询.md)，图形化导入和边判读见 [BloodHound 采集](../Windows横向/BloodHound采集.md)。ACL 写入、所有权、继承与 RBCD 属于状态变更，本卡只覆盖只读枚举和关系图采集；`impacket-dacledit -action write` 等动作不在常规只读卡内。

## 预期输出与失败分支

- LDAP 绑定失败、`InvalidCredentials` 或权限不足：确认账号口令/哈希、认证方式、域 FQDN 与 `<DC_IP>` 是否匹配。
- DNS 查询失败或采集数据为空：检查 `-ns <NAMESPACE_SERVER>`、`-dc <DC_IP>` 与目标主机名解析；BloodHound 对名称解析较敏感。
- zip 未生成或 JSON 文件不完整：查看采集器日志中的 LDAP 查询错误、超时和集合方法支持情况。
- `dacledit` 返回对象不存在或无法读取安全描述符：确认 `<TARGET_DN>` 的 DN 拼写、LDAP 端口与权限；只读读取失败不能直接推断 ACL 为空。
- BloodHound 导入后边缺失：区分采集方法未覆盖、权限过滤、数据版本差异和真正的 ACL 缺失。

## 对应检测观测

- 域控 LDAP：大量枚举查询、`nTSecurityDescriptor` 读取、异常来源主机与短时间重复连接。
- 域事件：4662 目录服务访问、5136 属性修改；重点关注 ACL、所有权和 RBCD 相关属性变化。
- 网络：LDAP/LDAPS、SMB 到域控的连接与异常 SMB 共享访问。
- 端点：采集工具生成的 zip/JSON 与本地分析数据库；测试完成后按授权范围清理测试主机上的临时数据。

## 来源与许可

- 本机核对 Kali GNU/Linux Rolling 中 `bloodhound-python --help`、`bloodhound-ce-python --help`、`nxc ldap -h` 与 Impacket 0.13.1 `dacledit -h`；未在真实域控执行采集。
- BloodHound 与采集器许可遵循上游仓库；ACL 语义参考 Microsoft Learn Active Directory 权限文档。
