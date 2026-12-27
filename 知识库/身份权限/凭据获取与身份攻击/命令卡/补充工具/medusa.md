# medusa 口令测试（R-TOOL-02，含 R-KALI-063 补写）

- 服务：SSH / FTP / RDP / SMB / MySQL / MSSQL / SNMP / VNC / Web 表单等远程认证服务 ｜ 端口：`<PORT>`（按目标服务默认端口） ｜ 动作：单用户多口令、多用户单口令、匿名 FTP 检测、主机列表与组合文件测试、模块参数配置 ｜ 工具：`medusa` ｜ 适用系统与版本：Linux；medusa 2.3（Kali，Kali 帮助/官方文档与模块源码核对） ｜ 前提：目标在授权范围内；注意账户锁定阈值与 `-t` 并发组合；RDP 模块依赖 FreeRDP 3，SMBNT 支持 SMBv1 与 libsmb2 的 SMBv2/3；SNMP 的 `ACCESS:WRITE` 会回写 sysLocation，仅在明确授权写测试时使用 ｜ 占位符：`<HOST>`、`<HOSTS>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<PASS>`、`<COMBO>`、`<OUT>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-063 补写）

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

## 主机列表、组合文件与模块选项

`medusa -d`
条件：需要查看内置模块名与用法时使用。
作用：列出可用模块（如 `ssh`、`ftp`、`rdp`、`smbnt`、`mysql`、`mssql`、`snmp`、`vnc`、`web-form` 等）。
`medusa -M smbnt -q`
条件：运行 SMBNT 前查看模块参数（`GROUP`、`PASS`、`NETBIOS` 等）时使用；其他模块同样以 `medusa -M web-form -q` 的形式查看。
作用：只打印该模块的可用选项与示例，不发起认证；模块选项通过 `-m KEY:VALUE` 传入，可重复多个 `-m`。
`medusa -M smbnt -C <COMBO> -O <OUT>`
条件：已把目标主机、用户名、口令/哈希整理成组合文件时使用；格式为每行 `host:user:password`（冒号分隔，空字段由 `-H/-U/-p/-P` 补全），或 PwDump 格式 `user:id:lm:ntlm:::`；结果日志追加到 `<OUT>`。
作用：`-C` 读取组合文件，`-M smbnt` 按行测试；若首行为 `:user:password` 这类无主机格式，需同时用 `-H <HOSTS>` 提供主机；`-O` 追加日志；首行冒号数不符合格式会报 `FATAL: Invalid combo file format.`。
`medusa -H <HOSTS> -U <USERS> -P <PASSWORDS> -t 4 -T 2 -L -M smbnt -O <OUT>`
条件：需要同时测试多台授权主机并限制并发时使用；先裁剪 `<HOSTS>`/`<USERS>`/`<PASSWORDS>` 规模，避免触发大面积锁定。
作用：`-H` 主机文件、`-U` 用户字典、`-P` 口令字典；`-T` 同时测试的主机数、`-t` 同时测试的登录数、`-L` 按用户并行；`-F` 任意主机命中即停（`-f` 仅当前主机命中即停）；`-O` 追加日志。
`medusa -h <HOST> -u <USER> -P <PASSWORDS> -M smbnt -m GROUP:LOCAL -O <OUT>`
条件：需要指定 SMBNT 认证范围或哈希模式时使用；`GROUP:LOCAL` 测本地账户，`GROUP:DOMAIN` 测域账户，`-m PASS:HASH` 表示 `-P` 提供的是 NTLM 哈希而非明文口令。
作用：`-m` 将模块参数传给 `smbnt`；SMBNT 默认先试 TCP/445（Native Win2000 模式），失败可回退 TCP/139；`-m NETBIOS` 可强制只走 NetBIOS/139。
`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M rdp -t 2 -O <OUT>`
条件：对授权 RDP 目标做小规模口令字典验证时使用；`rdp` 模块基于 FreeRDP 3，不使用 `-m` 时按普通口令认证，支持 `-m DOMAIN:` 后接域名与 `-m PASS:HASH`（哈希传递，需版本支持）。
作用：`-n` 指定非默认端口（默认 3389）、`-t 2` 限制并发、`-O` 追加日志；命中输出 `ACCOUNT FOUND: [rdp] ...`；大量失败可能触发账户锁定与告警。
`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M mysql -O <OUT>`
条件：对授权 MySQL 服务做口令测试时使用；默认端口 3306，`-n` 指定实际端口。
作用：`-M mysql` 测试 MySQL 登录；旧版非 SHA1 哈希可用 `-m PASS:HASH` 配合 `-P` 或 `-U` 传入哈希列表；结果日志用 `-O` 追加。
`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M mssql -t 2 -O <OUT>`
条件：对授权 MSSQL 服务做口令测试时使用；模块可能自动探测 SQL 端口，`-n` 可指定非默认端口。
作用：`-M mssql` 测试 MSSQL 登录；MS-SQL Developer/Express 的并发 governor 可能限制同时连接数，`-t` 保持低值（如 2）；日志用 `-O` 追加。
`medusa -h <HOST> -u <USER> -P <PASSWORDS> -M snmp -m TIMEOUT:2 -O <OUT>`
条件：需要审计授权设备的 SNMP community 字符串时使用；`<PASSWORDS>` 在 SNMP 模块中代表 community 字符串字典，`-u` 仍需给一个任意占位值（模块不使用该用户字段）；UDP 161 无响应超时与 `TIMEOUT` 配合。
作用：`-M snmp` 批量发送 SNMP GET 请求，命中时返回对应 community；`-m TIMEOUT:2` 设置等待秒数，`-m VERSION:2C` 切到 v2c（默认 v1）；`-m ACCESS:WRITE` 会读取并回写目标的 `sysLocation`，仅在明确授权写测试时使用。
`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M vnc -m MAXSLEEP:60 -O <OUT>`
条件：对授权 VNC 服务做口令测试或核对 anti-brute-force 延迟时使用；VNC 默认 5900+display，`-n` 指定实际端口。
作用：`-M vnc` 支持无口令/仅口令 VNC 以及 UltraVNC 的 MS-Logon 用户名口令模式；仅口令 VNC 时 `<USER>` 可填任意占位值；`-m MAXSLEEP:60` 限制遇到 RealVNC 延时后的最大等待秒数，`-m DOMAIN:` 后接域名用于 UltraVNC 域登录；`-O` 追加日志。
`medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M web-form -m 'FORM:login.php' -m 'DENY-SIGNAL:Invalid credentials' -m 'FORM-DATA:post?user=&pass=&submit=Login' -O <OUT>`
条件：对授权 Web 登录表单做口令测试时使用；先确认失败页含 `DENY-SIGNAL` 文本、成功页不含该文本，HTTPS 可加 `-s`；只在自有或授权测试站点运行。
作用：`-M web-form` 使用 `-m FORM:` 指定表单路径、`-m DENY-SIGNAL:` 指定失败标志文本（默认 `Login incorrect`）、`-m FORM-DATA:` 指定方法（`post`/`get`）与字段（用户名在前、口令在后，可加其他字段）；`-m CUSTOM-HEADER:` 可多次传入自定义头/Cookie；`-m USER-AGENT:` 覆盖默认 UA；`-O` 追加日志。

## 预期输出与失败分支

- `-C <COMBO>` 组合文件报 `FATAL: Invalid combo file format.`：首行不是 `host:user:password`（或 PwDump `user:id:lm:ntlm:::`）格式；检查首行冒号数与字段，或无主机/用户字段时是否配套 `-H/-U/-p/-P`；也可改用 `-u -P`、`-U -p`、`-H -U -P` 等独立输入形式。
- 字典不含正确口令时只输出 `ACCOUNT CHECK`，不打印 `ACCOUNT FOUND`；没有 `ACCOUNT FOUND` 即未命中，不要按 `ACCOUNT CHECK` 计数当成功。
- `-t` 越大越快，但越容易触发锁定与限速；回环靶场用 2 线程即可，实际按目标阈值调整；多主机时同时控制 `-T`（主机并发）与 `-L`（按用户并行），`-f` 仅当前主机命中即停，`-F` 任意主机命中即停。
- `-m` 报模块参数错误或被忽略 → 先用 `medusa -M smbnt -q` 的形式查看该模块可用 `KEY:VALUE` 选项；`-m` 是模块参数而非端口/线程/超时（对应 `-n`/`-t`/`-T`/`-g`/`-r`），不要传通用选项给 `-m`。
- `-n` 是非默认 TCP 端口而不是线程数；`-O <OUT>` 是追加日志文件，使用前确认路径与写入权限；`-d` 只列模块，不执行测试。
- 目标端口不可达时各任务报连接拒绝/超时，先 `nc -vz <HOST> <PORT>` 确认服务；`-M` 模块名写错时报未知模块，先用 `-d` 核对；`rdp` 依赖 FreeRDP 3，缺失时模块不可用或报错。
- `web-form` 结果全判失败或全部误报 → 校对 `FORM-DATA:` 字段顺序（用户名在前、口令在后）与 `DENY-SIGNAL:` 文本是否只出现在失败页；HTTPS 目标漏加 `-s`、路径写错或需要 Cookie 时会出现连接/跳转失败；`vnc` 触发延时或退出 → 调整 `-m MAXSLEEP:`；`snmp` 无输出多为 community 不正确或 UDP 161 不通，`ACCESS:WRITE` 会产生写操作。

## 对应检测观测

- SSH：sshd 日志 `Failed password for` 与 `Accepted password for`；OpenSSH 10.x 默认 `PerSourcePenalties authfail:5` 会在多次失败后临时惩罚来源（见 [ssh-audit.md](ssh-audit.md)）。
- FTP/HTTP/Web 表单：服务端访问日志中的连续 530 / 401 / 403，以及同一来源 IP 高频 `POST`/失败页请求；`-M web-form` 的请求会带自定义或默认 UA。
- SMB/RDP/MySQL/MSSQL：目标认证日志中的连续失败与锁定事件；`-M rdp` 由 FreeRDP 发起 NLA 认证；`-M mssql` 并发过高可能触发 SQL 连接限制或告警；`-O` 日志含命中账号/口令，按敏感结果保护。
- SNMP/VNC：SNMP 侧可见高频 UDP GET（`ACCESS:WRITE` 有 SET 操作）；VNC 失败握手与延时触发；结果与操作起止时间对应授权窗口。
- 失败与成功模式与 hydra 类似，按并发与端口特征区分工具意义有限，重点在源 IP 与失败频率。

## 来源与许可

- medusa 2.3（Foofus Networks），GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
- 来源：Kali `medusa` 工具页（2.3），<https://www.kali.org/tools/medusa/>；Foofus Networks Medusa 官方文档，<https://jmk-foofus.github.io/medusa/medusa.html>；medusa 仓库 README 与模块源码（jmk-foofus/medusa，含 `web-form.c`/`snmp.c`/`rdp.c`/`mysql.c`/`mssql.c`/`vnc.c` 的 `showUsage`），<https://github.com/jmk-foofus/medusa>、<https://raw.githubusercontent.com/jmk-foofus/medusa/master/README.md>；Debian `medusa(1)` 手册，<https://manpages.debian.org/testing/medusa/medusa.1.en.html>；取得 2026-12-27；R-KALI-063 补写命令为文档核对，仅核对参数与行为，未复制源码；许可按上游仓库。
