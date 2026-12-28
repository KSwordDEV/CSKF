# hydra 多协议口令测试（R-TOOL-03，含 R-KALI-062 补写）

- 服务：SSH / FTP / RDP / SMB / MySQL / MSSQL / PostgreSQL / Redis / LDAP3 / SNMP / HTTP 认证等远程服务 ｜ 端口：`<PORT>`（按目标服务） ｜ 动作：单用户多口令、多用户单口令、组合文件、多目标、模块帮助与结果留痕，及匿名 FTP 与 http-post-form 表单字典测试 ｜ 工具：`hydra` ｜ 适用系统与版本：Linux；hydra 9.7（Kali 包，帮助与 hydra.1 手册核对） ｜ 前提：目标已授权；注意账户锁定阈值与并发 `-t`/`-T`；先确认服务端口和登录失败响应特征；RDP/SMB 建议 `-t 1`；Kali 9.7 未编译 afp/ncp/oracle/sapr3 模块 ｜ 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<PASS>`、`<PATH>`、`<COMBO>`、`<TARGETS>`、`<OUT>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-062 补写）

## SSH / FTP

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 4 -f -I ssh://<HOST>`
条件：SSH 已知用户名、用口令字典测试时使用；`-t 4` 控制并发避免触发锁定。
作用：`-l` 单用户、`-P` 口令字典、`-s` 端口、`-t` 并发任务数、`-f` 首个命中即停、`-I` 忽略旧的 restore 文件；命中输出 `[<PORT>][ssh] host: <HOST> login: <USER> password: <PASS>`。
`hydra -L <USERS> -p <PASS> -s <PORT> -t 4 -f -I ssh://<HOST>`
条件：多用户名试同一口令（横向喷洒）时使用。
作用：`-L` 用户名字典、`-p` 单口令；每个账户只尝试一次，降低锁定风险。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 4 -f -I ftp://<HOST>`
条件：FTP 已知用户名、字典测试时使用。
作用：参数同 SSH，协议改为 `ftp://`；命中输出 `[<PORT>][ftp] host: <HOST> login: <USER> password: <PASS>`。
`hydra -l anonymous -e n -s <PORT> -t 1 -I ftp://<HOST>`
条件：检测 FTP 是否允许匿名或空口令登录时使用；`-t 1` 单任务。
作用：`-e n` 额外尝试空口令；匿名可登录时输出 `login: anonymous`（口令为空）。

## 组合文件、多目标与顺序控制

`hydra -C <COMBO> -e nsr -t 2 -o <OUT> ssh://<HOST>`
条件：已有冒号分隔的 `login:pass` 组合文件，并需额外尝试常见简单口令变体时使用；组合文件可能含真实口令，按敏感文件限权保存。
作用：`-C` 从 `<COMBO>` 读取每行 `login:pass`（代替 `-L`/`-P`）；`-e nsr` 为每个登录名额外尝试空口令（`n`）、登录名作口令（`s`）和反写登录名（`r`）；`-o <OUT>` 将命中账号写入文件而非仅在 stdout 输出，`-b json`/`jsonv1` 可改输出格式；`-t 2` 限制并发。
`hydra -L <USERS> -P <PASSWORDS> -u -t 2 -o <OUT> ssh://<HOST>`
条件：需要按“先在所有登录名上试第一个口令再换下一个口令”的顺序执行时使用；与默认顺序相反，仍须遵守授权范围与锁定阈值。
作用：默认 hydra 对一个登录名试完所有口令后再换下一个登录名；`-u` 改为循环用户优先（password-first），在 `-L`/`-P` 组合下用于控制尝试顺序；`-o` 写入命中结果。
`hydra -C <COMBO> -M <TARGETS> -T 8 -t 2 -o <OUT> ssh`
条件：需要并行测试多台授权主机时使用；`<TARGETS>` 每行一个主机（可写 `host:port`），服务名 `ssh` 放在命令末尾，不要用 `ssh://` URI 形式。
作用：`-M <TARGETS>` 读取目标清单，`-T 8` 限制所有目标的总并发连接数（默认 64），`-t 2` 限制单目标并发（默认 16）；`-f` 每台主机首个命中即停、`-F` 任意主机首个命中即停；`-C <COMBO>` 或 `-L`/`-P` 提供凭据；`-o <OUT>` 记录命中；`-K` 可跳过已失败组合。
`hydra -U smb`
条件：执行前需要查看某服务模块的专用参数时使用；将 `smb` 换成 `rdp`、`mysql`、`mssql`、`postgres`、`ldap3`、`snmp`、`http-get` 等模块名。
作用：`-U smb` 打印该模块的可选参数与用法，不发起认证请求；模块有专属选项时用 `-m OPT` 传入。

