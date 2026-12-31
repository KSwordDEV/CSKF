# DHCP/NTP 客户端探测与时间偏差核对（R-KALI-163）

- 服务：DHCPv4 服务端、NTP 服务端与 chrony 监控接口 ｜ 端口：DHCP 67/udp（服务端）与 68/udp（客户端）；NTP 123/udp；chrony 监控 323/udp ｜ 动作：DHCP 请求/通知探测、NTP 单次查询、守护进程对等体与跟踪状态核对 ｜ 工具：`dhcping`、`ntpdate`（Kali 为 ntpdig 兼容 shim）、`ntpq`、`chronyc` ｜ 适用系统与版本：Kali Rolling 的 `dhcping 1.2-6`、`ntpsec 1.2.5+dfsg-1`（`ntpq`/`ntpdig`）、`ntpsec-ntpdate 1.2.5+dfsg-1`（`ntpdate` shim）、`chrony 4.9-3` ｜ 前提：仅限书面授权与隔离靶场；`dhcping` 必须以 root 运行，且服务器为探测主机保留固定地址（默认 DHCPREQUEST）或对子网 authoritative（DHCPINFORM）；`ntpq` 要求目标允许 NTP mode 6，`chronyc` 要求目标 `cmdallow` 放行本机 ｜ 占位符：`<TARGET_IP>`、`<CLIENT_IP>`、`<CLIENT_MAC>`、`<SEC>`、`<GATEWAY_IP>` ｜ 证据状态：文档核对

## DHCP 服务端存活探测（dhcping）

`sudo dhcping -c <CLIENT_IP> -s <TARGET_IP> -h <CLIENT_MAC>`
条件：探测主机拥有 `<CLIENT_IP>`，且 DHCP 服务器已为 `<CLIENT_MAC>` 配置 `host`/`fixed-address` 时使用；默认发送 DHCPREQUEST。
作用：从 68/udp 向 `<TARGET_IP>` 的 67/udp 单播 DHCPREQUEST，等待服务器把应答发到 `<CLIENT_IP>`；成功打印 `Got answer from: <server>` 并补发 DHCPRELEASE，退出 0；超时向 stderr 打印 `no answer` 并退出 1。Kali 包的二进制权限为 0755、未设 setuid，因此必须用 root/sudo。
`sudo dhcping -i -c <CLIENT_IP> -s <TARGET_IP> -h <CLIENT_MAC>`
条件：只需确认服务器在子网上存活，且该子网配置了 authoritative 时使用；`-i`（DHCPINFORM）与 `-r`（DHCPREQUEST）互斥。
作用：改发 DHCPINFORM，不申请地址也不写租约；服务器日志出现 `DHCPINFORM from ...` 即表示可达。若返回 `not authoritative for subnet`，说明子网缺少 authoritative 配置，应改回默认 DHCPREQUEST。
`sudo dhcping -v -t <SEC> -c <CLIENT_IP> -s <TARGET_IP> -h <CLIENT_MAC>`
条件：需要查看收发步骤或目标响应较慢时使用。
作用：`-v` 打印 setup/request/read/release 等步骤；`-t` 设置等待秒数，源码默认值为 3（man 的 SYNOPSIS 虽列出 `-t`，但代码并不强制要求）；`-q` 会同时抑制 `Got answer from` 与 `no answer`，此时只能靠退出码判断。
`sudo dhcping -V -c <CLIENT_IP> -s <TARGET_IP> -h <CLIENT_MAC>`
条件：需要核对报文头与选项、排查为何无应答时使用。
作用：`-V` 打印完整十六进制与字段解码；man 建议改用 `dhcpdump`。`-g <GATEWAY_IP>` 在 man 中注明当前 broken，跨网段/中继场景不要依赖它。

## NTP 单次查询与 shim 行为（ntpdate/ntpdig）

