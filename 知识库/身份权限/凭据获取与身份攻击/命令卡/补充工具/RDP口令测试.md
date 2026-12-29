# RDP 口令测试（R-KALI-076）

- 服务：RDP（Remote Desktop Protocol / Terminal Services） ｜ 端口：3389/tcp（自定义 `<PORT>`） ｜ 动作：对授权 RDP/NLA 端点做低并发口令字典验证与结果留痕 ｜ 工具：`hydra`、`ncrack`、`medusa`、`crowbar`、`patator`（`xfreerdp`/FreeRDP 3 为 crowbar、patator 运行时依赖） ｜ 适用系统与版本：Linux（Kali Rolling 包入口；hydra 9.9、ncrack 0.7+、medusa 2.3、crowbar 4.2、patator 1.1.0；FreeRDP 3；按上游源码、官方手册与 Kali 包版本核对） ｜ 前提：目标已授权并限定测试时间窗；确认 RDP 端口可达、NLA/CredSSP 状态、账户锁定阈值与域/本地账户格式；只做小字典、单并发或低并发；未启用 NLA、双因素认证或锁定阈值严格的目标不做口令测试；命中结果按敏感材料保护 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<PASS>`、`<DOMAIN>`、`<OUT>` ｜ 证据状态：文档核对

## RDP/NLA 口令字典测试

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 1 -f -V -o <OUT> rdp://<TARGET_IP>`
条件：授权 RDP 已启用 NLA/CredSSP、需要对单用户名做小字典验证时使用；`-t 1` 单并发，先核对锁定策略与测试时间窗；目标未启用 NLA 时不要继续（hydra 9.9 会探测并跳过不可验证目标）。
作用：`-l` 单用户（多用户 `-L`）、`-P` 口令字典、`-s` 端口（默认 3389）、`-t 1` 单并发、`-f` 首个命中即停、`-V` 显示每次尝试、`-o <OUT>` 记录命中；`rdp://` 使用 FreeRDP3 的 RDP 模块，命中输出形如 `[<PORT>][rdp] host: <TARGET_IP> login: <USER> password: <PASS>`。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 1 -f -o <OUT> rdp://<TARGET_IP>/<DOMAIN>`
条件：账户属于 Windows 域、需要明确传入域时使用；也可用 `-m <DOMAIN>` 传同一模块参数；域/本地账号格式先用单组无效口令核对。
作用：目标 URL 中 `/<DOMAIN>` 作为 RDP 模块参数传给 FreeRDP 的 Domain 字段（`hydra -U rdp` 的示例也是 `rdp://主机/域名` 形式）；`-s <PORT>` 仍控制端口，其余参数同上；不要把域写进 `-l` 用户名。
`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv -oN <OUT> rdp://<TARGET_IP>:<PORT>`
条件：授权 RDP/NLA 目标，需要用 ncrack 做单用户/小字典低并发验证时使用；RDP 模块握手慢，保持 `--connection-limit 1`，可再加 `-m rdp:CL=1,to=30m` 限制 RDP 并发与最大破解时长（`to` 是服务最大破解时间，不是单次连接超时）；`<PORT>` 为 3389 时可省略。
作用：`--user` 逗号分隔用户名列表（单用户即一个用户名；多用户文件用 `-U <USERS>`）、`-P` 口令字典、`--connection-limit 1` 总并发上限、`-vv` 详细日志、`-oN <OUT>` 保存文本结果；`rdp://` 选择 RDP per-host 服务，命中输出 `Discovered credentials for rdp on <TARGET_IP> <PORT>/tcp:` 与账号口令；`-p` 是服务列表（如 `rdp`、`ftp:3500`），端口优先写在 URL 的 `:<PORT>`。
`medusa -h <TARGET_IP> -n <PORT> -u <USER> -P <PASSWORDS> -M rdp -t 2 -O <OUT>`
条件：授权 RDP 目标、使用 medusa 2.3 的 FreeRDP3 `rdp` 模块做小规模字典验证时使用；域账户追加 `-m DOMAIN:<DOMAIN>`；模块不支持 Windows 2003/XP 及更早版本，注意锁号与连接开销。
作用：`-h` 单目标、`-n` 端口（默认 3389）、`-u` 单用户、`-P` 口令字典、`-M rdp` 选择 RDP 模块、`-t 2` 低并发、`-O <OUT>` 追加日志；命中输出 `ACCOUNT FOUND: [rdp] ...`；模块还支持 `-m PASS:HASH` 哈希传递，见 [medusa.md](medusa.md)。
`crowbar -b rdp -s <TARGET_IP>/32 -p <PORT> -u <USER> -C <PASSWORDS> -n 1 -o <OUT>`
条件：授权 RDP/NLA 目标、使用 crowbar 4.2 的 RDP 模式做单用户口令字典验证时使用；依赖 `/usr/bin/xfreerdp` 与图形环境 `$DISPLAY`；`-n 1` 单线程，先确认目标允许 NLA；域账号按 Crowbar README 的 `域\用户名`/`用户名@域` 形式并先核对反斜杠转义。
作用：`-b rdp` 选择 RDP、`-s <TARGET_IP>/32` 单目标 CIDR、`-p` 端口、`-u` 单用户（`-U <USERS>` 用户文件）、`-C` 口令文件（`-c` 单口令）、`-n 1` 并发线程、`-o <OUT>` 输出文件（默认 `crowbar.out`，`-l` 默认 `crowbar.log`）；成功标记为 xfreerdp 的 `Authentication only, exit status 0`。
`patator rdp_login host=<TARGET_IP> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1 --rate-limit 1`
条件：授权 RDP/NLA 目标、使用 patator 1.1.0 `rdp_login` 做单线程限速验证时使用；实现依赖本机 `xfreerdp`（调用 `/sec:nla +auth-only`），先以无效口令确认本机 `exit:`/`err:` 输出形态和失败过滤条件。
作用：`host`/`port`/`user`/`password` 是 `rdp_login` 模块参数，`password=FILE0 0=<PASSWORDS>` 读取口令字典，`--threads=1` 单线程、`--rate-limit 1` 每次尝试间隔 1 秒；每次结果返回 xfreerdp 退出码与 `exit:`/`err:` 消息，默认并非只显示命中，需用 `-x ignore:...` 按核对的失败片段过滤（示例语法见 `patator --help` 的 `-x actions:conditions`）。

