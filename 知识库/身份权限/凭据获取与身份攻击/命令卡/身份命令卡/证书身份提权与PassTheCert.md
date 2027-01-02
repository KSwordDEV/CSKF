# 证书身份映射与 PassTheCert 提权（R-KALI-183）

- 服务：Active Directory 证书身份映射、LDAP/Schannel 证书认证与目录权限修改 ｜ 端口：636/tcp、389/tcp ｜ 动作：用证书经 Schannel 查询身份、授予 DCSync/RBCD 权限、添加机器账户、恢复目录属性 ｜ 工具：`PassTheCert.exe`、`passthecert.py`、`certipy-ad` ｜ 适用系统与版本：AlmondOffSec/PassTheCert 提交 `b210d0f16e`（2026-08-24，C# 与 Python 两版，仓库无二进制 release）；Kali GNU/Linux Rolling 的 Certipy v5.1.0（提交 `e916eefe`，命令名仅 `certipy-ad`）；Python 版按 Impacket v0.10.0 文档编写，Kali Impacket 0.13.1 兼容性未实测 ｜ 前提：仅限书面授权的 AD/ADCS 隔离靶场；持有合法测试证书或按授权流程取得的证书与私钥；目录写操作会修改 `nTSecurityDescriptor`、`msDS-AllowedToActOnBehalfOfOtherIdentity`、账户/组/SPN，测试前必须备份原值、保存恢复文件并登记清理；不得对真实域或非授权对象执行 ｜ 占位符：`<DC>`、`<PFX_FILE>`、`<PFX_PASSWORD>`、`<CERT_CRT>`、`<CERT_KEY>`、`<DOMAIN_DN>`、`<DOMAIN>`、`<USER_SID>`、`<RESTORE_FILE>`、`<TARGET_DN>`、`<DELEGATE_SID>`、`<COMPUTER_NAME>`、`<DC_IP>`、`<TARGET_USER>`、`<TARGET_COMPUTER>`、`<FROM_COMPUTER>` ｜ 证据状态：文档核对

## PassTheCert（C#）

`PassTheCert.exe --server <DC> --cert-path <PFX_FILE> --whoami`
条件：已取得授权测试证书，需要确认域控是否接受该证书经 LDAP Schannel 认证以及证书映射到哪个账户时使用。
作用：默认经 LDAPS（636/tcp）做 Schannel 认证并查询 LDAP `whoami`，输出 `u:<DOMAIN>\<account>` 形式的身份；认证被拒绝时会在连接或查询阶段报错，需结合错误信息排查证书信任、EKU 与映射配置。`--start-tls` 改为 389/tcp 加 StartTLS；PFX 有口令时加 `--cert-password <PFX_PASSWORD>`。

`PassTheCert.exe --server <DC> --cert-path <PFX_FILE> --elevate --target "<DOMAIN_DN>" --sid <USER_SID>`
条件：靶场中已确认证书对应的目录账户可写域对象，需要验证“为指定 SID 授予 DCSync 复制权限”的提权路径时使用。
作用：修改域对象 `nTSecurityDescriptor`，为 `<USER_SID>` 增加 `DS-Replication-Get-Changes` 与 `DS-Replication-Get-Changes-All` 权限；工具会先把原安全描述符保存到磁盘并打印恢复命令与文件名，必须保管该 `<RESTORE_FILE>`。

`PassTheCert.exe --server <DC> --cert-path <PFX_FILE> --elevate --target "<DOMAIN_DN>" --restore "<RESTORE_FILE>"`
条件：完成提权验证或测试中断后，需要把域对象安全描述符恢复为测试前值时使用；若原值本身为空，则用 `--restore clear` 清除属性。
作用：从 `<RESTORE_FILE>` 还原 `nTSecurityDescriptor` 并输出 `Success`；恢复后应复查复制权限已收回，不能只删除本地恢复文件而不执行还原。

`PassTheCert.exe --server <DC> --cert-path <PFX_FILE> --rbcd --target "<TARGET_DN>" --sid <DELEGATE_SID>`
条件：授权测试 RBCD 路径，且证书映射账户对目标计算机对象有 `WriteProperty` 权限时使用。
作用：把 `<DELEGATE_SID>` 写入目标计算机的 `msDS-AllowedToActOnBehalfOfOtherIdentity`；原值非空时会保存恢复文件，原值为空时可用 `--restore clear` 清理；通常与 `getST.py` 复测后恢复。

`PassTheCert.exe --server <DC> --cert-path <PFX_FILE> --add-computer --computer-name <COMPUTER_NAME>`
条件：授权靶场需要验证通过证书创建机器账户（例如为 RBCD 准备受控计算机）时使用。
作用：通过 LDAP 创建机器账户，`<COMPUTER_NAME>` 按 sAMAccountName 形式带 `$`（如 `DESKTOP-1337$`）；未指定 `--computer-password` 会生成随机口令并打印，添加后应记录账户并在测试结束删除。

## PassTheCert（Python）

