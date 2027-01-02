# GPO 与 SYSVOL 查询（R-IDN-13）

- 服务：Active Directory 组策略对象（GPO）链接、应用结果与 SYSVOL 脚本/首选项文件查询 ｜ 端口：389/tcp、445/tcp、135/tcp ｜ 动作：列出 GPO、查看结果集、读取 gPLink、检查 SYSVOL 权限与首选项文件线索 ｜ 工具：PowerShell GroupPolicy/ActiveDirectory、`gpresult`、`Get-Acl`、`icacls`、`ldapsearch`、`gpp-decrypt`、`impacket-Get-GPPPassword`、`nxc` ｜ 适用系统与版本：Windows PowerShell 7.4.15（GroupPolicy 与 ActiveDirectory 模块、gpresult.exe、icacls.exe）、Kali GNU/Linux Rolling（ldapsearch 2.6.14、`gpp-decrypt 0.1-1kali3`、Impacket 0.13.1、NetExec 1.5.1） ｜ 前提：已授权 AD 测试域；需要可访问域控、SYSVOL 共享或具备相应目录读取权限；非域主机的 GroupPolicy 查询可能失败 ｜ 占位符：`<DC>`、`<DC_IP>`、`<DOMAIN>`、`<DOMAIN_DN>`、`<USER>`、`<PASSWORD>`、`<LDAP_PORT>`、`<TARGET_USER>`、`<REPORT_PATH>`、`<SYSVOL_SHARE>`、`<CPASSWORD>`、`<XML_FILE>`、`<SHARE>`、`<DIR>` ｜ 证据状态：文档核对（原卡）；文档核对（R-KALI-184 补写）

## 查询 GPO 与应用结果

`Get-GPO -All -Server <DC>`
条件：在安装 GroupPolicy 模块且有域读取权限的主机上使用。
作用：列出域内全部 GPO 的显示名、ID、状态与修改时间；用于识别异常、近期修改或与安全基线相关的策略。

`Get-GPResultantSetOfPolicy -User <TARGET_USER> -ReportType Html -Path <REPORT_PATH>`
条件：已知目标用户，需生成该用户的有效组策略结果用于审计或差异核对时使用。
作用：生成 HTML 结果集到 `<REPORT_PATH>`；仅反映当时可读取的 GPO 应用结果，未做实际登录模拟，不能替代真实登录验证。

`gpresult /r /scope:user`
条件：在目标用户已登录的授权域内 Windows 主机上运行，且当前权限可读取策略结果时使用。
作用：快速查看用户应用的 GPO 列表与筛选状态；`/scope:computer` 可查看计算机策略，`/h <REPORT_PATH>` 生成 HTML 报告。

## 查询目录中的 gPLink 与 SYSVOL

`Get-ADObject -LDAPFilter '(objectClass=groupPolicyContainer)' -Properties displayName,gPCFileSysPath,whenChanged -Server <DC>`
条件：需要直接核对 GPO 对象及其 SYSVOL 路径、修改时间时使用。
作用：列出 GPO 容器的 `gPCFileSysPath` 与修改时间，可用来关联 `Get-GPO` 输出和异常变更。

`ldapsearch -x -H ldap://<DC_IP>:<LDAP_PORT> -D '<USER>@<DOMAIN>' -w '<PASSWORD>' -b '<DOMAIN_DN>' '(gPLink=*)' distinguishedName gPLink`
条件：需要查询哪些 OU/域对象设置了 gPLink 及链接顺序时使用。
作用：返回带 `gPLink` 的对象与链接串；链接优先级与 `gPLink` 中顺序相关，需结合禁用链接位和 `gpOptions` 判读。

`Get-Acl -Path '<SYSVOL_SHARE>\Policies'`
条件：已获得 SYSVOL 读取权限，准备核对策略目录 ACL 与写入权限时使用。
作用：输出 Policies 目录所有者与访问控制项，用于判断是否存在异常写权限；没有读取权限时会返回访问拒绝或路径错误。

