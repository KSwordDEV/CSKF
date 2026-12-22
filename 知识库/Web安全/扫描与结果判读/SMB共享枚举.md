# SMB 共享批量枚举（R-SCN-18）

- 服务：SMB 共享（SMB2/3，兼容 SMB1 环境） ｜ 端口：445/tcp（NetBIOS 会话 139/tcp 可用时同） ｜ 动作：批量枚举共享、权限与共享内目录，并组合枚举用户 ｜ 工具：`smbmap`、`enum4linux`、`nxc`、`smbclient` ｜ 适用系统与版本：Samba 4.x 与 Windows SMB 服务；smbmap v1.10.x、enum4linux 0.9.x、nxc（Kali Rolling） ｜ 前提：445/tcp 可达；允许匿名/来宾会话或持有有效凭据 ｜ 占位符：`<TARGET_IP>`、`<USER>`、`<PASS>`、`<SHARE>` ｜ 证据状态：靶场实测

## 共享权限清单

`smbmap -H <TARGET_IP>`
条件：445 可达且希望以匿名/来宾身份查看各共享权限时使用；未提供凭据时按匿名会话尝试。
作用：-H 指定目标主机，smbmap 列出每个共享的权限（`READ ONLY` / `READ WRITE` / `NO ACCESS`）。
`smbmap -H <TARGET_IP> -u <USER> -p <PASS>`
条件：匿名已能列出共享、需要对比认证后权限差异时使用。
作用：-u/-p 传入凭据；同一目标匿名与认证各跑一次，权限差异即提权点。
`smbmap -H <TARGET_IP> -u <USER> -p <PASS> -s <SHARE> -r .`
条件：已确认某共享可读，需要列出共享根目录内容时使用；smbmap 没有 `-R`，递归由 `-r` 指定起始目录，`-s` 选共享。
作用：-s 指定共享名，-r 指定起始目录（`.` 为共享根），结果逐行列出目录项与权限。

## 用户与共享组合

`enum4linux -U -S <TARGET_IP>`
条件：需要同时枚举用户与共享清单时使用；只开 -U -S 可减少无关请求。
作用：-U 枚举用户（含 RID），-S 枚举共享。
`nxc smb <TARGET_IP> -u <USER> -p <PASS> --users`
条件：已有凭据并希望一次取得共享/版本/签名/空会话与用户列表时使用。
作用：nxc 的 smb 模块登录并输出 `(signing:...)`、`(SMBv1:...)`、`(Null Auth:...)` 判定，--users 列出用户。

## 预期输出与失败分支

- `smbmap -H` 输出表头 `Disk`、`Permissions`、`Comment`，权限值为 `READ ONLY`、`READ WRITE`、`NO ACCESS`；`NO ACCESS` 表示共享存在但当前会话无权限，共享不存在时不会出现在表中。
- 权限列只反映本次会话身份；匿名与认证各跑一次并保存，差异即权限提升点。`IPC$` 通常对匿名与认证都显示 `NO ACCESS`。
- `smbmap ... -s <SHARE> -r .`：共享可读时逐行列出共享根目录内容；`-R` 会被报 `unrecognized arguments`，递归用 `-r` 并配合 `-s <SHARE>`。
- `enum4linux -U -S` 输出 `RID Range ...`、`index: ... Account: <账户>` 与共享清单；`nxc` 输出一行 `SMB ... (name:...) (domain:...) (signing:...) (SMBv1:...) (Null Auth:...)` 以及 `Enumerated N local users`。
- 全部 `NO ACCESS`：先确认凭据有效（换一个共享用 `smbclient` 的 `-c 'ls'` 交叉验证），再核查服务端 `restrict anonymous` 设置。
- 大量共享同名项/同名路径：跨主机去重时以 `(主机, 共享, 路径, 权限)` 为主键。
- 出现可写共享：记录为高价值，转机制正文 [SMB 共享与认证](../../身份权限/凭据获取与身份攻击/NTLM与认证中继/README.md) 与 [文件与历史记录凭据搜索](../../身份权限/凭据获取与身份攻击/文件与历史记录凭据搜索-T1552.md)。
- 无 SMB 服务：返回 [nmap端口扫描](nmap端口扫描.md) 复核端口状态。

## 对应检测观测

- 单来源在短时间内对每个共享执行 `ls`/列表请求（smbmap 默认会枚举所有共享）。
- SAMR/LSA 管道查询（enum4linux/nxc 的 `--users`）。
- `NT_STATUS_LOGON_FAILURE` 频繁出现说明口令尝试。

## 来源与许可

- 项目自行补写，MIT 许可；smbmap v1.10.x、enum4linux 0.9.1、nxc 在 Kali Rolling 靶场实测。
- 工具许可按各自上游仓库。
