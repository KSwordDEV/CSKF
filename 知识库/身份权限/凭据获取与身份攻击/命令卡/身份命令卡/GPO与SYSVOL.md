# GPO 与 SYSVOL 查询（R-IDN-13）

- 服务：Active Directory 组策略对象（GPO）链接、应用结果与 SYSVOL 脚本/首选项文件查询 ｜ 端口：389/tcp、445/tcp、135/tcp ｜ 动作：列出 GPO、查看结果集、读取 gPLink、检查 SYSVOL 权限与首选项文件线索 ｜ 工具：PowerShell GroupPolicy/ActiveDirectory、`gpresult`、`Get-Acl`、`icacls`、`ldapsearch` ｜ 适用系统与版本：Windows PowerShell 7.4.15（GroupPolicy 与 ActiveDirectory 模块、gpresult.exe、icacls.exe）、Kali GNU/Linux Rolling（ldapsearch 2.6.14） ｜ 前提：已授权 AD 测试域；需要可访问域控、SYSVOL 共享或具备相应目录读取权限；非域主机的 GroupPolicy 查询可能失败 ｜ 占位符：`<DC>`、`<DC_IP>`、`<DOMAIN>`、`<DOMAIN_DN>`、`<USER>`、`<PASSWORD>`、`<LDAP_PORT>`、`<TARGET_USER>`、`<REPORT_PATH>`、`<SYSVOL_SHARE>` ｜ 证据状态：文档核对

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

## 预期输出与失败分支

- `Get-GPO` 报“无法找到域控制器”或“未安装 GroupPolicy 模块”：检查 RSAT/GroupPolicy 模块、域连接与 DNS；改用 LDAP 查询和 SYSVOL 路径核查。
- `Get-GPResultantSetOfPolicy` 报权限或 RPC 错误：需要相应域权限与可用的域控/DNS；结果为空应核对目标用户名与报告路径。
- `gpresult` 返回“没有应用组策略”或拒绝访问：确认主机已入域，用户确实登录过策略处理；必要时在授权主机上刷新策略后复测。
- SYSVOL 访问被拒绝：检查共享权限、NTFS 权限、凭据与网络路径；不要将拒绝访问解释为目录不存在或权限安全。
- `cpassword` 搜索无命中：可能不存在 GPP 首选项或文件不可读；若命中，应按吊销/轮换流程处理，不在共享渠道传播密文。

## 对应检测观测

- 目录：GPO 对象新增/修改/删除（5136/5137/5141）、`gPLink`、`gPCFileSysPath` 与 `gpOptions` 变更；GPO 容器 ACL 修改。
- SYSVOL：`\\<DC>\SYSVOL` 访问审计与文件系统审计（若开启），关注非管理员读取 Policies/scripts、`cpassword` 文件访问。
- 终端：`gpupdate`/策略处理日志（Microsoft-Windows-GroupPolicy/Operational）、`gpresult` 可执行记录与 PowerShell 脚本块日志。
- 横向风险：利用 GPO 写入造成远程策略生效，需结合 5136 中的 GPO 修改者与受影响 OU、以及终端策略落地事件关联。

## 来源与许可

- Microsoft Learn `Get-GPO`、`Get-GPResultantSetOfPolicy`、`gpresult` 文档；`icacls`/`Get-Acl` 本机帮助与行为核对；Group Policy Preferences `cpassword` 风险参考 Microsoft 安全公告 MS14-025 与公开 AD 安全资料。许可按各产品上游条款。