`Get-ChildItem -Path '<SYSVOL_SHARE>\Policies' -Recurse -File | Select-String -Pattern 'cpassword'`
条件：明确授权审查 GPP 首选项中的遗留凭据线索，且 SYSVOL 可读时使用。
作用：在策略 XML 文件中搜索 `cpassword` 字符串以定位需要修复的历史配置；命中文件应限制读取与脱敏，不能把原始密文复制到报告。

`icacls '<SYSVOL_SHARE>\scripts'`
条件：需从命令行核对该目录 ACL 时使用，且当前账号有读取权限。
作用：显示 scripts 目录的权限继承和显式 ACE，辅助确认是否存在过宽写权限；与 PowerShell 的 `Get-Acl` 结果交叉验证。

## GPP cpassword 定位与解密（R-KALI-184 补写）

`gpp-decrypt <CPASSWORD>`
条件：已经从 SYSVOL 的 GPP 首选项 XML（Groups.xml、Services.xml、ScheduledTasks.xml、DataSources.xml、Printers.xml、Drives.xml 等）取出 `cpassword` 属性值，需要在授权靶场核对明文时使用。
作用：Kali 的 `/usr/bin/gpp-decrypt` 是 Ruby 脚本，对唯一参数做 Base64 补位后以公开的固定 AES-256-CBC 密钥解密，再按 UTF-16LE 还原明文并打印到 stdout；参数个数不为 1 时只打印 `Usage: gpp-decrypt: encrypted_data`；Ruby 或 openssl 缺失会直接报错。
`impacket-Get-GPPPassword <DOMAIN>/<USER>:<PASSWORD>@<DC>`
条件：已有可读 SYSVOL 的域账户，需要自动搜索 GPP XML 并解密其中的 cpassword 时使用；默认共享为 `SYSVOL`、起始目录为 `/`。
作用：通过 SMB 递归搜索共享中的 XML，发现 `cpassword` 后与 `gpp-decrypt` 同一公开密钥解密，输出文件路径、cpassword 与明文；`-share <SHARE>`、`-base-dir <DIR>` 可限定范围，`-dc-ip`、`-hashes`、`-k`/`-aesKey`、`-no-pass` 用于指定域控与认证方式。
`impacket-Get-GPPPassword LOCAL -xmlfile <XML_FILE>`
条件：已从靶场导出 GPP XML 文件、需要离线解密或复核结果时使用；`LOCAL` 表示解析本地文件而不是连接 SMB。
作用：`-xmlfile` 指定要解析的 XML 文件路径，输出同一组 cpassword/明文信息；不带 `-xmlfile` 时会按默认目录搜索本地文件，`-debug` 可显示未命中/空 cpassword 的诊断信息。
`nxc smb <DC> -u <USER> -p '<PASSWORD>' -M gpp_password`
条件：已有 NetExec 1.5.1 且 SYSVOL 可读、希望用现成模块一次完成搜索与解密时使用；该模块 `supported_protocols` 仅 SMB，不适用于 LDAP 协议。
作用：模块爬取 SYSVOL 中的 Groups.xml、Services.xml、Scheduledtasks.xml、DataSources.xml、Printers.xml、Drives.xml，发现 `cpassword` 后用同一公开密钥解密并打印；同目录还有 `gpp_autologin`（GPP 自动登录凭据）与 `gpp_privileges` 模块可做补充核对。

## 预期输出与失败分支