## 预期输出与失败分支

- 命中输出：hydra 打印 `[<PORT>][rdp] host: ... login: ... password: ...`；ncrack 打印 `Discovered credentials for rdp on ...`；medusa 打印 `ACCOUNT FOUND: [rdp] ...`；crowbar 打印 `RDP-SUCCESS : ...`；patator 需按 `xfreerdp` 的 `exit:`/`err:` 字段判读。未命中只说明该字典未覆盖，不等于口令强。
- Hydra 9.9 在探测到目标未启用 NLA/CredSSP（如 xrdp 或关闭 NLA 的 Windows）时输出 `does not enforce NLA/CredSSP ... Skipping this target` 并跳过；这是防误报，不是口令错误。9.7 等旧版没有该探测，非 NLA 目标可能把所有口令误报为成功，核对版本与 NLA 状态后再采信结果。
- Crowbar 将 `alert internal error` 标为 `RDP-SUCCESS (ACCOUNT_LOCKED_OR_PASSWORD_EXPIRED)`、将 `insufficient access privileges` 标为 `RDP-SUCCESS (INSUFFICIENT PRIVILEGES)`；这些不是正常口令命中，出现后立即停止测试并检查账号状态。`Please check $DISPLAY...` 或 `Host isn't up` 是环境/连通性问题，分别检查图形会话与 3389 端口。
- `xfreerdp` 缺失或路径不符：crowbar 固定检查 `/usr/bin/xfreerdp`，patator 通过 `which('xfreerdp')` 检查；安装 FreeRDP 3 并确认图形环境（crowbar 需要 `$DISPLAY`）。端口不通时先核对 3389/tcp 与防火墙，不要继续尝试口令。
- 账户锁定或大量失败：立即降低并发/停止；先检查 Windows 账户锁定策略与已失败次数；`-t 1`、`--connection-limit 1`、`--threads=1`、`-n 1` 只是低并发，不代表不会锁号。双因素认证、智能卡等交互式/MFA 登录无法用本类字典测试得出弱口令结论。
- `ncrack -p 3389` 语义：`-p` 是服务列表（可带服务端口，如 `ftp:3500`），不是单独的端口参数；per-host 写法中端口直接放在 `rdp://<TARGET_IP>:<PORT>`，`-m rdp:CL=1,to=30m` 中 `CL` 为连接并发上限、`to` 为服务最大破解时长，`-g` 与其余键值需按 Nmap 参考手册核对。
- `patator` 把每次尝试都打印/计数时不要误判全部为命中：先跑一条错误口令，观察 `mesg` 中是否含 `err:`，再用 `-x ignore:fgrep=...`（或 `ignore:code=...`）过滤；不同 FreeRDP 版本的成功/失败字符串可能变化，需结合实际输出核对。
- 所有输出文件（`-o <OUT>`、`-oN <OUT>`、`-O <OUT>`、`crowbar.out`、`crowbar.log`、patator 日志）以及命令行中的用户名/口令都可能泄露凭据，测试结束后按敏感材料限权保存或清理。

