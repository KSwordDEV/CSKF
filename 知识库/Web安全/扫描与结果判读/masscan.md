# masscan 快速端口（R-SCN-08）

- 服务：端口扫描（SYN 半开扫描，快速普查） ｜ 端口：`<PORT>`、`<PORT_RANGE>`（如 1-65535 或 `53,139,389,445,8080` 列表） ｜ 动作：高速 SYN 发现开放端口并输出列表/JSON，必要时排查权限与网卡问题；补写手工网卡/路由参数与 `--echo` 核对 ｜ 工具：`masscan`、`nmap`、`ip` ｜ 适用系统与版本：masscan 1.3.x（Kali Rolling，核对 1.3.2）；Linux（需 root 或 CAP_NET_RAW） ｜ 前提：需要 root 或 `CAP_NET_RAW`；仅在授权范围内使用；默认速率很高，需显式用 `--rate` 压低；`--adapter-mac`/`--router-mac` 必须来自本机接口/网关真实值，不能猜 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PORT_RANGE>`、`<SOURCE_IP>`、`<SOURCE_MAC>`、`<ROUTER_MAC>`、`<OUT>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-689 补写）

## 基本命令与输出格式

`masscan <TARGET_IP> -p<PORT_RANGE> --rate=1000 -oL <OUT>/masscan.lst`
条件：需要把开放端口存为列表格式供后续解析/合并时使用；需 root 或 CAP_NET_RAW，速率按授权上限设。
作用：-p 指定端口范围（与值之间无空格），--rate 设每秒发包数上限，-oL 输出 `open tcp <port> <ip> <unix_ts>` 列表文件。
`masscan <TARGET_IP> -p<PORT_RANGE> --rate=1000 -oJ <OUT>/masscan.json`
条件：需要 JSON 输出供脚本处理或与时间线对齐时使用。
作用：-oJ 输出 JSON 数组，每个元素含 ip、timestamp、ports（port/proto/status）等字段。
`masscan <TARGET_IP> -p 53,139,389,445,8080 --rate=1000`
条件：只关心少量已知端口、需要再降速率时使用。
作用：-p 用逗号列端口；未指定 -oX/-oJ/-oL 时结果只打印到屏幕。速率仍以授权为准，可按需改小 `--rate`。

## 网卡、权限与失败分支

`masscan <TARGET_IP> -p 80 --rate=100`
条件：非 root 环境试跑或排查权限问题时使用（用于观察失败现象，不作为扫描手段）。
作用：非 root 时可能只打印启动横幅并以 `found=0` 结束，或直接报权限错误；`found=0` 不能当成「没有开放端口」。
`masscan <TARGET_IP> -p1-10000 --rate=10000 -e lo --wait 2`
条件：在回环/指定网卡上核对 `-e` 指定接口的行为时使用。
作用：-e 强制指定发包网卡，--wait 2 设等待时间；回环接口 lo 无 MAC 地址，会报 `failed to detect MAC address of interface: "lo"`，回环环境应改用 nmap 复核。

## 手工网卡/路由参数与 --echo（R-KALI-689 补写）

`masscan --iflist`
条件：需要查看本机接口名、索引、IP/MAC 与路由，准备手工适配器参数时使用；不发包。
作用：列出接口与地址信息，MAC/接口名以本机实际值为准；后续 `--adapter-ip/-mac` 必须与这里一致，不能凭猜测填写。

`sudo masscan -p <PORT> --rate 100 --adapter-ip <SOURCE_IP> --adapter-mac <SOURCE_MAC> --router-mac <ROUTER_MAC> --echo`
条件：自动网卡检测失败、需要先确认手工参数与速率是否被正确解析时使用；`--echo` 打印配置后停止，不实际扫描。
作用：`-p` 指定端口、`--rate 100` 显式限速、`--adapter-ip/-mac` 指定源接口、`--router-mac` 指定网关 MAC；`--echo` 输出 `adapter-ip = ...`、`adapter-mac = ...`、`router-mac = ...`、`rate = ...`，核对后再实扫。

