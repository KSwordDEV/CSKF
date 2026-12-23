# DPAPI 与浏览器凭据（R-POST-07）

服务：Windows DPAPI、Credential Manager 与浏览器登录库 ｜ 端口：— ｜ 动作：枚举 DPAPI 主密钥与凭据目录，查看保管库与浏览器 Login Data 位置 ｜ 工具：`dir`、`vaultcmd`、`cmdkey`、`Copy-Item`、`sqlite3`（文档核对）、`ProtectedData` ｜ 适用系统与版本：Windows 10/11；Edge/Chrome 的 Login Data（SQLite） ｜ 前提：以目标用户身份运行或能读取其 AppData；解密需该用户主密钥或口令，跨用户不可直接解 ｜ 占位符：`<COPY_PATH>` ｜ 证据状态：靶场实测

## DPAPI 存储位置

`dir /a "$env:APPDATA\Microsoft\Protect"`
条件：查看当前用户 DPAPI 主密钥目录时使用。
作用：列出以用户 SID 命名的子目录，内部是主密钥文件；与 `Credentials` 目录配合作为离线解密材料。
`dir /a "$env:LOCALAPPDATA\Microsoft\Credentials"`
条件：列出当前用户凭据 blob 文件时使用。
作用：文件按 GUID 命名，内容为 DPAPI 密文；大小与数量随保存凭据变化。
`vaultcmd /listcreds:"Windows Credentials" /all`
条件：检查凭据保管库是否挂载且有条目时使用。
作用：未挂载时返回 `Invalid vault: Element not found.`，此时改用 cmdkey。
`cmdkey /list`
条件：枚举当前用户保存的凭据目标时使用。
作用：显示 Target、Type、User 与持久化范围，不显示明文口令。

## 浏览器 Login Data

`Test-Path "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data"; Test-Path "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Login Data"`
条件：确认 Edge 与 Chrome 登录数据库是否存在时使用。
作用：返回 True/False；False 说明该浏览器未安装或未使用默认 Profile。
`Copy-Item "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data" <COPY_PATH>`
条件：浏览器运行中导致数据库被锁定时，先复制到受控路径再分析。
作用：复制后可交给 sqlite3 只读打开；测试后删除副本。
`sqlite3 <COPY_PATH> "SELECT origin_url, username_value FROM logins"`
条件：读取登录库中的站点与用户名时使用（不读 password_value）。
作用：`password_value` 为 DPAPI（或 v10 密钥加密）密文，需用户主密钥或 Local State 密钥才能解；本批只确认文件存在，未解密。

## 解密前提与失败分支

`[System.Security.Cryptography.ProtectedData]::Unprotect([Convert]::FromBase64String(<BLOB>), $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser)`
条件：以当前用户身份验证 DPAPI 加解密往返时使用（PowerShell）。
作用：只在当前用户上下文可解；跨用户或离线环境需要目标用户口令与主密钥文件，且需额外工具。

## 预期输出与失败分支

- `vaultcmd` 返回 `Invalid vault: Element not found.` 不代表没有凭据，转用 `cmdkey /list` 与 Credentials 目录。
- `Copy-Item` 时文件被占用会报共享冲突，应先关闭浏览器或使用卷影副本。
- 浏览器口令解密除需 DPAPI 外，较新版本还需要 `Local State` 中的加密密钥，缺任一条件都只能拿到密文。
- 本批靶场只确认 Edge Login Data 存在，未做解密，不将密文当作可用口令。

## 判读要点

- `cmdkey` 的 Target 与 `Credentials` 下的 GUID 文件需要对应映射，单独一类不能证明存在可用口令。
- DPAPI 主密钥依赖用户登录口令；无口令时只能走内存（LSASS）路径，见 [本地凭据收集](本地凭据收集.md)。
- 浏览器与密码管理器机制见 [浏览器与密码管理器凭据](../浏览器与密码管理器凭据-T1555.003-005.md)。

## 对应检测观测

- 复制浏览器数据库属文件读取，可由 Sysmon 11（文件创建）或 EDR 文件访问遥测捕获；`cmdkey` 与 `vaultcmd` 属普通 API 调用，检测噪声低。
- 检测规则入口：[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)。

## 相关

- 上级索引：[后渗透命令卡 README](README.md)；同批：[本地凭据收集](本地凭据收集.md)、[凭据文件](凭据文件.md)。
- 既有卡：[DPAPI与浏览器](../命令卡/凭据命令卡/DPAPI与浏览器.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应系统工具实测与官方文档核对整理。
