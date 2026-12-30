# 无线命令卡

本子目录包含 R-RF-01..16 的 16 张命令卡，覆盖 Wi-Fi 监听/发现/注入/离线测试、WPS、Wifite、客户端测试、蓝牙与 BLE、Zigbee/802.15.4、RFID 高频/低频、NFC/MIFARE、SDR、CAN 总线与检测观测。仅用于自有设备、隔离靶场或书面授权的频谱测试；无硬件的条目以本机帮助和失败分支核对为依据，证据状态标为文档核对。

## 卡片索引

| 编号 | 卡片 | 主题 | 证据状态 |
| --- | --- | --- | --- |
| R-RF-01 | [无线网卡与监听](无线网卡与监听.md) | `iw`、`airmon-ng`、`rfkill`、`macchanger`、`iwconfig`、`nmcli` 接口/MAC/射频核对与监听启停恢复 | 文档核对 |
| R-RF-02 | [airodump](airodump.md) | 扫描、BSSID/信道/频段过滤、主从表、pcap 与 `--ivs` WEP IV 捕获文件 | 文档核对 |
| R-RF-03 | [aireplay](aireplay.md) | 注入测试、fakeauth/deauth、ARP 重放、WEP chopchop/分片与 `-D` AP detection 边界 | 文档核对 |
| R-RF-04 | [WPA离线测试](WPA离线测试.md) | `hcxdumptool` 采集、`hcxpcapngtool` 转换、`aircrack-ng` 主入口与 pcapng 转换、`hashcat -m 22000` | 文档核对 |
| R-RF-05 | [WPS测试](WPS测试.md) | `wash`、`reaver`、`bully`、`pixiewps` 离线 PIN 复算与 `reaver -K -vv` 参数映射 | 文档核对 |
| R-RF-06 | [wifite](wifite.md) | Wifite 参数、交互选择、被动模式与保存限制 | 文档核对 |
| R-RF-07 | [客户端测试](客户端测试.md) | 客户端列表、探测请求、低噪声解除认证与影响 | 文档核对 |
| R-RF-08 | [蓝牙扫描](蓝牙扫描.md) | `bluetoothctl`、`btmgmt`、`hcitool`/`hciconfig`/`sdptool`/`l2ping` 扫描、信息、配对与 SDP/L2CAP 核对 | 文档核对 |
| R-RF-09 | [BLE分析](BLE分析.md) | BLE 扫描、`bluetoothctl` GATT 菜单读写、`gatttool` 与 `btlejack` 边界 | 文档核对 |
| R-RF-10 | [Zigbee](Zigbee.md) | KillerBee 适配器、抓包、PAN/信道与 beacon 注入 | 文档核对 |
| R-RF-11 | [RFID高频](RFID高频.md) | Proxmark3 HF 扫描、ISO14443A 与 MIFARE 信息 | 文档核对 |
| R-RF-12 | [RFID低频](RFID低频.md) | Proxmark3 LF 扫描、HID/AWID/Indala/EM/T55xx | 文档核对 |
| R-RF-13 | [NFC与MIFARE](NFC与MIFARE.md) | libnfc/PN532 入口、`nfc-mfclassic` 读取、`nfc-poll`、`mfoc`/`mfcuk` 与写保护边界 | 文档核对 |
| R-RF-14 | [SDR接收](SDR接收.md) | `rtl_sdr` 录制、`rtl_fm` 窄带音频、`rtl_433` ISM 解码、`inspectrum`/`SoapySDRUtil` 边界 | 文档核对 |
| R-RF-15 | [CAN总线](CAN总线.md) | `can-utils`、虚拟 `vcan` 收发/回放与硬件前提 | 靶场实测 |
| R-RF-16 | [检测观测](检测观测.md) | AP/WIDS/端点/频谱/总线证据与时间窗对齐 | 文档核对 |
| R-DEEP-034 | [WPA3与PMF能力识别](WPA3与PMF能力识别.md) | `iw`/`nmcli`/`tshark` 离线识别 SAE、OWE、PMF 与 SA Query 帧（扩展 R-RF-02/04 前提） | 文档核对 |
| R-DEEP-036 | [WiFi指纹与信道观测](WiFi指纹与信道观测.md) | 被动 Beacon/Probe 能力字段、厂商标签与信道占用统计、OUI 聚合（脱敏扩展 R-RF-02） | 文档核对 |
| R-DEEP-050 | [专网被动监测](专网被动监测.md) | TETRA/DMR/P25 授权频段被动监测与离线回放（`multimon-ng`/`dsd`/`trunk-recorder`/`tetra-rx`，与 R-RF-14 并列） | 来源报告 |
| R-KALI-104 | [LEAP离线核对](LEAP离线核对.md) | `genkeys` 预计算、`asleap` 离线核对 Cisco LEAP/MS-CHAPv2 挑战响应 | 文档核对 |
| R-KALI-106 | [HackRF与USRP采集](HackRF与USRP采集.md) | `hackrf_info`/`hackrf_transfer`、`uhd_find_devices`、`SoapySDRUtil` 枚举与 IQ 录制/授权回放 | 文档核对 |

## 判读要点

- 本机 WSL2 没有无线 PHY、蓝牙控制器、Proxmark3 与 SDR 设备，因此卡片先核对工具版本、帮助、协议语法和无设备失败分支；不能把帮助输出当作实际射频收发结果。
- `vcan` 虚拟 CAN 接口已实测 `candump`/`cansend` 收发一条帧并清理接口；实体 CAN 接口、位速率与 SavvyCAN 连接仍属文档核对。
- `airodump-ng` 本身不注入；`aireplay-ng`、`hcxdumptool`、`zbstumbler` 和 `canplayer` 会发送或重放帧；`WPS` 与无线注入可能触发 AP 锁定、客户端掉线或 WIDS 告警，必须限定时长与次数。
- 捕获文件、卡片转储、BLE 设备标识与 CAN 日志可能包含 MAC、SSID、密钥或个人数据，只在授权范围内保存并脱敏；不要把真实密钥或卡数据写入仓库。
- 卡内链接相对仓库根目录外的位置一律使用相对路径；命令卡格式遵循 [数据契约](../../../../../项目文档/数据契约.md)。

## 相关导航

- [无线与射频安全总览](../../README.md)
- [网络流量总览](../../../README.md)
- [IoT 与 OT 安全](../../../IoT与OT安全/README.md)
- [Sigma 规则](../../../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [BLE分析.md](BLE分析.md)
- [CAN总线.md](CAN总线.md)
- [HackRF与USRP采集.md](HackRF与USRP采集.md)
- [LEAP离线核对.md](LEAP离线核对.md)
- [NFC与MIFARE.md](NFC与MIFARE.md)
- [RFID低频.md](RFID低频.md)
- [RFID高频.md](RFID高频.md)
- [SDR接收.md](SDR接收.md)
- [WPA3与PMF能力识别.md](WPA3与PMF能力识别.md)
- [WPA离线测试.md](WPA离线测试.md)
- [WPS测试.md](WPS测试.md)
- [WiFi指纹与信道观测.md](WiFi指纹与信道观测.md)
- [Zigbee.md](Zigbee.md)
- [aireplay.md](aireplay.md)
- [airodump.md](airodump.md)
- [wifite.md](wifite.md)
- [客户端测试.md](客户端测试.md)
- [无线网卡与监听.md](无线网卡与监听.md)
- [检测观测.md](检测观测.md)
- [蓝牙扫描.md](蓝牙扫描.md)

<!-- kb-navigation:end -->