`sudo masscan -p <PORT> --rate 100 --adapter-ip <SOURCE_IP> --adapter-mac <SOURCE_MAC> --router-mac <ROUTER_MAC> <TARGET_IP>`
条件：`--echo` 已核对通过、目标在授权范围且已有回滚/时间窗时使用；raw socket 发包，需 root。
作用：按手工适配器参数扫描 `<TARGET_IP>` 的 `<PORT>`；`--rate` 必须显式给，结果用 `-oL/-oJ/-oX` 保存，扫描前记录源 IP/MAC、网关 MAC 与 UTC 时间。

## 预期输出与失败分支

- `-oL` 文件每行 `open tcp <port> <ip> <unix_ts>`，开头可能有 `#masscan` 注释行；`-oJ` 为 JSON 数组。
- 非 root 首次运行：`[-] FAIL: permission denied`、`need to sudo or run as root`、`[-] if:<网卡>:init: failed`；另一种表现是打印 `Starting masscan ... found=0` 后正常结束，易被误读为端口关闭 → 用 `sudo masscan` 或换 rustscan/naabu，不要直接下结论。
- `-e lo`：`failed to detect MAC address of interface: "lo"`。
- 结果远少于其他工具（例如只报出 `445`，而 nmap/naabu 报出更多开放端口）→ masscan 在回环/NAT 环境表现不稳定，需用 nmap `-sT -Pn` 交叉验证，并在报告中写清两种工具的端口集合不同。
- 进度行 `waiting 0-secs ... found=N` 属正常进度输出，可重定向到 stderr 或忽略。
- 扫描在远端触发大量告警 → 降 `--rate` 并改小端口范围；记录起止 UTC 时间。
- 需要 TCP 连接态探测或服务版本 → masscan 是 SYN 扫描，不能替代 `-sV`；转 [nmap服务探测.md](nmap服务探测.md)。
- `--echo` 不需要目标地址，打印配置后直接退出；它只显示显式参数与默认值，自动探测的适配器值可能不在其中，适合核对手工 `--adapter-*` 是否生效，但不能当“已探测到正确网卡”的证据。
- `--adapter-mac`/`--router-mac` 格式按帮助示例用连字符（如 `00-11-22-33-44-55`）；MAC 必须取自本机授权接口与网关（`--iflist`、`ip link`、`ip neigh`），猜测或复制他机 MAC 会导致无回包/污染交换机表。
- `--adapter-ip` 必须是本机该接口的地址；源 IP 与接口/MAC 不一致时可能发不出包或收到 RST，先用 `--echo` 与 `ip addr` 核对。
- `--rate` 别名 `--max-rate`，masscan 默认约 100 包/秒；不要依赖默认值，按授权上限显式写，端口范围越大越要压低。
- 非 root 运行即使参数正确也会在 raw socket 初始化失败；`--echo` 可能不需要 root，但实际扫描必须 root/CAP_NET_RAW。
- `-e lo` 的 MAC 探测失败不能靠手工 `--adapter-mac` 解决；回环没有真实以太网 MAC，改用 nmap `-sT -Pn` 复核。
- 手工 MAC/源 IP 扫描可能绕过正常 ARP 行为并触发交换机/IDS 告警；只在对源地址与目标网段都有书面授权时使用。

## 对应检测观测

- 高速 SYN 扫描在 IDS 上表现为短时间内大量 SYN/无完成握手；Suricata 的 `flags:S` 阈值规则能命中。
- `-oL`/`-oJ` 输出里的 Unix 时间戳可用于与防火墙日志对齐。
- `--iflist`/`--echo` 只读本地配置，不产生扫描流量；实际扫描使用手工源 MAC/IP 时，流量源地址可能与主机真实接口不同，交换机/IDS 会记录异常源或 ARP 行为。
- `--router-mac` 错误时通常没有目标回包，但在本地网段会看到 ARP/以太网帧；不能用“无结果”直接判断端口关闭。

## 来源与许可

- masscan 1.3.x（GPL-3.0 上游）；项目自行补写，MIT 许可。
- Kali Rolling 靶场实测（核对 1.3.2）。
- R-KALI-689 补写（`文档核对`）：masscan 1.3.2（tag `1.3.2`，提交 `06902c40d1494881c17b7968ef530e1d6bbd320c`）`src/main-conf.c` 的 `--adapter-ip/-mac`、`--router-mac`、`--rate/--max-rate`、`--echo/--iflist` 帮助与 `is_singleton` 解析；未在本机运行 masscan 或手工适配器扫描。取得 2027-01-02 UTC。
