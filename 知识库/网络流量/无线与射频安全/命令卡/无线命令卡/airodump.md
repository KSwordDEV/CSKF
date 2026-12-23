# airodump-ng 发现与抓包（R-RF-02）

- 服务：Wi-Fi 802.11 发现、客户端/AP 枚举与帧捕获 ｜ 端口：无固定 IP 端口（监听接口 Radio；AP 管理面另论） ｜ 动作：扫描 AP 与客户端、按 BSSID/信道/频段过滤、输出 pcap/csv 供离线核对 ｜ 工具：`airodump-ng`（aircrack-ng 1.7）、`airmon-ng`、`tshark`（可选离线验证） ｜ 适用系统与版本：Linux 内核 + monitor 模式无线网卡；aircrack-ng 1.7 在 WSL 本机帮助已核对（无无线 PHY） ｜ 前提：仅授权频谱/自有 AP 与客户端；接口已处于监听模式且信道/频段覆盖目标；捕获文件含真实 MAC/SSID，需最小化保存和脱敏 ｜ 占位符：`<MON_IFACE>`、`<PREFIX>`、`<CAPTURE_FILE>`、`<BSSID>`、`<CHANNELS>`、`<BAND>`、`<SSID>` ｜ 证据状态：文档核对

## 扫描与过滤

`airodump-ng <MON_IFACE>`
条件：接口已进入监听模式，需要快速查看 2.4GHz 默认扫描结果时使用。
作用：输出上半屏 AP 表（BSSID、PWR、Beacons、Data、CH、ENC、ESSID）与下半屏 Station 表（客户端 MAC、PWR、Frames、Probes）；不保存捕获文件。
`airodump-ng --band <BAND> --channel <CHANNELS> --write <PREFIX> --output-format pcap,csv <MON_IFACE>`
条件：已知目标频段与信道，需要限制扫描范围并保存 pcap/csv 时使用。
作用：按 `--band`（如 `a`、`b`、`g`）和信道列表过滤并写盘；`<BAND>` 部分版本仅接受 `a`/`b`/`g` 组合，先查 `--help`。
`airodump-ng --bssid <BSSID> --channel <CHANNELS> --write <PREFIX> <MON_IFACE>`
条件：只关注授权目标的 BSSID，需要固定信道抓取该 AP 与客户端流量时使用。
作用：按 BSSID 锁定目标并写入前缀为 `<PREFIX>` 的捕获文件；不同信道时目标不可见，需确保信道值正确。
`airodump-ng --bssid <BSSID> --essid <SSID> --wps --manufacturer --write <PREFIX> <MON_IFACE>`
条件：需要核对 SSID、WPS 标志和厂商标识，且只针对授权 AP 时使用。
作用：附加 ESSID/WPS/厂商列；厂商名来自 MAC OUI 推断，不能作为设备归属的唯一证据。
`airodump-ng --bssid <BSSID> --showack --beacons <MON_IFACE>`
条件：需要查看 ACK 计数或显式显示 beacon 帧，短时观察 AP 广播行为时使用。
作用：`--showack` 增加 ACK 相关显示，`--beacons` 显示 beacon 帧；输出量会增大，长时间运行应避免。
`airodump-ng -r <CAPTURE_FILE>`
条件：已有离线捕获文件，需要在无射频设备环境复核 AP/客户端列表时使用。
作用：读取 pcap 重新显示解析结果；不会发射任何帧，适合验证捕获内容与时间窗。

## 输出文件与离线核对

