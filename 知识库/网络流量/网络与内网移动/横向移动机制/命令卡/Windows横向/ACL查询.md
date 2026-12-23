# ACL 与对象权限查询命令（R-WIN-18）

- 服务：Windows 文件系统与 Active Directory 对象 DACL 查询（SMB/LDAP/RPC） ｜ 端口：445/tcp（SMB）、389/636/tcp（LDAP/LDAPS）、135/tcp（RPC） ｜ 动作：查看文件、目录与 AD 对象的 ACL、所有者、继承权限及指定主体有效 ACE ｜ 工具：`Get-Acl`、`icacls.exe`、`dsacls.exe`、`impacket-dacledit` ｜ 适用系统与版本：Windows PowerShell 7.4.15；Windows 10/11/Server 内置 `icacls.exe`、`dsacls.exe`；Impacket v0.13.1 ｜ 前提：已获授权目标；本地 ACL 查询需要文件/目录读取权限；AD ACL 查询需要目录对象读取权限和可达域控 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<PATH>`、`<OBJECT_DN>`、`<PRINCIPAL>`、`<ACL_FILE>` ｜ 证据状态：靶场实测

## 文件与目录 ACL 查询

`Get-Acl -Path '<PATH>' | Format-List Path,Owner,AccessToString`
条件：需要查看本地或已授权共享路径的所有者与完整 ACL 文本表示时使用。
作用：返回路径、所有者与访问控制项摘要；本地文件路径已在隔离主机实测可读取。
`Get-Acl -Path '<PATH>' | Select-Object -ExpandProperty Access | Format-Table IdentityReference,FileSystemRights,AccessControlType,IsInherited`
条件：需要逐条核对 ACE、权限类型和是否继承时使用。
作用：展开 ACL 访问规则对象，适合发现额外写权限、继承权限和异常主体。
`icacls '<PATH>'`
条件：需要系统自带命令行方式查看文件或目录 DACL 时使用。
作用：输出身份、权限掩码和继承标记；本机已实测 `icacls` 输出权限（如 `(I)(M)`、`(I)(F)`）与 `Get-Acl` 可交叉核对。
`icacls '<PATH>' /save <ACL_FILE> /T`
条件：需要在测试前保存目录 ACL 基准以便恢复核对时使用。
作用：将 ACL 保存为文件；修改权限前应保留恢复基准，避免不可逆变更。

## Active Directory 对象 ACL 查询

`Get-Acl -Path 'AD:<OBJECT_DN>'`
条件：已加载 ActiveDirectory 模块且当前主机/凭据可访问目录提供程序时使用。
作用：通过 AD 提供程序读取对象的 Owner 与 Access 规则；路径应为可分辨名称。
`(Get-Acl -Path 'AD:<OBJECT_DN>').Access | Format-Table IdentityReference,ActiveDirectoryRights,AccessControlType,IsInherited`
条件：需要展开 AD 对象 ACE 并查看 `ActiveDirectoryRights` 时使用。
作用：查看目录对象权限类型，例如 `GenericAll`、`WriteDacl`、`ExtendedRight` 等；应与目标对象类型和业务用途结合判断。
`dsacls "\\<DC>\<OBJECT_DN>"`
条件：RSAT 目录服务工具可用，需要核对特定域控上的对象 ACL 时使用。
作用：显示对象的 DACL 和安全描述符；对象路径遵循 RFC 1779 可分辨名称格式，具体参数可用 `dsacls /?` 核对。
`dsacls "\\<DC>\<OBJECT_DN>" /I:T`
条件：需要显示继承权限并确认继承来源时使用。
作用：按 `dsacls` 的 `/I` 继承选项输出 ACE；只读查询不应携带 `/G`、`/R`、`/D` 等修改参数。
`Get-ADUser -Identity <USER> -Properties nTSecurityDescriptor`
条件：需要查看用户对象安全描述符原始属性时使用。
作用：读取用户对象的 `nTSecurityDescriptor`，可结合 `Get-Acl` 或对象属性分析权限。

## Impacket DACL 读取与核对

`impacket-dacledit '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -target-dn '<OBJECT_DN>' -principal '<PRINCIPAL>' -action read`
条件：Linux 客户端已安装 Impacket v0.13.1，已获授权目标对象和域账户，需要从 LDAP 读取 DACL 时使用。
作用：以 `read` 动作解析目标对象 DACL 并针对指定主体显示匹配 ACE；`-principal` 可用名称、SID 或 DN。
`impacket-dacledit '<DOMAIN>/<USER>@<DC>' -hashes :<NTHASH> -dc-ip <DC> -target-dn '<OBJECT_DN>' -principal '<PRINCIPAL>' -action read`
条件：已持有有效 NTLM 哈希且目标允许哈希认证时使用。
作用：以哈希认证读取 DACL；认证失败与 ACL 读取权限不足需分别判断。

