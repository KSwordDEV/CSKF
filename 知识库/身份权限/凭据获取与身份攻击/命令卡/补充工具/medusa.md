# medusa 口令测试（R-TOOL-02）

- 服务：SSH / FTP 等远程认证服务 ｜ 端口：ssh `<PORT>`、ftp `<PORT>`（按目标服务） ｜ 动作：单用户多口令、多用户单口令与匿名 FTP 检测，并列出可用模块 ｜ 工具：`medusa` ｜ 适用系统与版本：Linux；medusa 2.3（Kali） ｜ 前提：目标在授权范围内；注意账户锁定阈值与 `-t` 并发组合 ｜ 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<PASS>`、`<COMBO>` ｜ 证据状态：靶场实测

## SSH / FTP 口令测试

`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M ssh -t 2 -f`
条件：SSH 已知用户名、用口令字典测试时使用；并发保持低值。
作用：`-h` 主机、`-n` 端口、`-u` 单用户、`-P` 口令字典、`-M` 模块、`-t` 并发任务数、`-f` 找到即停；命中输出 `ACCOUNT FOUND: [ssh] Host: <HOST> User: <USER> Password: <PASS> [SUCCESS]`。
`medusa -h <HOST> -n <PORT> -U <USERS> -p <PASS> -M ssh -t 2`
条件：多用户名试同一口令（喷洒）时使用。
作用：`-U` 用户名字典、`-p` 单口令；每个账户只尝试一次。
`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M ftp -t 2 -f`
条件：FTP 已知用户名、字典测试时使用。
作用：模块改为 `ftp`，其余参数同 SSH；命中同样打印 `ACCOUNT FOUND: [ftp] ...`。
`medusa -h <HOST> -n <PORT> -u anonymous -e n -M ftp`
条件：检测 FTP 是否允许匿名空口令登录时使用。
作用：`-e n` 表示额外尝试空口令；匿名可登录时输出 `ACCOUNT FOUND: [ftp] ... Password:  [SUCCESS]`（Password 为空）。

## 模块与失败分支

`medusa -d`
条件：需要查看内置模块名与用法时使用。
作用：列出可用模块（如 `ssh`、`ftp`、`rdp`、`smbnt`、`mysql`、`mssql`、`snmp`、`vnc`、`web-form` 等）。

## 预期输出与失败分支

- `-C <COMBO>` 组合文件报 `FATAL: Invalid combo file format.`：改用 `-u -P`（单用户多口令）或 `-U -p`（多用户单口令）两种独立形式，不依赖组合文件。
- 字典不含正确口令时只输出 `ACCOUNT CHECK`，不打印 `ACCOUNT FOUND`；没有 `ACCOUNT FOUND` 即未命中，不要按 `ACCOUNT CHECK` 计数当成功。
- `-t` 越大越快，但越容易触发锁定与限速；回环靶场用 2 线程即可，实际按目标阈值调整。
- 目标端口不可达时各任务报连接拒绝/超时，先 `nc -vz <HOST> <PORT>` 确认服务。
- `-M` 模块名写错时报未知模块，先用 `-d` 核对。

## 对应检测观测

- SSH：sshd 日志 `Failed password for` 与 `Accepted password for`；OpenSSH 10.x 默认 `PerSourcePenalties authfail:5` 会在多次失败后临时惩罚来源（见 [ssh-audit.md](ssh-audit.md)）。
- FTP/HTTP：服务端访问日志中的连续 530 / 401。
- 失败与成功模式与 hydra 类似，按并发与端口特征区分工具意义有限，重点在源 IP 与失败频率。

## 来源与许可

- medusa 2.3（Foofus Networks），GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
