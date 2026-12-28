# ncrack 多协议口令测试（R-KALI-075）

- 服务：SSH / RDP / FTP / Telnet / HTTP(S) 等远程认证服务 ｜ 端口：`<PORT>`（按目标服务默认端口） ｜ 动作：RDP/SSH/FTP/Telnet/HTTP 口令字典测试、多用户/多服务并行、服务专属选项与输出/会话恢复 ｜ 工具：`ncrack` ｜ 适用系统与版本：Linux（Kali 包；ncrack 0.8+，Nmap 项目参考手册与 GitHub 仓库核对） ｜ 前提：目标已授权；注意账户锁定阈值、RDP 连接开销与并发限制；HTTP 模块仅支持 Basic/Digest 认证；先核对服务端口与失败响应 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<OUT>` ｜ 证据状态：文档核对

## 单协议与多协议目标

`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv rdp://<TARGET_IP>:<PORT>`
条件：对授权 RDP 目标做单用户名、口令字典测试时使用；RDP 是 Ncrack 中最慢的模块，建议把总并发限制为 1，避免触发锁定或使服务不可用。
作用：`--user` 指定单个用户名（也可用逗号分隔多个，或 `-U <USERS>` 文件）；`-P` 读取口令字典；`rdp://<TARGET_IP>:<PORT>` 是 per-host 服务写法（默认端口 3389，可省略 `:<PORT>`）；`--connection-limit 1` 限制总并发连接数；`-vv` 提高日志详细度；命中时输出 `Discovered credentials for rdp on <TARGET_IP> <PORT>/tcp:` 与账号口令。
`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv ssh://<TARGET_IP>:<PORT>`
条件：对授权 SSH 服务做口令字典测试时使用；OpenSSH 会限制未认证并发连接（`MaxStartups`），并发保持低值。
作用：`ssh://` 选择 SSH 模块（默认端口 22）；其余 `--user`、`-P`、`--connection-limit`、`-vv` 同上；SSH 失败会写入 sshd 认证失败日志，命中输出 `Discovered credentials for ssh on ...`。
`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv ftp://<TARGET_IP>:<PORT>`
条件：对授权 FTP 服务做口令字典测试时使用；FTP 通常每次连接只允许有限次认证，使用低并发并按失败响应确认。
作用：`ftp://` 选择 FTP 模块（默认端口 21）；`--user`/`-P` 提供单用户与口令字典；命中输出 `Discovered credentials for ftp on ...`；匿名检测可把用户设为 `anonymous` 并配置相应口令字典。
`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv telnet://<TARGET_IP>:<PORT>`
条件：对授权 Telnet 服务做口令字典测试时使用；Telnet 较慢且多用于旧网络设备，注意账户锁定。
作用：`telnet://` 选择 Telnet 模块（默认端口 23）；`--user`/`-P`/`--connection-limit`/`-vv` 同上；命中输出 `Discovered credentials for telnet on ...`。
`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv http://<TARGET_IP>:<PORT>`
条件：对授权 HTTP Basic/Digest 认证端点做口令测试时使用；普通 Web 表单登录不属于 `http` 模块（可评估 Ncrack 的 `wordpress`/`wp` 模块或使用其他工具）。
作用：`http://` 选择 HTTP 模块（默认端口 80；TLS 用 `https://` 或 `ssl` 选项）；需要指定路径时在端口后加 `,path=/受保护路径/`（例如 `http://<TARGET_IP>:<PORT>,path=/protected/`，`=` 在值中需转义）；401 挑战是该模块的正常认证交互。

## 多用户、多服务与输出

`ncrack -U <USERS> -P <PASSWORDS> -p rdp,ssh,ftp,telnet,http --connection-limit 1 -oN <OUT> -vv <TARGET_IP>`
条件：需要同一授权目标上并行测试多个默认端口服务、并将结果保存到文件时使用；`<OUT>` 应放在受控目录，结果含真实账号口令，按敏感材料保护。
作用：`-U <USERS>` 用户名字典、`-P <PASSWORDS>` 口令字典；`-p rdp,ssh,ftp,telnet,http` 是全局服务列表（逗号分隔、不要加空格；也可写 `ftp:2121` 指定非默认端口，或使用 `rdp://<TARGET_IP>:<PORT>` 等 per-host 写法）；`--connection-limit 1` 限制总并发；`-oN <OUT>` 输出普通文本格式（XML 用 `-oX`，两种格式用 `-oA` 后接输出前缀；**没有 `-o <OUT>` 或 `-M` 选项**）；`-vv` 提高详细度；`-T0`–`-T5` 调整 timing 模板（越高越快但风险越大），`-f` 每个服务找到即停、`-f -f` 找到任意凭据即全部退出。
`ncrack -U <USERS> -P <PASSWORDS> -m rdp:CL=1,to=30m --connection-limit 1 -oN <OUT> -vv rdp://<TARGET_IP>:<PORT>`
条件：RDP/HTTP 等模块需要按服务限制最大并发、连接延迟或超时时使用；`-m` 后接服务名与选项 只应用到此服务类型，`-g` 后接全局选项 应用到所有服务。
作用：`-m rdp:CL=1,to=30m` 设置 RDP 的最大并发连接数 `CL=1` 与最大测试时间 `to=30m`；常用服务选项还有 `cl`（最小并发）、`CL`（最大并发）、`at`（每连接认证次数）、`cd`（连接间隔）、`cr`（连接重试次数）、`to`（超时；时间可用 `ms`/`s`/`m`/`h` 后缀）；`-U`/`-P` 提供字典，`-oN <OUT>` 保存结果。
`ncrack -U <USERS> -P <PASSWORDS> --passwords-first --pairwise -p ssh,ftp -oN <OUT> <TARGET_IP>`
条件：需要改变用户名/口令迭代顺序或成对组合时使用；`--passwords-first` 对每个用户名先遍历口令（默认相反），`--pairwise` 按配对选择用户名与口令，用于受控的小规模授权测试。
作用：`--passwords-first` 与 `--pairwise` 控制凭据迭代方式，避免默认顺序带来的锁定或覆盖不均；`-p ssh,ftp` 指定服务列表；`-oN <OUT>` 写入命中结果；注意 RDP/SSH/FTP 等模块的锁定阈值，不要用大字典配合高并发。

