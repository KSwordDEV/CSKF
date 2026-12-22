# DPAPI 与浏览器凭据（R-CRD-03）

- 适用系统与版本：Windows 10 Pro for Workstations 10.0.19045.7943（管理员高完整性会话）；Microsoft Edge（Login Data 327,680 字节）。
- 前提：授权范围内、以目标用户会话读取其 `AppData`；DPAPI 解密依赖当前用户登录会话或用户主密钥文件，跨用户需要其密码。测试后删除复制的数据库与解密输出。
- 占位符：`<USER_PROFILE>`、`<COPY_PATH>`。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_w2.txt`、`run_w3.txt`）；浏览器数据库仅复制未解密。

## 看 DPAPI 主密钥与凭据文件位置

```powershell
dir /a "$env:APPDATA\Microsoft\Protect"
dir /a "$env:LOCALAPPDATA\Microsoft\Credentials"
```

实测（`run_w2.txt:256-269`）：`Protect` 下有 `CREDHIST`（24 字节）与 `S-1-5-21-355541836-4150401518-3068619116-500` 子目录（当前管理员 SID）。`Credentials` 下 13 个文件共 23,178 字节，最大一个 11,554 字节、另有一个 2026/12/21 23:43 修改的 4,690 字节文件（`run_w2.txt:271-295`）。

## 凭据管理器与 cmdkey

```powershell
vaultcmd /listcreds:"Windows Credentials"
vaultcmd /listcreds:"Web Credentials"
cmdkey /list
```

实测（`run_w2.txt:297-303`）：两条 `vaultcmd` 都返回 `Invalid vault: Element not found.`（本机没有挂载的凭据保管库）。`cmdkey /list` 列出 20 余条：含 `gh:github.com:<USER>`、`git:https://github.com`、`Microsoft_VS_LiveShare/...`、`WindowsLive:...`、`MathWorks_Key...`、`UnityHub/combinedTokens`、`copilot-language-server/oauth-token-key`、`TERMSRV/<RDP_HOST>` 等（`run_w2.txt:305-390`）；条目中的用户名与主机不复制到卡片。

## 浏览器 Login Data

```powershell
# 先确认路径：Chrome 与 Edge 的 User Data 不同
dir "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Login Data"
dir "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data"
```

实测（`run_w2.txt:397-404`）：本机没有 Chrome 目录；Edge 的 `Login Data` 存在，327,680 字节。`%LOCALAPPDATA%\Microsoft\Edge\User Data\Local State`（加密密钥 v10 所在）本轮未单独验证。

复制到实验室目录并校验（`run_w3.txt:13-15`）：

```powershell
Copy-Item "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Login Data" <COPY_PATH>
# 校验是 SQLite 数据库而不是加密容器
Get-Content <COPY_PATH> -TotalCount 1 -Encoding Byte | ForEach-Object { [char]$_ }
```

实测：复制后 327,680 字节，SHA-256 `472C6FD3DC463560E31993D0CD77FB2CCA4CD8E7FB882E3B824588FE8812FFE8`，文件头 `SQLite format 3`；说明可直接用 `sqlite3` 只读查询 `logins` 表，但 `password_value` 仍是 DPAPI 密文，需要用户主密钥解密（未在本批解密）。

## DPAPI 加解密自测

```powershell
Add-Type -AssemblyName System.Security
[System.Security.Cryptography.ProtectedData] | Out-Null
# 当前用户作用域往返：Protect 后 Unprotect 应还原原文
$b = [Text.Encoding]::UTF8.GetBytes('lab34-dpapi-test')
$p = [System.Security.Cryptography.ProtectedData]::Protect($b, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser)
[Text.Encoding]::UTF8.GetString([System.Security.Cryptography.ProtectedData]::Unprotect($p, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser))
```

实测（`run_w3.txt:17-19`）：密文 246 字节，`Unprotect` 返回原文 `lab34-dpapi-test`，密文保存为 `dpapi_blob.bin`（246 字节）。机器作用域调用返回 230 字节（`run_w3.txt:21-22`），未做解密验证。说明 API 可用、密文可读，真正的离线解密仍需要用户口令（见 pypykatz `dpapi` 子命令，见 [LSASS转储.md](LSASS转储.md) 末尾解析出的 masterkey）。

## 失败输出与下一分支

- `vaultcmd` 报 `Invalid vault: Element not found.`：不代表没有保存凭据，改用 `cmdkey /list` 与 `Credentials` 目录枚举（本机即如此）。
- 浏览器目录不存在：先确认用了哪个浏览器、哪个 Profile（`Default`/`Profile 1`），不要直接创建一个空的 `Login Data`。
- `Unprotect` 报 `CryptographicException`: 用的不是加密时的用户会话；换到该用户登录会话或使用主密钥 + 用户密码离线解（pypykatz dpapi）。
- 若目标是域用户：需同时评估 DPAPI 域备份密钥（本批无域）。

## 对应检测观测

- 读取 `AppData\Roaming\Microsoft\Protect`、`AppData\Local\Microsoft\Credentials` 与浏览器 `Login Data`/`Local State`（Sysmon 11 文件读、4656/4663 对象访问）。
- `cmdkey.exe /list` 进程创建（4688），以及 `CryptUnprotectData` 调用后的解密行为；本机 `Defender` 未观察到告警。

## 相关

- 机制正文：[DPAPI与浏览器凭据](../../DPAPI与浏览器凭据/README.md)、[浏览器与密码管理器凭据-T1555.003-005.md](../../浏览器与密码管理器凭据-T1555.003-005.md)
- 同一批次：[SAM与LSA.md](SAM与LSA.md)、[Kerberos票据文件.md](Kerberos票据文件.md)
- 检测规则：[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)

## 来源与许可

- PowerShell `System.Security.Cryptography.ProtectedData`、`vaultcmd`、`cmdkey`（Windows 自带）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_w2.txt`、`run_w3.txt`（本地，被 `.gitignore` 忽略）。
