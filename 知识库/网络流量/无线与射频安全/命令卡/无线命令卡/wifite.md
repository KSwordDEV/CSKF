# Wifite 自动化流程（R-RF-06）

- 服务：Wi-Fi 扫描、握手/PMKID 采集与 WPS/WPA 测试流程编排 ｜ 端口：无固定 IP 端口（monitor/injection 无线接口） ｜ 动作：枚举无线目标、选择测试模式、捕获保存、限制自动攻击与恢复接口 ｜ 工具：`wifite`（wifite2 2.8.1，调用 `airodump-ng`/`aireplay-ng`/`reaver`/`bully`/`hashcat` 等） ｜ 适用系统与版本：Linux + 支持 monitor/注入的无线网卡；wifite2 2.8.1 帮助在 WSL Kali 已核对；本机无无线 PHY ｜ 前提：仅限授权目标；Wifite 默认会自动选择目标并执行 deauth/WPS 等主动操作，必须显式限制模式、时间和目标；运行前确认 `--kill` 不会阻断本机管理连接 ｜ 占位符：`<IFACE>`、`<CHANNELS>`、`<DICT_FILE>`、`<PMKID_TIMEOUT>`、`<CAPTURE_FILE>` ｜ 证据状态：文档核对

## 扫描与交互选择

`wifite --help`
条件：开始前需要确认本机 wifite2 版本支持的模式、过滤和输出参数时使用。
作用：列出全部选项；不同版本参数有差异，不能直接套用旧版教程。
`wifite -i <IFACE> --kill`
条件：已确认可以释放无线接口并允许 wifite 终止冲突网络管理进程时使用。
作用：启动扫描并清理冲突进程；默认扫描全部 2GHz 信道，随后进入交互目标选择，不指定攻击参数时由界面选择目标。
`wifite -i <IFACE> -c <CHANNELS> --wpa --wps --dict <DICT_FILE>`
条件：只关注指定信道的 WPA/WPS 目标，并已有授权字典用于离线核对时使用。
作用：限制扫描信道并筛选 WPA/WPS 目标；`--dict` 指定破解字典，仍会在界面中选择目标并触发相应测试。
`wifite -i <IFACE> --nodeauths`
条件：需要被动观察、完全不发送 deauth 的授权扫描时使用。
作用：禁用自动解除认证，只等待客户端自行产生握手/PMKID；比默认模式低影响，但可能需要更长时间。
`wifite -i <IFACE> --pmkid --pmkid-timeout <PMKID_TIMEOUT> --skip-crack`
条件：只做 PMKID 捕获验证，且不希望在测试机上进行离线破解时使用。
作用：仅尝试 PMKID 捕获并设置超时，`--skip-crack` 跳过破解；仍会主动发送相应帧，需要授权窗口。
`wifite -i <IFACE> --check <CAPTURE_FILE>`
条件：已有离线捕获文件，需要检查其中是否包含可用 WPA 握手时使用。
作用：核对 `.cap` 文件中的握手并显示相应命令；不发起无线测试。
`wifite --cracked`
条件：需要查看 wifite 历史目录中已记录的目标/破解结果时使用。
作用：打印已破解记录；可能包含真实 ESSID 与口令，按敏感数据保护，不写入仓库。

## 自动化限制与恢复

`wifite -i <IFACE> --wps-only --ignore-locks`
条件：仅限自有 AP 且明确允许测试 WPS 锁定后的重试，才使用 `--ignore-locks`。
作用：只执行 WPS PIN/Pixie-Dust 流程并忽略 AP 锁定；公共服务或未确认授权的 AP 不应使用，可能导致长时间锁定与告警。
`wifite -i <IFACE> --pmkid --skip-crack --daemon`
条件：需要在结束或放弃测试后自动把设备恢复为 managed 模式时使用。
作用：`--daemon` 让 wifite 退出后恢复网卡管理模式；仍应手动用 `iw dev` 复查，避免自动化未清理接口。
`wifite -i <IFACE> -p 10 --skip-crack`
条件：需要一个受控的自动扫描/攻击时间窗且已经逐项接受相应攻击模式时使用。
作用：`-p` 表示扫描 10 秒后对所有目标执行选定流程（pillage）；`--skip-crack` 跳过离线破解；不建议在共享或生产频谱使用。
`iw dev`
条件：wifite 退出后需要确认接口模式与残留监听接口时使用。
作用：核对网卡是否已恢复 managed，或是否仍有 `mon0`/`wlan*mon` 需要手动停止和删除。