## 主流服务模块

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 1 -o <OUT> rdp://<HOST>`
条件：对授权 RDP 目标做小规模字典验证时使用；`rdp://` 是 hydra 9.7 支持的模块，默认端口 3389；并发固定低值（`-t 1`），避免触发锁定。
作用：`-l`/`-P` 指定用户名与口令字典、`-s` 指定非默认端口、`-t 1` 单并发、`-o` 记录命中；模块有专属参数时先用 `hydra -U rdp` 查看并用 `-m` 传入。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 1 -o <OUT> smb://<HOST>`
条件：对授权 SMB 服务做口令测试时使用；默认端口 445，SMB 失败常快速触发域/本机账户锁定，建议 `-t 1`。
作用：`smb://` 使用 hydra SMB 模块（9.7 同时编译 `smb`/`smb2`），`-s` 可指定非默认端口，`-o` 记录命中；域/工作组等模块参数用 `hydra -U smb` 查看后以 `-m` 传入。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -o <OUT> mysql://<HOST>`
条件：对授权 MySQL 服务做口令测试时使用；默认端口 3306，`-s` 可指定实际端口。
作用：`mysql://` 使用 MySQL 模块验证数据库账户口令，`-o` 写入命中；不要对生产账号开启高并发，先确认锁定策略。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -o <OUT> mssql://<HOST>`
条件：对授权 Microsoft SQL Server 做口令测试时使用；默认端口 1433，`-s` 可指定实例端口。
作用：`mssql://` 使用 MSSQL 模块，`-o` 记录命中；模块参数（如数据库/协议选项）用 `hydra -U mssql` 查看后以 `-m` 传入。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -o <OUT> postgres://<HOST>`
条件：对授权 PostgreSQL 服务做口令测试时使用；默认端口 5432，`-s` 指定非默认端口。
作用：`postgres://` 使用 PostgreSQL 模块测试数据库账户口令，`-o` 记录命中；模块可用选项见 `hydra -U postgres`。
`hydra -P <PASSWORDS> -s <PORT> -t 2 -o <OUT> redis://<HOST>`
条件：对授权 Redis 服务测试访问口令时使用；Redis 认证通常只有口令，无需 `-l` 用户名，默认端口 6379。
作用：`redis://` 用 `-P` 中的口令列表执行 AUTH 尝试，`-o` 记录命中；若 Redis 未设置口令，hydra 会提示服务不需要口令而不是给出命中；高并发可能触发目标保护或连接限制。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -o <OUT> ldap3://<HOST>`
条件：对授权 LDAP 目录服务测试绑定凭据时使用；hydra 9.7 模块名为 `ldap2`/`ldap3`（含 `ldap3-crammd5`、`ldap3-digestmd5` 等变体），没有独立的 `ldap://` 模块名；默认端口 389。
作用：`ldap3://` 对目录服务发起绑定验证，`<USER>` 应为目标目录接受的绑定标识（按实际目录配置填写），`-o` 记录命中；LDAPS 可用 `-S` 或 `ldaps` 对应模块变体，模块选项用 `hydra -U ldap3` 查看。
`hydra -P <PASSWORDS> -t 2 -o <OUT> snmp://<HOST>`
条件：对授权网络设备的 SNMP community 字符串做字典审计时使用；默认 UDP 161，不需要登录名，`-P` 中每行一个待测 community 字符串。
作用：`snmp://` 使用 SNMP 模块尝试 community 字符串，`-o` 记录命中；hydra 9.7 帮助列出 SNMP v1/v2/v3 支持，v3 认证/加密参数与超时用 `hydra -U snmp` 查看后用 `-m` 传入；高并发或大字典易对设备造成压力。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -o <OUT> http-get://<HOST><PATH>`
条件：HTTP Basic/Digest 认证（响应为 401 并带 `WWW-Authenticate`）时使用；`<PATH>` 以 `/` 开头（如 `/protected/`），普通表单登录仍用 `http-post-form`。
作用：`http-get://<HOST><PATH>` 向受保护路径发起 GET 并携带认证信息，`-s` 指定非默认端口，`-o` 记录命中；HTTPS 目标改用 `https-get://`（或在需要 TLS 的模块配合 `-S`）；该模块会收到 401 挑战，不应与表单登录混淆。

## http-post-form 与 401 陷阱

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 4 -f -I <HOST> http-post-form "<PATH>:username=^USER^&password=^PASS^:F=INVALID"`
条件：对 HTTP 登录表单做字典测试时使用；`<PATH>` 为表单提交路径（如 `/login`），需先看失败页返回内容。
作用：`http-post-form` 三段以冒号分隔：表单路径、POST 体（`^USER^`/`^PASS^` 为 hydra 的替换关键字）、判据。`F=` 指定失败页特征串（登录失败时页面包含 `INVALID`），也可用 `S=` 指定成功页特征串。判据填错会把失败页误判为命中；旧式语法需把 `<HOST>` 放在服务名之前，URI 形式为 `http-post-form://<HOST><PATH>:...`。

