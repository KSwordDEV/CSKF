# NetExec 横向模块与协议入口（R-WIN-14）

- 服务：SMB、WinRM、LDAP、MSSQL、RDP 等横向与域枚举入口 ｜ 端口：445/tcp（SMB）、5985/5986/tcp（WinRM）、389/636/tcp（LDAP）、1433/tcp（MSSQL）、3389/tcp（RDP） ｜ 动作：核对协议支持、凭据口令/哈希认证、共享与用户枚举、远程命令、凭据导出、Kerberoasting/AS-REP、域查询与 RDP 截图 ｜ 工具：`nxc`（NetExec 1.5.1，Kali Linux） ｜ 适用系统与版本：NetExec 1.5.1（Linux 客户端）；面向 Windows 10/11、Windows Server、Active Directory 与 MSSQL ｜ 前提：已获授权目标、有效账户口令或 NTLM 哈希；协议端口可达；导出 SAM/LSA/NTDS、远程执行和域查询需相应权限并在隔离靶场执行 ｜ 占位符：`<TARGET>`、`<DC>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<COMMAND>`、`<MODULE>`、`<OUTPUT_FILE>`、`<DNS_SERVER>`、`<COLLECTION>` ｜ 证据状态：文档核对

## 版本与协议入口

`nxc --version`
条件：开始测试前需要确认本机 NetExec 版本与发行分支时使用。
作用：输出版本行，例如 `1.5.1 - Yippie-Ki-Yay - Kali Linux`；不同版本的模块名、已移除模块与参数可能变化。
`nxc smb -h`
条件：需要核对 SMB 协议的认证、枚举、导出和执行参数时使用。
作用：显示 SMB 全部选项，包括 `--shares`、`--users`、`--groups`、`--local-groups`、`--pass-pol`、`--rid-brute`、`--sessions`、`--sam`、`--lsa`、`--ntds`、`--spider`、`--exec-method`、`--generate-st` 与 `-M`。
`nxc smb -L`
条件：需要查看当前版本可控的 SMB 模块清单时使用。
作用：列出低权限与高权限模块；标注 `[REMOVED]` 的模块已从当前版本移除，不能按旧文档直接调用。
`nxc ldap -h`
条件：需要核对 LDAP 域枚举、Kerberoasting、AS-REP、BloodHound 采集与查询参数时使用。
作用：显示 LDAP 选项，包括 `--asreproast <OUTPUT_FILE>`、`--kerberoasting/--kerberoast <OUTPUT_FILE>`、`--find-delegation`、`--bloodhound -c <COLLECTION>`、`--query`、`--dns-server` 与 `--use-ldaps`。
`nxc winrm -h`
条件：需要核对 WinRM 远程执行与 SAM/LSA/DPAPI 导出参数时使用。
作用：显示 WinRM 选项，包括 `-x`、`-X`、`--dump-method`、`--sam`、`--lsa`、`--dpapi` 与 `--port`。
`nxc mssql -h`
条件：需要核对 MSSQL 认证、数据库选择与查询参数时使用。
作用：显示 MSSQL 选项，包括 `-q/--query`、`-d/--database`、`--local-auth`、`--sam` 与默认端口 1433。
`nxc rdp -h`
条件：需要核对 RDP 截图、NLA 与超时参数时使用。
作用：显示 RDP 选项，包括 `--nla-screenshot`、`--screenshot`、`--screentime`、`--rdp-timeout`、`-u`、`-p` 与 `-H`；当前版本 RDP 协议未列出可用低权限/高权限模块。

## SMB 认证、枚举与远程执行