## 本机测量与判读说明

本机 Windows PowerShell 7.4.15 已实测 `Get-Acl` 读取临时文件 Owner/Access 规则，以及 `icacls` 输出相同文件 DACL；`dsacls /?` 已核对语法，支持 RFC 1779 对象路径和 `/I:TSP`、`/G`、`/R`、`/D` 等选项。Impacket v0.13.1 `dacledit.py -h` 已核对 `-target-dn`、`-principal`、`-action read/write/remove/backup/restore`、`-rights` 等参数。本机没有域控，AD 对象 ACL 的实际输出需在授权域靶场复核。

## 预期输出与失败分支

- `Access is denied`、`拒绝访问`：调用账户缺少文件/目录读取或 AD 对象读取权限；非提权会话可能无法读取某些安全描述符。
- `找不到运行 Active Directory Web 服务的默认服务器。` 或 AD 提供程序错误：当前主机未加入域、AD Web 服务不可达或 `AD:` 路径无法解析。
- `dsacls` 报对象路径格式错误：核对 RFC 1779 DN 中的逗号、转义字符与 `\\<DC>\` 前缀；域名或端口不一致时检查目标域控。
- `impacket-dacledit` 报 `LDAPInvalidCredentialsResult`、`invalidCredentials`：用户名、域、口令或哈希格式错误；LDAP 签名要求不满足时排查通道绑定与签名策略。
- ACL 中没有目标主体：可能权限来自组、SID 映射缺失或继承/对象类型不匹配；不要把“未直接显示主体”当作没有权限。
- `Get-Acl` 在 AD 对象上显示异常属性：先把 `nTSecurityDescriptor` 与 `dsacls`/`dacledit` 结果交叉核对，避免只凭表格列判断 DACL。

## 对应检测观测

- 文件与共享：Windows Security 4663（对象访问）、4656（句柄请求）、5140/5145（共享访问）；`icacls`/`Get-Acl` 的批量读取通常表现为对多个路径的连续访问。
- 目录对象：启用目录服务访问审计时的 4662（`Read Property` 等访问掩码）、5136（对象属性修改）以及 LDAP 查询流量；针对 `nTSecurityDescriptor` 或 `msDS-AllowedToActOnBehalfOfOtherIdentity` 的读取需重点核对。
- 端点：`dsacls.exe`、`icacls.exe`、PowerShell 脚本块日志和 Impacket Python 命令行参数；本地 ACL 修改还应关注 4670（权限更改）以及备份/恢复操作。
- 权限变更后续：DACL 修改后如果出现新授权主体访问、Kerberos 票据异常或高权限操作，应与本卡读取阶段的事件时间线关联。

## 来源与许可

- Microsoft PowerShell `Get-Acl` 文档与 Windows 10 Pro 本机实测：文件 Owner/Access 规则读取与 `icacls` 交叉核对（2026-12-23）。
- Microsoft `dsacls` 文档与本机 `dsacls /?` 输出：RFC 1779 对象路径、`/I:TSP`、`/G`、`/R`、`/D`、`/S`、`/T`、`/A` 等参数（2026-12-23）。
- Impacket v0.13.1（Kali Linux 本机安装）：`dacledit.py -h` 参数核对（2026-12-23）；实际 AD 对象 DACL 读取需在授权域靶场验证。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [AD 枚举命令](AD枚举.md) ｜ [RBCD 与 Shadow Credentials](RBCD与ShadowCredentials.md) ｜ [横向检测映射](../../检测映射.md) ｜ [Windows 审计证据](../../../../../检测响应/Windows审计证据/README.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Impacket 按其 BSD 风格许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
