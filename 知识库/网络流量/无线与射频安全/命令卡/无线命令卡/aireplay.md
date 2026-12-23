# aireplay-ng 注入与握手捕获（R-RF-03）

- 服务：Wi-Fi 802.11 注入测试、解除认证与握手/重放验证 ｜ 端口：无固定 IP 端口（monitor 无线接口；目标 AP 管理面另论） ｜ 动作：注入能力自检、fakeauth、定向 deauth、ARP 重放与抓包对照 ｜ 工具：`aireplay-ng`（aircrack-ng 1.7）、`airodump-ng`、`tshark` ｜ 适用系统与版本：Linux + 支持注入的无线网卡/驱动；aircrack-ng 1.7 帮助已核对；本机 WSL2 无无线 PHY ｜ 前提：仅限书面授权的自有 AP/客户端或隔离靶场；确认射频覆盖不波及无关网络；记录测试窗口、目标 BSSID 与最大帧数；802.11w/PMF 可能拒绝伪造管理帧 ｜ 占位符：`<MON_IFACE>`、`<BSSID>`、`<CLIENT_MAC>`、`<SSID>`、`<COUNT>`、`<REASON_CODE>`、`<SOURCE_MAC>`、`<CAPTURE_FILE>` ｜ 证据状态：文档核对

## 注入能力与认证

`aireplay-ng --test <MON_IFACE>`
条件：开始任何注入前，在授权范围内测试网卡驱动是否能收发注入帧时使用。
作用：发送测试帧并尝试接收响应，输出 `Injection is working!` 或未响应提示；未通过时不要继续 deauth/重放。
`aireplay-ng --fakeauth 0 -a <BSSID> -e <SSID> <MON_IFACE>`
条件：目标 AP 开放或 WEP 场景，需要验证客户端状态机与关联能力时使用。
作用：以指定间隔尝试 fakeauth；现代 WPA/WPA2/WPA3 AP 通常不会让未认证客户端进入关联，失败不代表注入能力失效。
`aireplay-ng --test --ignore-negative-one <MON_IFACE>`
条件：驱动报告信道偏移 `-1` 但已确认接口与目标信道一致时使用。
作用：忽略负一信道检查完成注入测试；该参数可能掩盖真实信道不匹配，只在核对后使用。

## 定向解除认证与重放

`aireplay-ng --deauth <COUNT> -a <BSSID> -c <CLIENT_MAC> -e <SSID> <MON_IFACE>`
条件：仅针对授权目标和一个自有/已授权客户端，需要触发重连以验证握手捕获流程时使用。
作用：向指定客户端发送有限数量 deauth 帧；`<COUNT>` 应从最小帧数开始，广播 deauth（省略 `-c`）影响全 BSS，默认不要使用。
`aireplay-ng --deauth <COUNT> -a <BSSID> -c <CLIENT_MAC> --deauth-rc <REASON_CODE> <MON_IFACE>`
条件：需要指定 802.11 reason code 复现特定断开行为，且已确认目标支持该码时使用。
作用：使用指定 reason code 发送 deauth；常见值包括 1/7，是否被接受取决于 AP/客户端与 PMF 配置。
`aireplay-ng --arpreplay -b <BSSID> -h <SOURCE_MAC> <MON_IFACE>`
条件：仅用于授权 WEP 历史网络或教学靶场，且已抓到客户端 ARP 流量时使用。
作用：重放 ARP 帧增加 IV；WPA/WPA2/WPA3 网络不适用，误用只会产生无关注入流量。
`aireplay-ng --interactive <MON_IFACE>`
条件：仅用于 WEP 教学/授权靶场，需要按菜单选择重放或分片注入时使用。
作用：进入交互式注入菜单；在 WPA/WPA2/WPA3 环境不要使用，避免无目的注入。
`tshark -i <MON_IFACE> -Y "eapol" -c 10 -w <CAPTURE_FILE>`
条件：需要同时确认解除认证后是否捕获到 EAPOL 握手帧时使用。
作用：仅保存 EAPOL 相关帧到文件；抓不到时核对目标是否使用 WPA3/PMF、客户端是否重连或信号是否足够。

## 预期输出与失败分支

`aireplay-ng` 会产生真实的 802.11 管理或数据帧，影响不仅是本地接口：deauth 让客户端掉线并可能自动重连，ARP 重放和交互模式会持续占用空口。测试前确认目标 BSSID、信道、授权时间窗与客户端归属，设置很小的 `<COUNT>` 并实时观察客户端是否恢复；生产网络、公共热点、共享办公网络和未知客户端不应执行。握手捕获通常需要 `airodump-ng` 在目标信道同时监听；如果 deauth 已发出但 Wireshark/tshark 未看到 EAPOL，不要不断提高帧数，先排查信道、PMF、客户端图表和捕获位置。所有捕获文件包含 MAC 与握手材料，按敏感数据管理，测试后删除或脱敏。

- `Injection is not working` 或没有响应：网卡/驱动不支持注入、信道不匹配、接口被置回 managed、射频距离过远或监管域限制；换支持注入的网卡并在授权环境复测。
- `No such device`：`<MON_IFACE>` 不存在或已被删除；用 `iw dev` 确认接口并重新建立监听模式。
- AP 或客户端日志出现大量 deauth 但客户端不掉线：可能启用了 802.11w/PMF、客户端忽略伪造帧或发送信道/源地址不匹配；停止注入并核对帧字段。
- 发送后出现 `No ack`/`read failed`：空口忙、信道不匹配或驱动问题；不要以增大 `<COUNT>` 代替排查。
- fakeauth 失败：WPA/WPA2/WPA3 AP 不允许未认证 fakeauth 属正常行为；改在授权 WPA 捕获流程中确认客户端重连，而非反复 fakeauth。
- 捕获不到握手：客户端未连接、使用了不同 BSSID/信道、启用了 WPA3 SAE/PMF、或 AP 未触发四次握手；改用被动等待或受控客户端重连。
- 注入成功后 WIDS/控制器告警或客户端异常：立即停止，记录时间窗和帧数，检查是否影响授权范围外的设备。

## 对应检测观测

- AP/无线控制器：deauth/disassoc 原因码（1、7 等）、客户端离线/重连、认证失败、BSS 异常管理帧；WIDS/WIPS 可对 deauth flood、重复 reason code、源地址异常和注入特征告警。
- 客户端：无线重连、临时断网、漫游、802.11w 保护帧事件；受管终端日志中的 Wi-Fi 断开记录。
- 网络侧：如果 AP 与控制器日志可导出，按时间窗、目标 BSSID、客户端 MAC 和 reason code 做关联；不要把单个 deauth 帧等同于成功攻击。
- 端点审计：`aireplay-ng` 进程、monitor 接口、USB 无线网卡插入、抓包文件 `eapol`/pcap 创建；`dmesg` 显示接口模式切换。
- 证据留存：记录授权窗口、命令次数、抓到的帧类型和恢复时间；捕获中的 EAPOL/MAC 仅作测试证据，不上传到公开仓库。

## 来源与许可

- 本机工具核对：`aireplay-ng --help`（aircrack-ng 1.7）：`--test`、`--deauth`、`--fakeauth`、`--arpreplay`、`--interactive`、`--deauth-rc`、`-a`、`-c`、`-e`、`-b`、`-h`、`--ignore-negative-one`（2026-12-23，WSL Kali 无无线 PHY）。
- 来源文档：aircrack-ng 文档、IEEE 802.11 管理帧与 802.11w/PMF 公开资料、Wireshark EAPOL 显示过滤文档。
- 许可：aircrack-ng 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于授权隔离靶场与自有网络。