`nxc smb <TARGET> -u <USER> -p <PASSWORD> --shares`
条件：已获授权口令账户、445/tcp 可达且需要确认认证结果与共享访问权限时使用。
作用：发起 SMB 认证并枚举可访问共享；`Access denied` 可能来自账户、共享权限或 SMB 签名策略，不能只看单行结果。
`nxc smb <TARGET> -u <USER> -H <NTHASH> -d <DOMAIN> --shares`
条件：已持有有效 NTLM 哈希、目标主机接受哈希登录且测试在授权范围内时使用。
作用：使用哈希进行 SMB 认证并枚举共享；`-H` 格式错误会被解析拒绝，认证失败与空共享需分别记录。
`nxc smb <TARGET> -u <USER> -p <PASSWORD> --users --groups --local-groups --pass-pol`
条件：需要枚举域用户、全局组、本地组与密码策略时使用。
作用：读取账户、组和策略信息；权限不足时部分结果为空或返回拒绝，应保留错误分支。
`nxc smb <TARGET> -u <USER> -p <PASSWORD> --rid-brute`
条件：需要尝试 SMB RID 枚举或确认目标是否允许匿名/枚举时使用。
作用：按 RID 范围尝试解析用户与组名；大量请求可能触发审计告警或限速，应控制在授权范围内。
`nxc smb <TARGET> -u <USER> -p <PASSWORD> -x "<COMMAND>"`
条件：已获授权远程执行、具备管理员权限且目标 SMB/WMI 等执行路径可用时使用。
作用：在目标上执行命令；可用 `--exec-method` 选择 `wmiexec`、`smbexec`、`mmcexec` 或 `atexec`，输出回读还依赖共享与权限。
`nxc smb <TARGET> -u <USER> -p <PASSWORD> --sam --lsa --ntds`
条件：仅在明确授权且具备管理员/域控权限的隔离靶场中用于验证凭据导出检测时使用。
作用：尝试导出 SAM、LSA 或 NTDS 数据；这些操作会创建高价值目标与日志证据，测试后必须核对并清理输出文件。
`nxc smb <TARGET> -u <USER> -p <PASSWORD> -M <MODULE>`
条件：需要使用非 `[REMOVED]` 的 SMB 模块做漏洞或配置核对时使用。
作用：加载指定模块运行；`-M` 模块需先用 `nxc smb -L` 确认存在，模块参数通过 `-o` 传入。

## WinRM、LDAP、MSSQL 与 RDP

`nxc winrm <TARGET> -u <USER> -p <PASSWORD> -x "<COMMAND>"`
条件：WinRM 5985/5986 可达、账户具备远程管理权限且需要验证 WinRM 执行时使用。
作用：通过 WinRM 执行命令并显示结果；认证失败、端口不可达与 PowerShell 执行策略拒绝要分开判断。
`nxc winrm <TARGET> -u <USER> -H <NTHASH> --sam`
条件：仅在授权靶场且账户具备目标本地管理员权限时用于验证 WinRM 凭据访问分支。
作用：通过 WinRM 尝试导出 SAM；`--dump-method` 可选 `powershell` 或 `cmd`，导出文件属于敏感数据需清理。
`nxc ldap <DC> -u <USER> -p <PASSWORD> --kerberoasting <OUTPUT_FILE>`
条件：已获授权域账户、LDAP 389/636 可达且需要验证 Kerberoasting 防护与日志检测时使用。
作用：查询具有 SPN 的账户并保存 Kerberos 票据/哈希输出；输出文件格式与后续破解工具匹配，需安全保存并及时删除。
`nxc ldap <DC> -u <USER> -p <PASSWORD> --asreproast <OUTPUT_FILE>`
条件：已获授权域账户、域内存在无需预认证的账户且需要验证 AS-REP 防护时使用。
作用：枚举并尝试获取 AS-REP 响应并保存；未发现可攻击账户时输出可能为空，不代表 LDAP 不可达。
`nxc ldap <DC> -u <USER> -p <PASSWORD> --find-delegation`
条件：需要识别非约束/约束/基于资源的委派配置时使用。
作用：枚举委派相关属性与账户；查询结果需结合对象权限与业务用途判断，避免把正常服务配置误报为漏洞。
`nxc ldap <DC> -u <USER> -p <PASSWORD> --bloodhound -c All --dns-server <DNS_SERVER>`
条件：需要由 NetExec 直接采集 BloodHound 数据、DNS 可由指定服务器解析时使用。
作用：通过 LDAP 采集对象与关系数据并输出到当前目录；`-c` 可指定采集集合，`--use-ldaps` 可切换 LDAPS，实际采集范围受账户权限限制。
`nxc ldap <DC> -u <USER> -p <PASSWORD> --query "(objectClass=user)" "sAMAccountName"`
条件：需要执行自定义 LDAP 过滤器并只返回指定属性时使用。
作用：查询目录对象并显示匹配属性；过滤器或属性名错误会返回 LDAP 错误，应先在授权范围核对查询语义。
`nxc mssql <TARGET> -u <USER> -p <PASSWORD> -q "SELECT @@VERSION"`
条件：MSSQL 1433/tcp 可达、已获授权数据库账户且需要确认认证与版本时使用。
作用：执行查询并显示数据库版本；`--local-auth` 用于本地账户，`-d` 可指定数据库，权限不足时查询会失败。
`nxc rdp <TARGET> -u <USER> -p <PASSWORD> --nla-screenshot --screenshot`
条件：仅在授权靶场验证 RDP 截图/NLA 检测能力时使用。
作用：尝试 RDP 登录并请求截图；截图生成受 NLA、桌面会话与目标策略影响，失败时需区分认证、协议与图形采集限制。