## 预期输出与失败分支

- `-C <COMBO>` 每行必须是冒号分隔的 `login:pass`；格式错误或无有效行会导致该文件无命中或报错，先用小样本核对并用 `-L/-P` 对照；`-C` 与 `-L/-P` 互斥（替代关系）。
- `-M <TARGETS>` 模式下服务名应放在末尾（如 `hydra ... -M targets.txt ssh`），不要在目标文件里写 `ssh://` URI；目标清单每行 `host` 或 `host:port`，`-T` 是所有主机的总并发、`-t` 是单主机并发，`-f` 仅当前主机命中即停、`-F` 任意主机命中即停，`-o` 输出命中，`-b` 选修 `text`/`json`/`jsonv1`。
- `-u` 改变尝试顺序而非提高速度：默认对一个登录名跑完所有口令，`-u` 改为先在所有登录名上试当前口令；与 `-x` 联用时 `-u` 被隐式启用；顺序改变会影响锁定风险与日志形态。
- 登录失败返回 HTTP 401 时：hydra 每次尝试报 `[ERROR] received HTTP error code 401. The target may be using HTTP auth, not a web form. Use module "http-get" instead, or set "1=".`，但仍可能给出命中并写出 `./hydra.restore`；先看接口失败状态码，401 改用 `http-get` 或按错误提示调整判据。
- 失败页返回 200：用页面内容做 `F=`/`S=` 判据（失败含 `INVALID`、成功含 `WELCOME` 等），不要只看状态码；路径不存在或无命中时输出 `1 of 1 target completed, 0 valid password found`，不报错。
- 模块名报 `no service`/不可用：先看 `hydra -h` 的已编译服务列表；本机 9.7 帮助明确未编译 `afp`、`ncp`、`oracle`、`sapr3`；LDAP 使用 `ldap2`/`ldap3` 而非 `ldap`；模块专属参数用 `hydra -U 模块名` 查，`hydra -U ssh` 会提示该模块无可选参数。
- Redis 无用户名参数时用 `-P <PASSWORDS>` 作纯口令认证，服务端未配置口令时 hydra 会提示服务不需要口令，不要把该提示当作口令命中；非默认端口用 `-s <PORT>`。
- 目标端口不通（如 SMB 无 445）：`[ERROR] could not connect to target smb://<HOST>:445/`，退出码仍可能为 0；先确认端口与服务；连续失败可能触发账户锁定，先按锁定阈值估算字典规模与 `-t`；RDP/SMB 建议 `-t 1`，避免使用默认 16 并发。
- `-o <OUT>` 会把命中账号口令写入文件（可能含真实凭据），按敏感证据限权保存并在交接后按规范清理；`-I` 忽略旧 restore 文件，恢复中断任务用 `-R`。

## 对应检测观测

- 每次尝试对应一次认证请求；Web 访问日志可按时间窗、请求频率与 UA 聚类（hydra 默认 UA 可识别）；`http-get` 以 401 挑战序列出现，`http-post-form` 为连续 POST 表单提交。
- SSH/FTP 失败记录（sshd 认证失败日志、FTP 530）与成功记录；Windows 目标对应 4625，失败集中来自单一源 IP；RDP/SMB 认证失败与锁定事件、MySQL/MSSQL/Postgres 登录失败与连接限制、Redis AUTH 失败、LDAP bind 失败、SNMP 高频 UDP 161 请求均可与源 IP/时间窗关联。
- `-M` 多目标模式会在多个主机上出现同一来源、相近时间窗的失败认证；`-u` 与 `-C` 会改变用户名/口令尝试顺序，检测上应按失败次数与账户分布判断，而非只看单一速率。
- 认证失败模式与 medusa 相同，区别在并发与目标端口；命中输出与 `-o` 文件属敏感结果，本机执行记录按受控材料管理。

## 来源与许可

- hydra 9.7（van Hauser/THC），AGPL-3.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含单机用户名、靶场输出记录。
- 来源：Kali `hydra` 工具页（9.7 帮助与示例），<https://www.kali.org/tools/hydra/>；hydra `hydra.1` 手册（vanhauser-thc/thc-hydra），<https://raw.githubusercontent.com/vanhauser-thc/thc-hydra/master/hydra.1>；hydra 仓库 README 与源码（vanhauser-thc/thc-hydra，含 redis/snmp/ldap 模块），<https://github.com/vanhauser-thc/thc-hydra>；取得 2026-12-27；R-KALI-062 补写命令为文档核对，仅核对参数与行为，未复制源码；许可按上游仓库。