## 对应检测观测

- Windows 安全日志：Security 4625（登录类型 10 的失败交互登录；经 NLA 预认证时也可记录为类型 3）、4776（NTLM 认证失败）、4740（账户锁定）以及登录成功后 4624（类型 10）/终端服务 Operational 事件 1149；大量失败来自同一源 IP 或在短时间内针对多个账号出现是口令字典测试的典型特征。
- 会话/连接层：网络侧可见 3389/tcp 突发新建连接、TLS/X.224/NLA 协商与重连；RDP 模块握手开销大，低并发下仍会出现比正常用户更密集的连接与认证失败周期；结合来源 IP、时间窗、`-T`/超时设置对照授权测试窗口。
- 端点与产物：客户端/测试机出现 `hydra`、`ncrack`、`medusa`、`crowbar`、`xfreerdp`、`patator` 进程及高 CPU/网络连接；命中输出文件、`crowbar.out`/`crowbar.log`、patator 日志与 shell 历史含真实账号口令，属于敏感证据。
- 机制与连接控制见 [RDP.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/RDP.md)；工具细节见 [hydra.md](hydra.md)、[ncrack.md](ncrack.md)、[medusa.md](medusa.md)、[patator与crowbar.md](patator与crowbar.md)。

## 来源与许可

- 本卡为文档核对：按上游源码、官方手册与 Kali 工具页核对命令、默认值与边界；未对真实 RDP 服务执行口令测试。项目自行补写，教程文字 MIT 许可。
- 来源：hydra v9.9 `hydra-rdp.c`（NLA/CredSSP 探测、域参数与用法），<https://github.com/vanhauser-thc/thc-hydra/blob/v9.9/hydra-rdp.c>；hydra 9.9 主程序 `hydra.c`（`-m` 与 URL 参数解析），<https://github.com/vanhauser-thc/thc-hydra/blob/v9.9/hydra.c>；Kali `hydra` 包信息（9.9-1），<https://pkg.kali.org/pkg/hydra>；Nmap `Ncrack Reference Guide (Man Page)`，<https://nmap.org/ncrack/man.html>；medusa 2.3 `src/modsrc/rdp.c`（FreeRDP 模块选项与解析），<https://github.com/jmk-foofus/medusa/blob/master/src/modsrc/rdp.c>；crowbar v4.2 `lib/main.py` 与 README（`-b rdp`、成功/锁定判据、域用户名写法），<https://github.com/galkan/crowbar/blob/v4.2/lib/main.py>、<https://github.com/galkan/crowbar/blob/v4.2/README.md>；patator 1.1.0 `src/patator/patator.py`（`RDP_login` 调用 `xfreerdp /sec:nla +auth-only`、参数与输出字段），<https://github.com/lanjelot/patator/blob/master/src/patator/patator.py>；取得 2026-12-28；仅核对参数与行为，未复制源码；许可按上游仓库：hydra AGPL-3.0、ncrack（Nmap 项目许可见 <https://nmap.org/book/man-legal.html>）、medusa GPL-2.0、crowbar GPL-3.0、patator GPL-2.0。