判读：本机 WSL Kali 已核对 NetExec 1.5.1 的 `--version`、SMB/WinRM/LDAP/MSSQL/RDP 帮助与模块清单；SMB 模块清单包含低权限枚举、漏洞探测和高权限导出/提权模块，并明确列出已移除模块（如部分 coercion 与协议检查模块）。`nxc` 的实际远程认证与执行需在授权 Windows/AD 靶机验证；本卡不把帮助输出当作远程成功证据。`nxc smb -L`、`nxc ldap -L` 可用于确认本机版本可用模块。

## 预期输出与失败分支

- `Connection refused`、`timed out` 或端口不可达：目标未监听、网络 ACL 或防火墙阻断；与凭据错误分开记录。
- `STATUS_LOGON_FAILURE`、`Access is denied` 或 `NT_STATUS_NO_LOGON_SERVERS`：账户口令/哈希、域名、目标主机名解析或认证策略问题；核对 `<DOMAIN>` 与 `--local-auth` 适用性。
- `-M` 指定模块加载失败或提示不存在：先执行 `nxc smb -L` 查看模块清单；旧文档中的 `[REMOVED]` 模块不应继续调用。
- `--kerberoasting`/`--asreproast` 输出为空：账户权限、SPN 缺失或域内无符合条件对象；不代表 LDAP 查询失败。
- `--sam`/`--lsa`/`--ntds` 导出失败：权限不足、目标保护策略或远程注册表/服务不可用；仅在授权靶场继续排查。
- WinRM `-x` 无输出：可能已执行但回读失败，或认证/执行策略拒绝；结合目标日志和 `--dump-method` 区分。
- MSSQL `-q` 报语法或权限错误：核对默认数据库、`-d`、`--local-auth` 与目标版本；不要把查询失败误判为认证失败。

## 对应检测观测

- SMB：445/tcp 连接、SMB 认证失败与共享访问日志、Windows Security 4624/4625（登录类型 3）、4662（对象访问）、5140/5145（共享访问）；`--shares`、`--users`、`--rid-brute` 会形成可识别的枚举序列。
- LDAP：389/636/tcp 查询、4624 登录与目录服务审计；Kerberoasting/AS-REP 请求在 Kerberos 日志体现为 4769（RC4 等异常加密类型）与 4768/4771 组合。
- WinRM/RDP/MSSQL：5985/5986、3389、1433/tcp 连接与对应服务日志；WinRM 远程执行关注 WinRM/Operational 与 PowerShell 日志，RDP 登录关注 4624 类型 10/11 与 TermService 日志。
- 凭据导出与模块：SAM/LSA/NTDS 访问、服务创建、计划任务、远程注册表与共享写入；NetExec 进程、模块参数 `-M`、`--ntds`、`--sam --lsa` 可作为端点与网络侧告警线索。

## 来源与许可

- NetExec 1.5.1（Kali Linux 本机安装）：`nxc --version` 与 `nxc smb -h`、`nxc smb -L`、`nxc ldap -h`、`nxc winrm -h`、`nxc mssql -h`、`nxc rdp -h` 输出核对（2026-12-23）。
- NetExec 上游文档与 `nxc` 命令帮助：协议模块、`--shares`/`--users`/`--sam`/`--ntds`、LDAP Kerberoasting/AS-REP 与 BloodHound 采集参数；已移除模块标记随版本变化。
- Microsoft 文档：SMB、WinRM、LDAP、MSSQL、RDP 认证与 Windows 安全审计事件；Active Directory Kerberos 4768/4769/4771 说明。
- 许可：NetExec 按其项目许可；Kali Linux 工具包按各自上游许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