`certipy-ad cert -pfx <PFX_FILE> -password <PFX_PASSWORD> -nokey -out <CERT_CRT>`
条件：PassTheCert Python 版需要 PEM 证书与私钥，而手头只有 PFX/P12 时使用；PFX 无口令时省略 `-password`。
作用：从 PFX 导出证书到 `<CERT_CRT>`；上游 README 写作 `certipy cert`，在 Kali v5.1.0 应使用 `certipy-ad cert`；`-nokey` 表示只输出证书，`-out` 指定文件名。

`certipy-ad cert -pfx <PFX_FILE> -password <PFX_PASSWORD> -nocert -out <CERT_KEY>`
条件：同上，需要导出私钥供 `passthecert.py` 的 `-key` 使用时使用；私钥按敏感材料保护并在测试后清理。
作用：只把私钥写入 `<CERT_KEY>`；`-export` 可重新打包 PFX，`-export-password` 设置输出 PFX 口令；导出过程只做本地格式转换，不连接域控。

`python3 passthecert.py -action modify_user -target <TARGET_USER> -elevate -crt <CERT_CRT> -key <CERT_KEY> -dc-ip <DC_IP>`
条件：Python 版已在 Impacket 环境运行，需要验证通过证书为目标用户授予 DCSYNC 权限时使用。
作用：为 sAMAccountName 指定的用户授予 DCSYNC 权限；`-action` 缺省为 `whoami`，`-crt` 与 `-key` 必填；默认 `-port 636` 经 LDAPS，`-port 389` 经 StartTLS（要求域控 LDAPS 服务可用）；撤销时把 `-elevate` 改为 `-revert-elevate`。

`python3 passthecert.py -action write_rbcd -crt <CERT_CRT> -key <CERT_KEY> -dc-ip <DC_IP> -delegate-to <TARGET_COMPUTER> -delegate-from <FROM_COMPUTER>`
条件：需要验证 Python 版通过证书写 RBCD 时使用；目标与发起计算机均填 sAMAccountName（带 `$`）。
作用：向目标的 `msDS-AllowedToActOnBehalfOfOtherIdentity` 写入发起计算机的 SID；`read_rbcd` 读取并解析 SID、`remove_rbcd` 移除指定条目、`flush_rbcd` 清空全部条目，测试后需按基线恢复。

`python3 passthecert.py -action ldap-shell -crt <CERT_CRT> -key <CERT_KEY> -dc-ip <DC_IP>`
条件：需要证书认证后进入交互式 LDAP shell，核对或执行用户/组操作时使用；仅限授权靶场，操作前记录对象基线。
作用：经 Schannel 认证后进入 `#` 提示符的 LDAP shell；README 列出的用户管理命令包括 `add_user`、`add_user_to_group`、`get_user_groups`、`remove_user_from_group`，能否成功取决于证书映射账户的目录权限。

## certipy 证书认证与 LDAP shell

`certipy-ad auth -pfx <PFX_FILE> -password <PFX_PASSWORD> -ldap-shell -dc-ip <DC_IP>`
条件：域控不支持 PKINIT（如证书模板缺少 Smart Card Logon EKU）或私钥不是 RSA、无法走 Kerberos PKINIT 时，改用 LDAP Schannel 认证并进入 LDAP shell 时使用。
作用：`-ldap-shell` 走 LDAP Schannel（默认 `-ldap-scheme ldaps`、636/tcp），认证成功后将控制权交给交互式 LDAP shell；省略 `-ldap-shell` 时才走 Kerberos PKINIT 申请 TGT；`-username`/`-domain` 可覆盖从证书解析的身份，`-ldap-user-dn` 指定认证 DN，`-ldap-port` 覆盖端口。

## 证书身份映射与失败分支