`ls -lh <PREFIX>-01.cap`
条件：`airodump-ng --write` 运行后需要确认捕获文件大小与时间戳时使用。
作用：aircrack-ng 默认按 `<前缀>-01.cap` 命名输出；若改用 `--output-format` 或多次轮转，实际后缀依帮助与目录列表为准。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x0008" -c 20`
条件：需要抽查捕获中的 beacon 帧内容与 BSSID/SSID 字段时使用。
作用：离线显示前 20 个 beacon 帧；用于确认确实抓到了目标信道与 AP，而不是只看工具摘要表。
`tshark -r <CAPTURE_FILE> -q -z io,phs`
条件：需要快速核对捕获文件包含哪些 802.11 子类型、是否存在目标帧时使用。
作用：输出协议层次统计；没有目标帧时应先检查信道、频段和监听接口状态，而不是直接开始注入。
`airmon-ng stop <MON_IFACE>`
条件：授权扫描结束，需要关闭并清理监听接口时使用。
作用：停止指定监听接口；若接口名不存在会失败，先核对 `iw dev` 输出，清理后确认无线接口恢复原状态。

## 预期输出与失败分支

airodump 的上表字段中 `PWR` 为信号强度，`Beacons` 与 `#Data` 为累计帧数，`ENC`/`CIPHER`/`AUTH` 表示加密与认证类型，`ESSID` 为空可能是隐藏 SSID 或仍未收到对应帧；下表 `Probes` 显示客户端主动探测的 SSID 列表，可能暴露其他无关网络名称，只能用于授权范围内的隐私影响说明。`--bssid` 过滤后 Station 表只显示与该 AP 关联或交互的客户端；如果抓不到握手，先确认客户端是否连接、信道是否匹配、是否有 WPA3/PMF、是否落在射频覆盖边缘，再决定是否使用注入命令。WSL 与容器没有无线 PHY 时任何 `airodump-ng` 扫描都会因接口不存在/权限失败；先用 `iw dev` 确认监听接口，并确认已按授权打开监控模式。

- `airodump-ng: command not found`：未安装 aircrack-ng；在授权测试机安装后先核对版本与帮助。
- `enabling monitor mode failed`、`No such device`：监听接口名错误、PHY 不存在或未直通 USB 网卡；检查 `iw dev`、驱动与 rfkill。
- 表格为空或只有自身伪数据：信道/频段不匹配、目标距离过远、接口仍在 managed、监管域禁止该信道；先核对 `--band`/`--channel` 与 `iw phy`。
- `--write` 后没有生成文件：当前目录不可写、前缀路径不存在或工具被中断；改用可写目录并确认 `-01.cap`/`.pcapng` 后缀。
- WPA3/PMF 目标抓不到传统四次握手：SAE 握手与 802.11w 保护管理帧行为不同，需要核对目标认证模式，不能把未见 EAPOL 误判为没有客户端。
- 长时间扫描产生大量隐私数据：立即缩短时间窗、停止捕获，并按授权要求删除或脱敏含 MAC/SSID/Probe 的文件。

## 对应检测观测

- AP/控制器：客户端关联/重关联、信号与信道变化、SSID Probe 相关日志；仅被动监听通常不会产生认证失败，但会伴随客户端正常行为波动。
- WIDS/WIPS：检测到未知监听设备和异常 Probe Request；若随后配合 deauth/注入，会出现管理帧异常、客户端掉线或 PMF 告警。
- 端点审计：无线接口进入 monitor 模式、`airodump-ng` 进程与 pcap 文件创建；`dmesg` 中的接口模式切换与 USB 网卡插入。
- 网络侧：若测试机同时保留管理连接，可观察到关联中断与重连；建议把管理流量放在独立有线网卡并限制测试时间。
- 捕获文件本身是证据：核对起始/结束时间、BSSID/信道、客户端 MAC 与帧类型，不要把经验判断写成设备事实。

## 来源与许可

- 本机工具核对：`airodump-ng --help`（aircrack-ng 1.7）与本机版本输出（WSL Kali，2026-12-23；无无线 PHY 环境）；离线读取参数与输出字段来自本机帮助。
- 来源文档：aircrack-ng `airodump-ng` 文档、Wireshark 802.11 显示过滤文档、IEEE 802.11 管理帧与 WPA3/PMF 公开说明。
- 许可：aircrack-ng 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于授权频谱与自有网络测试。
