# DPAPI 与浏览器凭据（R-CRD-03）

- 服务：Windows DPAPI 与浏览器凭据存储（Credential Manager、浏览器 `Login Data`） ｜ 端口：— ｜ 动作：枚举 DPAPI 主密钥目录、凭据保管库条目、浏览器登录库，并做 DPAPI 加解密自测 ｜ 工具：`dir`、`vaultcmd`、`cmdkey`、`Copy-Item`、PowerShell `System.Security.Cryptography.ProtectedData` ｜ 适用系统与版本：Windows 10/11；Microsoft Edge 与 Google Chrome 的 `Login Data` ｜ 前提：授权范围内，以目标用户会话读取其 `AppData`；DPAPI 解密依赖当前用户登录会话或用户主密钥文件，跨用户需要其口令 ｜ 占位符：`<COPY_PATH>` ｜ 证据状态：靶场实测

## DPAPI 主密钥与凭据文件位置

`dir /a "$env:APPDATA\Microsoft\Protect"`
条件：以目标用户身份查看 DPAPI 用户主密钥目录与凭据文件位置时使用。
作用：`/a` 包含隐藏项；列出 `CREDHIST` 与以用户 SID 命名的子目录，每个 SID 子目录对应用户的主密钥集文件，是离线解密 `Credentials` 与浏览器口令的必要材料。
`dir /a "$env:LOCALAPPDATA\Microsoft\Credentials"`
条件：枚举当前用户已保存的凭据 blob 文件时使用，与 `Protect` 目录配合看。
作用：列出按 GUID 存名的凭据文件；文件本身为 DPAPI 密文，需当前用户主密钥解密，大小与数量随保存的凭据条目变化，不具判定意义。

## 凭据管理器与 cmdkey

`vaultcmd /listcreds:"Windows Credentials"`
条件：当前会话已挂载 Windows 凭据保管库、需列出其中条目时使用。
作用：列出 Windows 凭据保管库中的目标名、用户名与类型；本机未挂载保管库时返回 `Invalid vault: Element not found.`，不代表没有保存凭据。
`vaultcmd /listcreds:"Web Credentials"`
条件：同上，针对 Web 凭据保管库时使用。
作用：列出 Web 凭据条目；无保管库同样返回 `Invalid vault: Element not found.`，转用 `cmdkey /list` 与 `Credentials` 目录枚举。
`cmdkey /list`
条件：`vaultcmd` 报无保管库，或需要快速看当前用户保存了哪些登录目标时使用。
作用：列出已保存的目标名（如 `TERMSRV/<主机>`、`git:https://...`、`Microsoft_VS_...` 等）、用户与类型；不显示明文口令，口令受 DPAPI 保护，需当前用户会话解出，加密的 blob 不能直接当凭据复用。

## 浏览器 Login Data

`dir "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Login Data"`
条件：确认 Chrome 的登录数据库是否存在时使用；不同浏览器、不同 Profile 路径不同。
作用：显示 Chrome `User Data` 下 `Default` Profile 的 `Login Data` 是否存在；目录不存在说明该浏览器未安装或未用此 Profile。
`dir "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data"`
条件：确认 Edge 的登录数据库是否存在时使用。
作用：Chrome 与 Edge 的 `User Data` 目录互不相同；`Login Data` 是 SQLite 数据库，可直接只读查询 `logins` 表，但 `password_value` 仍是 DPAPI 密文，需用户主密钥解密。加密密钥在 `Local State`（v10+），此文件未单独核验。
`Copy-Item "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data" <COPY_PATH>`
条件：浏览器正在运行、原库被锁定时，复制到受控路径 `<COPY_PATH>` 再分析。
作用：得到一份可被 `sqlite3` 打开的数据库副本；测试后删除 `<COPY_PATH>` 与任何解密输出。
`Get-Content <COPY_PATH> -TotalCount 1 -Encoding Byte | ForEach-Object { [char]$_ }`
条件：复制后校验文件类型时使用；`-Encoding Byte` 为 Windows PowerShell 5.1 写法，PowerShell 7 改用 `-AsByteStream`。
作用：读首个字节并转为字符，输出 `SQLite format 3` 说明是可查询的 SQLite 数据库而不是加密容器；之后可用 sqlite3 只读查询 `logins` 表的 `origin_url`、`username_value`、`password_value`。

## DPAPI 加解密自测

`Add-Type -AssemblyName System.Security; [System.Security.Cryptography.ProtectedData] | Out-Null; $b = [Text.Encoding]::UTF8.GetBytes('dpapi-selftest'); $p = [System.Security.Cryptography.ProtectedData]::Protect($b, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser); [Text.Encoding]::UTF8.GetString([System.Security.Cryptography.ProtectedData]::Unprotect($p, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser))`
条件：验证本机 DPAPI API 可用、当前用户作用域加解密往返时使用；需在待测用户自己的登录会话中执行。
作用：`ProtectedData.Protect(..., CurrentUser)` 用当前用户主密钥加密，`Unprotect` 还原；输出 `dpapi-selftest` 说明往返成功。`DataProtectionScope::LocalMachine` 也可调用但解密需机器密钥，未做往返验证；真正的离线解密仍需用户口令配合 pypykatz `dpapi` 子命令（见 [LSASS转储.md](LSASS转储.md)）。

## 预期输出与失败分支

- `dir /a "$env:APPDATA\Microsoft\Protect"` 应看到 `CREDHIST` 与 `S-1-5-21-...` 形式的用户 SID 子目录；`Credentials` 下为若干 GUID 命名文件。文件大小、数量与修改时间只是环境信息，不构成证据判定。
- `vaultcmd` 返回 `Invalid vault: Element not found.`：靠 `cmdkey /list` 与 `Credentials` 目录枚举互补，不能据此说「没有凭据」。
- 浏览器目录不存在：先确认实际使用的浏览器与 Profile（`Default`、`Profile 1` 等），不要直接创建一个空的 `Login Data`。
- `Unprotect` 报 `CryptographicException`：调用进程不是加密时的用户会话，换到该用户登录会话，或用主密钥 + 用户口令离线解。
- 目标为域用户时还要评估 DPAPI 域备份密钥；`Login Data` 的 `password_value` 仍为密文，未解密前不能作为命中凭据。

## 对应检测观测

- 读取 `AppData\Roaming\Microsoft\Protect`、`AppData\Local\Microsoft\Credentials` 与浏览器 `Login Data`/`Local State`（Sysmon 11 文件读，4656/4663 对象访问，需开启相应审核）。
- `cmdkey.exe /list` 进程创建（4688），以及 `CryptUnprotectData` 调用后的异常解密行为；终端侧 EDR 可能对非浏览器进程读取 `Login Data` 告警。

## 相关

- 机制正文：[DPAPI与浏览器凭据](../../DPAPI与浏览器凭据/README.md)、[浏览器与密码管理器凭据-T1555.003-005.md](../../浏览器与密码管理器凭据-T1555.003-005.md)
- 同一批次：[SAM与LSA.md](SAM与LSA.md)、[Kerberos票据文件.md](Kerberos票据文件.md)
- 检测规则：[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)

## 来源与许可

- PowerShell `System.Security.Cryptography.ProtectedData`、`vaultcmd`、`cmdkey`（Windows 自带）；项目自行补写，MIT 许可。
- 机制与工具出处见正文链接；卡片只记录命令、判读与边界。
