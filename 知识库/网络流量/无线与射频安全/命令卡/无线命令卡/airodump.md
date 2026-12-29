# airodump-ng 发现与抓包（R-RF-02，含 R-KALI-091 补写）

- 服务：Wi-Fi 802.11 发现、客户端/AP 枚举与帧捕获 ｜ 端口：无固定 IP 端口（监听接口 Radio；AP 管理面另论） ｜ 动作：扫描 AP 与客户端、按 BSSID/信道/频段过滤、5GHz 频段扫描与 WEP IV 采集、输出 pcap/csv 或 IVS 文件供离线核对 ｜ 工具：`airodump-ng`（aircrack-ng 1.7）、`airmon-ng`、`tshark`（可选离线验证） ｜ 适用系统与版本：Linux 内核 + monitor 模式无线网卡；aircrack-ng 1.7 在 WSL 本机帮助已核对（无无线 PHY），1.7 手册与源码文档核对 ｜ 前提：仅授权频谱/自有 AP 与客户端；接口已处于监听模式且信道/频段覆盖目标；`--band a` 为 5GHz 跳频且与 `--channel` 不兼容（二选一）；`--ivs` 只保存 IVS2 格式且必须与 `-w <PREFIX>` 同用、不能与 pcap 输出同用；WEP 仅限授权实验/审计目标；捕获文件含真实 MAC/SSID/IV，需最小化保存和脱敏 ｜ 占位符：`<MON_IFACE>`、`<PREFIX>`、`<CAPTURE_FILE>`、`<BSSID>`、`<CHANNELS>`、`<CHANNEL>`、`<BAND>`、`<SSID>` ｜ 证据状态：文档核对（含 R-KALI-091 补写）

## 扫描与过滤

`airodump-ng <MON_IFACE>`
条件：接口已进入监听模式，需要快速查看 2.4GHz 默认扫描结果时使用。
作用：输出上半屏 AP 表（BSSID、PWR、Beacons、Data、CH、ENC、ESSID）与下半屏 Station 表（客户端 MAC、PWR、Frames、Probes）；不保存捕获文件。
`airodump-ng --band <BAND> --write <PREFIX> --output-format pcap,csv <MON_IFACE>`
条件：已知目标频段（如 `b`/`g` 2.4GHz 或 `a` 5GHz），需要按频段跳频并保存 pcap/csv 时使用；频段与固定信道二选一，不要与 `--channel` 同用。
作用：按 `--band` 选择跳频信道集合并写盘；`<BAND>` 只接受 `a`/`b`/`g` 的组合（如 `a`、`abg`），具体 5GHz 信道见下文；`--channel` 用于指定信道列表，不能与 `--band` 同时依赖。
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

## 5GHz 扫描与 WEP IV 采集（R-KALI-091 补写）

`airodump-ng --band a -w <PREFIX> --output-format pcap,csv <MON_IFACE>`
条件：监听接口支持 5GHz 且已在授权窗口内，需要遍历 5GHz 信道并保存 pcap/csv 对照时使用；`--band a` 表示 5GHz（`b`/`g` 为 2.4GHz），实际可用信道受监管域与 `iw phy` 限制。
作用：让 `airodump-ng` 在 5GHz 信道间跳频并写入 `<PREFIX>-01.cap` 与同名 `.csv`；`--output-format pcap,csv` 只保留 pcap 与 csv，未指定 `--output-format` 时 1.7 默认还会生成 kismet/netxml 等辅助文件；不要同时加 `--channel`，官方手册明确二者不兼容。
`airodump-ng --channel <CHANNELS> -w <PREFIX> --output-format pcap,csv <MON_IFACE>`
条件：已从 `iw phy`/监管域核对目标 5GHz 信道，需要只在指定信道（逗号分隔，可用 `a-b` 范围）跳频并保存 pcap/csv 时使用；本命令替代 `--band a`，不要与其同用。
作用：`-c/--channel` 只扫描指定信道列表；aircrack-ng 1.7 源码中 `--channel` 会覆盖先给的 `--band` 设置，`--band` 在 `--channel` 之后出现则被忽略（可能提示 `Notice: Channel range already given`）；保存文件仍从 `<PREFIX>-01.cap` 起，同前缀已有文件时序号递增。
`airodump-ng --bssid <BSSID> -c <CHANNEL> --ivs -w <PREFIX> <MON_IFACE>`
条件：仅限授权的 WEP 目标或 WEP 固件实验，已知 BSSID 与其单一信道，需要只采集 IVS2 格式的 IV 数据供 aircrack-ng 离线核对时使用；WEP 已过时，不用于生产网络。
作用：`--bssid` 在帧处理前过滤到指定 AP，`-c <CHANNEL>` 固定单信道，`--ivs`（等价 `--output-format ivs`）只保存 `<PREFIX>-01.ivs` 而不写 pcap，且 `--write/-w` 必填；`--ivs` 与 pcap 输出互斥，需要完整帧证据或 `tshark` 分析时改用 pcap 模式。

## 输出文件与离线核对

`ls -lh <PREFIX>-01.cap`
条件：`airodump-ng --write` 以 pcap 格式运行后需要确认捕获文件大小与时间戳时使用。
作用：aircrack-ng 默认按 `<前缀>-01.cap` 命名输出；使用 `--output-format pcap,csv` 时同时生成同名 `.csv`，`--ivs` 则不生成 `.cap` 而生成 `.ivs`；同前缀任一已知输出后缀的 `NN` 文件已存在时序号递增，实际文件名以目录列表为准。
`ls -lh <PREFIX>-01.ivs`
条件：`airodump-ng --ivs -w <PREFIX>` 运行后需要确认 IVS 捕获文件是否创建及大小时使用。
作用：`--ivs` 写出 IVS2 格式文件，首个文件为 `<PREFIX>-01.ivs`；该格式只保存 IV/必要元数据，供 aircrack-ng 等 IVS 工具使用，不是 pcap，`tshark -r` 不能直接解析；若同前缀已有 `-01` 等已知输出文件，实际序号会递增。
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