## 预期输出与失败分支

- 命中输出按服务分组，形如 `Discovered credentials for ssh on <TARGET_IP> <PORT>/tcp:` 后跟 `user pass`；结束输出 `Ncrack done: ... services scanned` / `Ncrack finished.`，无命中只是该字典未覆盖，不代表口令强。
- `-M` 报未知参数 → ncrack 没有 `-M` 选项；服务通过 `-p` 后接逗号分隔的服务列表，或使用 `rdp://<TARGET_IP>` 等 per-host 写法指定。`-o` 误用 → 输出选项是 `-oN`/`-oX` 后接文件名，或 `-oA` 后接输出前缀。
- `--connection-limit` 与 `-m`/`-g` 服务选项：`--connection-limit` 限制总并发连接阈值；`-m` 后接服务名与逗号分隔的 `键=值` 设置模块选项、`-g` 后接逗号分隔的全局 `键=值` 设置为全局，例如 `-m rdp:CL=1,to=30m`。`CL` 是最大并发连接，`cl` 是最小并发，`cd` 是连接延迟，`at` 是每连接认证次数，`cr` 是重试上限，`to` 是服务超时时间；不是所有模块都支持全部选项，先 `-sL` 或 `--help` 核对。
- `http://<TARGET_IP>:<PORT>,path=/protected/` 返回 401/请求失败：`http` 模块只处理 Basic/Digest 认证，不解析表单登录；确认 URL、路径和 TLS（`https://` 或 `ssl`），表单登录考虑其他工具或 Ncrack 的 `wordpress` 模块；`path` 值中的 `=` 需按手册转义，逗号用于分隔服务选项。
- 目标 RDP 响应慢或断连：RDP 模块握手复杂，属最慢模块之一；限制 `CL=1`/`--connection-limit 1` 或使用低 `-T`/连接延迟 `cd`；Windows XP 等旧系统不能处理多并发 RDP，需更保守设置；端口不可达时先确认服务与端口。
- 认证失败次数过多导致锁定或 `ssh` 并发被拒：降低 `--connection-limit`、使用 `-T0`/`-T1`/`cd`、`--stealthy-linear`，并对每个服务设置 `-f`/`-f -f`；Ncrack 默认参数不保证不对生产账户造成锁定，只在授权测试窗口使用。
- 会话中断或恢复：Ctrl-C 后恢复文件保存在 `~/.ncrack/restore.YY-MM-DD_hh-mm`，用 `--resume` 加该文件继续；`--save` 后接文件名 可在启动时保存指定恢复文件；`--append-output` 让 `-oN/-oX` 追加而不是覆盖（XML 追加后可能无法解析，需手工修正）。
- `-U`/`-P` 文件不存在或权限不足：确认路径与读权限；`--user`/`--pass` 使用逗号分隔列表而非文件；`-sL` 只列出将要测试的主机与服务、不发送探测包，适合执行前核对范围。

## 对应检测观测

- 目标认证日志：SSH sshd 的 `Failed password`/`Accepted password`，Windows RDP 登录失败/成功事件，FTP 530/230，Telnet 拒绝日志，HTTP Basic/Digest 的连续 401 与命中后的 200；同一来源 IP 在多个服务端口上同时出现失败认证，是 Ncrack 多服务并行的典型特征。
- 时序与并发：RDP 模块连接耗时较长且保留多个半开握手；`--connection-limit`/`-T` 配置会改变请求频率；HTTPS/HTTP 模块可见连续 401 挑战与 Keepalive 复用。
- 端点与产物：`ncrack` 进程与命令行、`-oN/-oX` 输出文件、`~/.ncrack/restore.*` 恢复文件和 `-vv` 日志可能含真实账号/口令或目标列表；按敏感结果限权保存并在测试后清理。`-sL` 只解析目标列表，不产生目标网络流量。

## 来源与许可

- 项目自行补写，教程文字 MIT 许可；本卡为文档核对，未对真实服务执行认证测试。
- 来源：Nmap 项目 `Ncrack Reference Guide (Man Page)`，<https://nmap.org/ncrack/man.html>；Ncrack 仓库，<https://github.com/nmap/ncrack>；Kali `ncrack` 工具页，<https://www.kali.org/tools/ncrack/>；取得 2026-12-28；仅核对参数与行为，未复制源码；Ncrack 属 Nmap 项目，许可见 <https://nmap.org/book/man-legal.html>；各模块与系统服务按上游许可。