`ntpdate -q <TARGET_IP>`
条件：只测一次偏移、不修改本机时钟时使用；`-q` 不需要 root。
作用：Kali 的 `/usr/sbin/ntpdate` 是约 3.5 KB 的 shell shim，`-q` 只清除 shim 的设时标志，实际转成 `ntpdig -t 1 <TARGET_IP>`（ntpdig 默认只查询，未给 `-p` 时取 1 个样本），输出形如 `2026-12-31 12:00:00.123456 (+0800) -0.000007 +/- 0.084075 <host> <ip> s2 no-leap`；其中 offset 为本地时钟减正确时间，正值表示本机超前，`+/-` 后为同步距离。
`ntpdate -d <TARGET_IP>`
条件：需要查看请求/响应细节时使用；`-d` 隐含 `-q`。
作用：shim 把 `-d` 传给 ntpdig，打印调试信息且不调整时钟；经典 ntpdate 的 `-d` 也是“走完流程但不设时钟并使用非特权端口”，两者语义一致。
`ntpdate -q -t <SEC> -4 <TARGET_IP>`
条件：链路较慢、需要固定 IPv4 解析或核对超时行为时使用。
作用：`-t` 覆盖 shim 默认的 `-t 1`（整数秒）；`-4` 传给 ntpdig 强制 A 记录；无响应时 ntpdig 以 1 退出，输出为空或不含 offset。
`ntpdate -n -q <TARGET_IP>`
条件：只想核对 shim 实际生成的 ntpdig 命令、不实际发包时使用。
作用：`-n` 是 shim 的未文档化调试开关，只回显 `ntpdig ...` 命令行；不要与 `ntpq -n`（数字地址）混淆。
`ntpdate -h`
条件：核对 shim 支持的选项时使用（与经典 man 页并不一致）。
作用：打印 shim 用法并以 0 退出；`-p`/`-o`/`-e` 只打印 `no longer supported` 后继续，`-u`/`-v` 被接受但无作用；`-s` 把输出管给 `logger`，管道退出码会掩盖 ntpdig 的失败。

## NTP 守护进程对等体（ntpq）

`ntpq -p <TARGET_IP>`
条件：目标运行 ntpd/ntpsec 且允许 NTP mode 6 控制查询时使用；公网时间服务器常禁用 mode 6，表现为超时。
作用：发送 mode 6 请求并输出 `tally remote refid st t when poll reach delay offset jitter`；`st=16` 表示未同步，`reach` 为八进制移位寄存器（`377` 表示最近 8 次全部可达），`offset` 是服务器相对本机的偏移（符号与 ntpdig 相反），`when` 为距上次收包的时间。
`ntpq -np <TARGET_IP>`
条件：避免反向 DNS 拖慢或需要稳定列宽时使用。
作用：`-n` 关闭地址到主机名解析，`-p` 等价于交互命令 `peers`；输出列不变，`remote` 列显示 IP。
`ntpq -c rv <TARGET_IP>`
条件：需要读取守护进程变量（stratum、offset、sys_jitter、leap、rootdelay 等）时使用。
作用：`-c` 执行单条交互命令，可重复给多个 `-c`；`rv` 输出 `associd=0 status=...` 与 `key=value` 键值对，便于按字段解析。

## chrony 跟踪与源状态（chronyc）

`chronyc -h <TARGET_IP> tracking`
条件：目标是 chronyd 且配置 `cmdallow` 允许本机查询时使用；chronyd 默认只接受 localhost 的监控命令。
作用：连接目标 323/udp，输出 `Reference ID`、`Stratum`、`System time`、`Last offset`、`RMS offset`、`Frequency`、`Skew`、`Root delay`、`Root dispersion`、`Update interval`、`Leap status`；`System time` 是 NTP 时钟与系统时钟的当前偏移，不能与 `Last offset` 混为一谈。
`chronyc -h <TARGET_IP> sources -v`
条件：需要查看每个时间源的选取状态与最近样本时使用。
作用：`M` 列 `^` 为服务器、`=` 为对等体、`#` 为本地参考钟；`S` 列 `*` 为最佳源、`+` 为参与合并、`-` 为可选未选、`x` 为 falseticker、`~` 为抖动过大、`?` 为不可选；`Reach` 为八进制，`Last sample` 方括号内为最近实测偏移。
`chronyc -h <TARGET_IP> -n sourcestats`
条件：需要看漂移率、偏移估计与样本数时使用。
作用：`-n` 禁止反向解析；`sourcestats` 输出 `NP`、`NR`、`Span`、`Frequency`、`Skew`、`Offset`、`StdDev` 等估计值，用于判断源是否稳定。chrony 不响应 ntpq 的 mode 6 查询，目标为 chronyd 时应使用本组命令。

