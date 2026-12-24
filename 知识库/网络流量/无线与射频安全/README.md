# 无线与射频安全

本目录整理授权射频测试、短距无线与工业现场总线的操作命令卡。所有命令只用于自有设备、隔离靶场或书面授权的频谱与网络；卡片记录本机可核对的工具版本、帮助输出、失败分支与检测观测，未接入硬件的项目在证据状态中标注为文档核对。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)
- [机制长文/](机制长文/README.md)
- [案例与复现边界/](案例与复现边界/README.md)

<!-- kb-navigation:end -->

## 范围与边界

- 无线局域网：接口与监听模式、`airodump-ng` 发现、`aireplay-ng` 注入验证、WPA/WPA2 离线测试、WPS、Wifite 与客户端测试。
- 蓝牙与低功耗蓝牙：`bluetoothctl`/`btmgmt` 扫描、BLE 与 GATT 枚举、文档核对的 `btlejack` 入口。
- IEEE 802.15.4 与 RFID/NFC：KillerBee 抓包与 beacon request、Proxmark3 高频/低频命令树、`mfoc`/`mfcuk` 与 `nfcpy` 读取边界。
- SDR 与车载总线：`rtl_sdr` 录制、GQRX/GNU Radio 频率与配置入口、`can-utils` 在虚拟 `vcan` 上的收发与回放。
- 检测观测：把 AP/控制器日志、WIDS/WIPS、端点审计、频谱与总线遥测映射到具体测试时间窗和帧/设备行为。

## 读卡方式

1. 先读 [无线命令卡索引](命令卡/无线命令卡/README.md)，按目标类型选择卡片，核对卡头的适用系统、工具版本、前提与证据状态。
2. 每张卡的命令单元连续三行：第一行为可直接替换占位符的命令，第二行说明执行条件，第三行说明作用与副作用。
3. 断开管理面、改信道、注入帧、写卡或操作总线前，确认授权窗口、回滚方式与对生产设备的影响；测试结束恢复接口、清理捕获文件并保护含 MAC、SSID、密钥或卡片数据的输出。
4. 离线捕获、卡片转储与 CAN 日志可能含个人信息或认证材料，应按 [数据契约](../../../项目文档/数据契约.md) 最小化保留与脱敏。

## 相关导航

- [专网被动监测与离线回放命令卡](命令卡/无线命令卡/专网被动监测.md)（R-DEEP-050，TETRA/DMR/P25）
- [专网与定位](../专网与定位/README.md)（TETRA/DMR/P25 机制长文、UWB 定位安全、GNU Radio 流图代码卡）
- [网络流量总览](../README.md)
- [IoT 与 OT 安全](../IoT与OT安全/README.md)
- [Sigma 规则](../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../检测响应/Suricata流量检测/README.md)
- [RED-HANDOFF](../../../RED-HANDOFF.md)

## 来源与许可

- 本地 WSL Kali 环境核对：`iw` 6.17、`aircrack-ng` 1.7（`airmon-ng`、`airodump-ng`、`aireplay-ng`）、`hcxdumptool`/`hcxpcapngtool` 7.1.2、`wash`/`reaver` 1.6.6、`bully` 1.4、`wifite2` 2.8.1、BlueZ 5.87（`bluetoothctl`、`btmgmt`、`gatttool`）、`proxmark3` 离线命令树、`rtl_sdr`、`gqrx` 2.17.7、`can-utils` 2023.03、`mfoc` 0.10.7、`mfcuk` 0.3.8。
- Windows 本机核对：无无线 PHY、蓝牙适配器、Proxmark3 与 SDR 硬件的失败分支；未连接任何未授权射频目标。
- 来源文档：aircrack-ng 文档、hcxdumptool/hcxtools 帮助、Wifite2 帮助、BlueZ 与 GATT 文档、KillerBee 上游脚本、Proxmark3 命令树与 MIFARE/ISO14443 文档、RTL-SDR 与 GQRX 帮助、Linux CAN/`can-utils` 文档、Wireshark/tshark 显示过滤与 WIDS/WIPS 公开资料。
- 许可：各工具按其上游仓库许可（aircrack-ng 为 GPL-2.0；其余以项目仓库许可为准）；本目录文字与组织为原创，采用 MIT。命令与输出仅用于授权测试与防御验证。