## 预期输出与失败分支

Wifite 是流程编排器，真正的射频行为来自它调用的 airodump-ng、aireplay-ng、reaver、bully、hashcat 等子进程；因此日志、检测和故障定位都要回到对应工具。默认模式可能给客户端发送 deauth、尝试 WPS 锁定甚至执行离线破解，必须在运行前确认授权与范围。`--nodeauths` 仅禁止 deauth，不等于完全被动：不同版本仍可能产生探测或尝试握手；最保守的做法是先按卡 02 手动 `airodump-ng` 离线核对，再决定是否运行 Wifite。WSL/容器无无线 PHY 时 wifite 会因找不到接口失败；接口名应来自 `iw dev`，不要直接套用 `wlan0mon`。

- `No wireless interfaces found` 或无法启动扫描：没有无线 PHY、网卡不支持 monitor/注入或接口被占用；先执行 `iw dev` 和 `airmon-ng check`。
- `--kill` 后本机失去网络：冲突管理进程被终止；改用有线管理接口，并在测试后恢复 network-manager/wpa_supplicant。
- 扫描表格为空或目标不出现：信道范围/频段不对、目标信号不足、接口仍 managed；调整 `-c <CHANNELS>` 并核对无线 PHY 支持的信道。
- WPS 测试停住或 AP 锁定：`reaver`/`bully` 触发锁定；停止 Wifite，等待锁定恢复，记录最大尝试次数，不要反复绕过。
- 捕获不到握手：目标为 WPA3/PMF、客户端未连接、deauth 被忽略或信道不匹配；用 `--nodeauths` 和手动抓包核对，避免无限重试。
- `--dict` 或破解阶段失败：字典不存在、hashcat/aircrack 后端不可用或 `<CAPTURE_FILE>` 不含可用握手；先运行 `--check` 并核对工具路径。
- 退出后接口仍为 monitor：`--daemon` 未生效或进程异常终止；手动执行 `airmon-ng stop` 或 `iw dev <IFACE> set type managed` 并复查。

## 对应检测观测

- AP/无线控制器：客户端 deauth/重连、WPS EAP 交互与锁定、PMKID/异常关联请求；Wifite 往往表现为多个工具在同一时间窗集中活动。
- WIDS/WIPS：deauth 洪水、WPS PIN 尝试、Probe/Association 异常、同一无线源 MAC 频繁切换模式；检测规则应结合目标 BSSID 与授权窗口。
- 端点审计：`wifite` 及其子进程 `airodump-ng`/`aireplay-ng`/`reaver`/`bully`/`hashcat` 的进程树、命令行参数、`hs/` 输出目录与 pcap 文件；EDR 可关联 CPU 峰值与离线破解。
- 网络侧：测试机管理接口可能因 `--kill` 断开；检查 SSH/管理日志和交换机端口事件。
- 数据保护：Wifite 输出目录可能保存真实 ESSID、握手、PIN/PSK 与日志；测试后按授权要求脱敏、归档或删除。

## 来源与许可

- 本机工具核对：`wifite --help`（wifite2 2.8.1）：`-i`、`-c`、`-p`、`--kill`、`--nodeauths`、`--wpa`、`--wps`、`--wps-only`、`--pmkid`、`--pmkid-timeout`、`--dict`、`--skip-crack`、`--daemon`、`--check`、`--cracked` 等（2026-12-23，WSL Kali）。
- 来源文档：wifite2 帮助与项目文档、其调用的 aircrack-ng/reaver/bully/hashcat 文档。
- 许可：wifite2 按其上游仓库许可；aircrack-ng 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于授权频谱与自有网络测试。