## 预期输出与失败分支

- `dhcping` 先检查 euid，非 root 直接打印 `This program should only be ran by root or be installed as setuid root.` 并退出 1；无参数时打印用法并退出 1。命令只校验应答来源 IP，不校验 DHCP 消息类型，因此同服务器返回的 DHCPNAK 也会显示 `Got answer from` 并以 0 退出，判断租约是否成功需要另看服务器日志或租约表。
- `dhcping` 的 `-c` 同时是应答目的地址：探测主机不拥有该地址、服务器无法路由回该地址或中间防火墙阻断 68/udp 时，表现为 `no answer`。默认 DHCPREQUEST 依赖固定地址保留；没有保留时服务器可能不回或回 NAK，应改用 `-i`（需 authoritative）或先在 `dhcpd.conf` 增加 `host` 条目。
- `dhcping` 对未知选项只由 getopt 打印错误后继续，最终仍按默认值发包；`select` 出错时源码 `exit(0)`，退出码不能单独作为“探测成功”的证据。
- Kali 的 `ntpdate` 输出不是经典 ntpdate 的两行格式，而是 ntpdig 的单行格式；`-p`/`-o`/`-e` 已不支持，`-u`/`-v` 无效，`-s` 的退出码来自 `logger`。脚本头也说明它只取第一个样本，而经典 ntpdate 取 4 个样本。
- `ntpdate -q` 只证明单个服务器的单次应答；目标未同步（stratum 16）、leap 告警或同步距离过大时，offset 不能代表本机已正确同步。要判断本机时钟状态，用 `ntpq -c rv` 或 `chronyc tracking` 看守护进程状态。
- `ntpq` 超时通常说明目标未运行 ntpd/ntpsec、禁用了 mode 6、或有防火墙；chronyd 不实现 mode 6，对 chrony 目标使用 `ntpq -p` 会超时，应改用 `chronyc`。
- `chronyc` 远程查询被拒时返回 `Not authorised` 或超时，检查目标 `chrony.conf` 的 `cmdallow` 与 323/udp 访问控制；修改类命令只能经本地 Unix socket，不能远程执行。

## 对应检测观测