- PKINIT 不可用：证书模板缺少 Smart Card Logon EKU 或 KDC 未启用 PKINIT 时，`certipy-ad auth` 的 Kerberos 路径可能返回 `KDC_ERR_INCONSISTENT_KEY_PURPOSE` 等错误；此时应确认授权范围后改用 `-ldap-shell` 或 PassTheCert 的 LDAP/Schannel 路径，而不是反复重试 PKINIT。Python 私钥非 RSA 时 Certipy 也会提示改用 `-ldap-shell`。
- 强证书映射（KB5014754）：域控按 `StrongCertificateBindingEnforcement` 检查证书到账户的映射，强映射依赖证书中的 SID 安全扩展（OID `1.3.6.1.4.1.311.25.2`）或账户 `altSecurityIdentities` 中的强显式映射；处于强制模式且证书只有弱映射（如仅 Subject/UPN）时，PKINIT 与 Schannel 都可能拒绝认证。`--whoami` 或 `passthecert.py -action whoami` 失败时先核对证书是否由域控信任的 CA 签发、是否带客户端认证 EKU、证书是否过期，以及域控的映射配置，不要据此绕过策略。
- LDAPS/StartTLS 前提：PassTheCert 的 StartTLS 依赖域控已部署可用的 LDAPS 服务；636/tcp 或 389/tcp 被防火墙拦截、证书链不被域控信任、Schannel 绑定失败时均无法认证。Python 版 README 基于 Impacket v0.10.0，若 Kali Impacket 0.13.1 缺少或改动 `impacket.examples.ldap_shell` 接口，会出现导入或运行错误，应先核对版本再在隔离环境复测。
- 严格校验与无效身份：`PassTheCert.exe --whoami` 用于探测域控是否接受证书；`passthecert.py` 的 `whoami` 认证失败会抛出 `whoami command failed, certificate seems not trusted by the Active Directory`。证书 Subject/UPN/SID 与目标账户不匹配、账户被禁用、时间不同步或证书被吊销时同样会失败；失败原因应回到 CA 签发记录与目录对象核对。
- 写操作失败与恢复：`--elevate`/`--rbcd` 依赖证书映射账户对域对象或目标计算机的 ACL，权限不足会写入失败或 `Success` 未出现；`--restore` 文件丢失、`--restore clear` 用在原本非空的属性上会破坏原配置。所有写操作前后都应导出规范属性或安全描述符基线，按恢复文件回滚，并检查 5136/4662 审计记录。
- 工具差异：C# 版仓库无 release 二进制，需要按 README 使用 Visual Studio 自行构建，且依赖 Windows/.NET；Python 版输出与参数以 `passthecert.py` 源码为准；Kali v5.1.0 只有 `certipy-ad` 命令，没有旧的 `certipy` 别名。

## 对应检测观测

- 目录变更：修改域对象 `nTSecurityDescriptor`、计算机 `msDS-AllowedToActOnBehalfOfOtherIdentity`、用户/组/SPN 会在开启目录服务变更审计（SACL）的域控产生 5136/5137；需结合操作者、对象 DN、时间窗与变更单判断。
- 权限使用：为账户授予复制权限后若继续执行 DCSync，会出现 4662 对 `DS-Replication-Get-Changes`/`DS-Replication-Get-Changes-All` 的访问；结合 `secretsdump` 来源主机与账户关联分析。
- 证书与登录：CA 的 4886/4887 签发事件、证书模板与 Subject/SAN 核对；Schannel LDAP 认证与 Kerberos PKINIT 的登录事件类型不同，具体事件 ID 与字段应在固定版本 Windows Server 靶场核对。
- 进程与网络：`PassTheCert.exe`、`passthecert.py`、`certipy-ad auth -ldap-shell` 的进程/命令行会进入 EDR 与 Windows 事件日志；网络侧关注 636/tcp LDAPS、389/tcp StartTLS 的 LDAP 绑定与短时间批量目录查询。
- ATT&CK：证书伪造/滥用对应 T1649（Steal or Forge Authentication Certificates），目录权限与账户修改对应 T1098（Account Manipulation），后续 DCSync 对应 T1003.006。检测映射见 [ADCS滥用检测](../../检查卡/ADCS滥用检测.md) 与 [ADCS_ESC](../../ActiveDirectory攻击面/ADCS_ESC/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态为 `文档核对`，未在真实域控运行工具、申请或使用过真实证书。
- AlmondOffSec/PassTheCert 提交 `b210d0f16e`（2026-08-24，Apache-2.0）：核对 `C#/README.md`（`--server`/`--start-tls`/`--cert-path`/`--cert-password`/`--whoami`/`--elevate`/`--rbcd`/`--add-computer`/`--restore` 及保存恢复文件说明）、`C#/PassTheCert/PassTheCert.cs` 选项定义、`Python/README.md` 与 `Python/passthecert.py`（`-action` 列表、`-crt`/`-key` 必填、默认 `-action whoami`、`-port 389/636`、`whoami` 失败信息）；仓库无 release 二进制。
- Certipy v5.1.0（tag `5.1.0`，提交 `e916eefe`，MIT）：`certipy/commands/parsers/auth.py` 与 `parsers/cert.py` 核对 `-pfx`/`-password`/`-ldap-shell`/`-ldap-scheme`（默认 `ldaps`）/`-ldap-port`/`-username`/`-domain`/`-ldap-user-dn` 与 `cert -nokey`/`-nocert`/`-out`/`-export-password`；Kali 包命令名为 `certipy-ad`。另核对库内 [certipy.md](certipy.md)、[ShadowCredentials.md](ShadowCredentials.md)、[RBCD.md](RBCD.md)、[DCSync.md](DCSync.md) 的相邻主题边界。
- 证书身份映射与强映射参考 Microsoft 安全更新 KB5014754 及库内 [ADCS滥用检测](../../检查卡/ADCS滥用检测.md) 的说明，具体注册表值与生效范围以微软公告和对应当前补丁为准。
- 取得 2027-01-01 UTC；适用条件：仅限书面授权的 AD/ADCS 隔离靶场，其他版本或补丁级别的参数、默认端口与事件字段需在本机与靶场复核。