- `Get-GPO` 报“无法找到域控制器”或“未安装 GroupPolicy 模块”：检查 RSAT/GroupPolicy 模块、域连接与 DNS；改用 LDAP 查询和 SYSVOL 路径核查。
- `Get-GPResultantSetOfPolicy` 报权限或 RPC 错误：需要相应域权限与可用的域控/DNS；结果为空应核对目标用户名与报告路径。
- `gpresult` 返回“没有应用组策略”或拒绝访问：确认主机已入域，用户确实登录过策略处理；必要时在授权主机上刷新策略后复测。
- SYSVOL 访问被拒绝：检查共享权限、NTFS 权限、凭据与网络路径；不要将拒绝访问解释为目录不存在或权限安全。
- `cpassword` 搜索无命中：可能不存在 GPP 首选项或文件不可读；若命中，应按吊销/轮换流程处理，不在共享渠道传播密文。
- MS14-025（KB2962486）之后 GPP 不能再创建新的 cpassword，但历史 `Groups.xml`/`Services.xml` 等仍可能留在 SYSVOL；域内普通用户默认可读 SYSVOL，删除 XML 不等于口令已失效，必须同时轮换对应账户口令。
- `gpp-decrypt` 需要 Ruby 与 openssl，参数只接受一个 cpassword；空值或非 Base64 会解码失败/输出异常，解密得到的明文只用于授权靶场核对，不能在终端历史或报告中保留。
- `Get-GPPPassword` 默认只读 `SYSVOL` 的 `/`，`-share`/`-base-dir` 写错会无命中；SYSVOL 拒绝访问时先核对共享/NTFS 权限与账户；`LOCAL` 模式只解析本地文件，`-xmlfile` 路径必须存在；空 `cpassword` 会被跳过。
- `nxc` 的 `gpp_password` 模块只支持 SMB，加载失败或协议不匹配时不会执行；`gpp_autologin`/`gpp_privileges` 是不同数据源，结果需分别核对；模块输出含明文，测试后清理日志。

## 对应检测观测

- 目录：GPO 对象新增/修改/删除（5136/5137/5141）、`gPLink`、`gPCFileSysPath` 与 `gpOptions` 变更；GPO 容器 ACL 修改。
- SYSVOL：`\\<DC>\SYSVOL` 访问审计与文件系统审计（若开启），关注非管理员读取 Policies/scripts、`cpassword` 文件访问。
- 终端：`gpupdate`/策略处理日志（Microsoft-Windows-GroupPolicy/Operational）、`gpresult` 可执行记录与 PowerShell 脚本块日志。
- 横向风险：利用 GPO 写入造成远程策略生效，需结合 5136 中的 GPO 修改者与受影响 OU、以及终端策略落地事件关联。
- GPP cpassword 解密（R-KALI-184 补写）：`gpp-decrypt`、`impacket-Get-GPPPassword`、`nxc smb -M gpp_password` 的进程与命令行（含 `cpassword`、`-M`、`-xmlfile`）会进入 auditd/EDR；对 SYSVOL 的大量 XML 读取对应 5140/5145 与文件审计 4663（若启用 SACL）；ATT&CK 对应 T1552.006（Unsecured Credentials: Group Policy Preferences）。

## 来源与许可

- Microsoft Learn `Get-GPO`、`Get-GPResultantSetOfPolicy`、`gpresult` 文档；`icacls`/`Get-Acl` 本机帮助与行为核对；Group Policy Preferences `cpassword` 风险参考 Microsoft 安全公告 MS14-025 与公开 AD 安全资料。许可按各产品上游条款。
- R-KALI-184 补写（`文档核对`，未连接真实 AD/SYSVOL）：依据 Kali `gpp-decrypt 0.1-1kali3`（deb SHA-256 `ef033b63fe5ed407456988be00efb7aa92f36ac9e88ad755ac900830b243e8e8`，`/usr/bin/gpp-decrypt` 的 AES-256-CBC/固定密钥/Base64 补位逻辑）、Impacket 0.13.1 `examples/Get-GPPPassword.py`（target 语法、`-share`/`-base-dir`/`-xmlfile`/`LOCAL`、`-hashes`/`-k`）、NetExec 1.5.1 `nxc/modules/gpp_password.py`（`supported_protocols=["smb"]`、SYSVOL 爬取与解密）核对；原段落未改动。