- DHCP 侧：服务器日志出现 `DHCPREQUEST for <CLIENT_IP> from <CLIENT_MAC>`、`DHCPACK on <CLIENT_IP> to <CLIENT_MAC>` 与 `DHCPRELEASE of <CLIENT_IP> ... (found)` 三连，或 `DHCPINFORM from ...`；Zeek `dhcp.log` 的 `msg_types`、`mac`、`client_addr`、`server_addr`、`requested_addr`、`assigned_addr` 可还原同一交换，见 [Zeek dhcp.log 说明](../../网络检测工程/Zeek官方手册/阅读/logs/dhcp.md)。
- NTP 侧：`ntpdate -q` 产生 mode 3 请求与 mode 4 应答各一条；`ntpq -p` 产生 mode 6 控制报文（与正常时间同步流量明显不同）；`chronyc` 走 323/udp，不产生 NTP mode 6。Zeek `ntp.log` 的 `mode`、`stratum`、`poll`、`ref_id`、`root_delay` 等字段可区分，见 [Zeek ntp.log 说明](../../网络检测工程/Zeek官方手册/阅读/logs/ntp.md)。
- 主机侧：`sudo dhcping`、`ntpdate`、`ntpq`、`chronyc` 的进程命令行与父进程；Linux auditd `execve`、Sysmon for Linux 或 EDR 进程遥测可记录；dhcping 需要 root，权限提升事件应与授权任务单对应。
- 频率与目标：同一来源在短时间内对多个 DHCP 服务器发 REQUEST/INFORM，或对多个 NTP 服务器做单次查询/对等体轮询，可能是资产发现或时间源探测；共享出口 IP 下需结合时间窗与授权范围判断。
- ATT&CK：系统时间发现对应 T1124（System Time Discovery）；DHCP/NTP 服务发现对应 T1046（Network Service Discovery）。检测规则与日志字段映射见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)，DHCP 机制与 Option 82 背景见 [DHCP 与中继安全机制](../IPv6与基础服务/DHCP与中继安全机制.md)，时间同步专题见 [NTP 时间同步](../NTP时间同步/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`，未运行 dhcping/ntpdate/ntpq/chronyc，未向任何 DHCP 或 NTP 服务发包。
- `dhcping`：上游 1.2（Edwin Groothuis，BSD-2-Clause，<https://www.mavetju.org/download/>），Kali 包 `1.2-6`（`dhcping_1.2-6_amd64.deb`，SHA-256 `016a91af4626fd7c2d0ed1bcdcebe8ec0f42bdca74e2e52d08faf1e3d64f0fb8`；源码 `dhcping_1.2.orig.tar.gz` SHA-256 `32ef86959b0bdce4b33d4b2b216eee7148f7de7037ced81b2116210bc7d3646a`）；按包内 `dhcping.8` 与源码 `dhcping.c`（选项串 `c:g:h:iqrs:t:vV`、`maxwait=3`、root 检查、`Got answer from`/`no answer`、`select` 错误 `exit(0)`）核对；行为相关补丁只有 `char ch`→`int ch` 的无限循环修复，未改选项语义；Kali 包二进制权限 0755（非 setuid）。
- `ntpsec`：上游 tag `NTPsec_1_2_5`（提交 `42b57033`），Kali 包 `1.2.5+dfsg-1`（`ntpsec_1.2.5+dfsg-1_amd64.deb` SHA-256 `46cc278831676cdb5ac71fce4897a4520f922c387843f5c16e9c2b2cb2146368`、`ntpsec-ntpdig.deb` SHA-256 `ab2499fdbac1de3f8802022738720fa445d1164fa3018dd1f795f6a5e286a695`、`ntpsec-ntpdate_1.2.5+dfsg-1_amd64.deb` SHA-256 `cf60ad8f9622c18e0cce0b317200c95156004063840bcca7dc895665db5897f2`）；`ntpq`/`ntpdig` 行为按包内 man 页与上游 `NTPsec_1_2_5` 源码核对；`ntpdate` 为包内 `usr/sbin/ntpdate` shell shim（BSD-2-Clause），其映射表与默认 `-t 1` 逐行核对。
- `chrony`：Kali 包 `4.9-3`（`chrony_4.9-3_amd64.deb` SHA-256 `14c0f452bf811093070b3e0a6972076399dcfca2022ece1f3be0b0cc3e0ef949`），按包内 `chronyc(1)` 核对 `-h`、`-p 323`、`cmdallow`、`tracking`、`sources`、`sourcestats` 字段；chrony 项目按 GPL-2.0。
- 协议背景：RFC 2131/2132（DHCPv4）、RFC 5905（NTPv4）；Kali 包页 <https://pkg.kali.org/pkg/dhcping>、<https://pkg.kali.org/pkg/ntpsec>、<https://pkg.kali.org/pkg/chrony>；取得 2026-12-31 UTC。
- 适用条件：Kali Rolling/授权 Linux 环境；其他发行版的包版本、`ntpdate` 是否为 shim、以及 `dhcping` 是否 setuid 需按本机 `command -v`/`ls -l` 另行核对。