- 预期输出：5GHz `--band a` 时 AP 表 `CH` 列出现 36 及以上 5GHz 信道；`--ivs -w` 运行期间创建非空 `<PREFIX>-01.ivs`，正常按 Ctrl-C 停止打印 `Quitting...` 并退出码 0；`--ivs` 不生成 `.cap`，`.ivs` 不能交给 `tshark`；`--band` 与 `--channel` 不应同时依赖。
- `airodump-ng: command not found`：未安装 aircrack-ng；在授权测试机安装后先核对版本与帮助。
- `enabling monitor mode failed`、`No such device`：监听接口名错误、PHY 不存在或未直通 USB 网卡；检查 `iw dev`、驱动与 rfkill。
- 表格为空或只有自身伪数据：信道/频段不匹配、目标距离过远、接口仍在 managed、监管域禁止该信道；先核对 `--band`/`--channel` 与 `iw phy`。
- `--write` 后没有生成文件：当前目录不可写、前缀路径不存在、工具被中断，或 `--ivs` 未同时给 `-w`；改用可写目录并确认 `-01.cap`/`-01.ivs` 后缀与输出格式。
- WPA3/PMF 目标抓不到传统四次握手：SAE 握手与 802.11w 保护管理帧行为不同，需要核对目标认证模式，不能把未见 EAPOL 误判为没有客户端。
- 长时间扫描产生大量隐私数据：立即缩短时间窗、停止捕获，并按授权要求删除或脱敏含 MAC/SSID/Probe 的文件。
- `--band a` 与 `--channel` 同时给出或 5GHz 无结果：aircrack-ng 1.7 手册标注 `--band` 与 `--channel` 不兼容；源码中 `--channel` 会覆盖先给的 `--band`，`--band` 在 `--channel` 后出现则被忽略（可能打印 `Notice: Channel range already given`）；按目标二选一，并用 `iw phy` 核对 5GHz 信道与监管域（DFS、`NO-IR` 或网卡不支持 5GHz 时可能无结果）。`--band` 只接受 `a`/`b`/`g` 组合，其他值报 `Error: invalid band (...)`。
- `--ivs` 未生成 `.ivs` 或报 `Invalid output format: IVS and PCAP format cannot be used together.`：`--ivs`/`--output-format ivs` 需要同时给 `-w <PREFIX>`，且不能与 pcap 输出同用；单独使用 `--ivs` 时只生成 IVS2 文件，不写 pcap/csv，不能被 `tshark` 直接读取；需要完整帧或 `tshark` 复核时改用 `--output-format pcap,csv`。输出不是 `<PREFIX>-01.ivs` 时检查同前缀是否已有其他后缀的 `-01` 等文件，序号会自动递增；`--ivs` 只保留 IV，完整帧证据仍靠 pcap。

## 对应检测观测

- AP/控制器：客户端关联/重关联、信号与信道变化、SSID Probe 相关日志；仅被动监听通常不会产生认证失败，但会伴随客户端正常行为波动。
- WIDS/WIPS：检测到未知监听设备和异常 Probe Request；若随后配合 deauth/注入，会出现管理帧异常、客户端掉线或 PMF 告警。
- 端点审计：无线接口进入 monitor 模式、`airodump-ng` 进程与 pcap/.ivs 文件创建（包括 `--ivs` 的 `.ivs` 输出）；`dmesg` 中的接口模式切换与 USB 网卡插入。
- 网络侧：若测试机同时保留管理连接，可观察到关联中断与重连；建议把管理流量放在独立有线网卡并限制测试时间。
- 捕获文件本身是证据：核对起始/结束时间、BSSID/信道、客户端 MAC 与帧类型，不要把经验判断写成设备事实；`--ivs` 文件只保留 IVS 记录，不能代替完整 802.11 pcap 作为全帧证据。

## 来源与许可

- 本机工具核对：`airodump-ng --help`（aircrack-ng 1.7）与本机版本输出（WSL Kali，2026-12-23；无无线 PHY 环境）；离线读取参数与输出字段来自本机帮助。
- 来源文档：aircrack-ng `airodump-ng` 文档、Wireshark 802.11 显示过滤文档、IEEE 802.11 管理帧与 WPA3/PMF 公开说明。
- 来源（R-KALI-091 补写）：aircrack-ng 1.7 airodump-ng 手册与源码（`manpages/airodump-ng.8.in` 的 `--band`/`--channel` 不兼容、`--ivs` 与 `--output-format`；`src/airodump-ng/airodump-ng.c` 的选项解析、`--bssid` 过滤与 `--ivs` 输出；`lib/libac/support/communications.c` 的 `prefix-NN.ext` 命名与 `--ivs` 初始化），<https://github.com/aircrack-ng/aircrack-ng/blob/1.7/manpages/airodump-ng.8.in>、<https://github.com/aircrack-ng/aircrack-ng/blob/1.7/src/airodump-ng/airodump-ng.c>、<https://github.com/aircrack-ng/aircrack-ng/blob/1.7/lib/libac/support/communications.c>；Kali `aircrack-ng` 工具页（1.7 帮助）<https://www.kali.org/tools/aircrack-ng/> 与包信息 <https://pkg.kali.org/pkg/aircrack-ng>（1:1.7+git20230807.4bf83f1a-5）；取得 2026-12-29；补写为文档核对，未执行 5GHz 扫描、抓包或 WEP IV 采集。
- 许可：`aircrack-ng` 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于授权频谱与自有网络测试。
