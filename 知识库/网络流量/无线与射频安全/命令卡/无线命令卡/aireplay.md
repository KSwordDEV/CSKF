# aireplay-ng 注入与握手捕获（R-RF-03，含 R-KALI-092 补写）

- 服务：Wi-Fi 802.11 注入测试、解除认证与握手/重放验证 ｜ 端口：无固定 IP 端口（monitor 无线接口；目标 AP 管理面另论） ｜ 动作：注入能力自检、fakeauth、定向 deauth、ARP 重放、WEP chopchop/分片 PRGA 采集与抓包对照 ｜ 工具：`aireplay-ng`（aircrack-ng 1.7）、`airodump-ng`、`tshark` ｜ 适用系统与版本：Linux + 支持注入的无线网卡/驱动；aircrack-ng 1.7 帮助已核对，1.7 手册与源码文档核对；本机 WSL2 无无线 PHY ｜ 前提：仅限书面授权的自有 AP/客户端或隔离靶场；确认射频覆盖不波及无关网络；记录测试窗口、目标 BSSID 与最大帧数；802.11w/PMF 可能拒绝伪造管理帧；`-4/-5` 仅限授权 WEP 教学/实验目标，不适用于 WPA/WPA2/WPA3，`-4` 需至少一个 WEP 数据帧、`-5` 需 AP 数据帧与源 MAC；`-D` 禁用 AP detection，只可在已确认 BSSID/信道后使用；`replay_dec-*`/`fragment-*` 输出含明文或 PRGA，按敏感材料保存 ｜ 占位符：`<MON_IFACE>`、`<BSSID>`、`<CLIENT_MAC>`、`<SSID>`、`<COUNT>`、`<REASON_CODE>`、`<SOURCE_MAC>`、`<CAPTURE_FILE>` ｜ 证据状态：文档核对（含 R-KALI-092 补写）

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

## WEP 短参、chopchop 与分片（R-KALI-092 补写）

短参对照：`--deauth <COUNT>` = `-0 <COUNT>`、`--fakeauth 0` = `-1 0`、`--interactive` = `-2`、`--arpreplay` = `-3`、`-4/--chopchop`、`-5/--fragment`、`-6/--caffe-latte`、`-7/--cfrag`、`-8/--migmode`、`-9/--test`；`-D` 是 Filter 选项（disable AP detection），不是攻击模式；`-Z` 等价 `--deauth-rc`。一次只能指定一个攻击模式，重复指定会报 `Attack mode already specified.`。

`aireplay-ng -4 -b <BSSID> -h <SOURCE_MAC> <MON_IFACE>`
条件：仅限书面授权的 WEP 教学/实验目标，监听接口已捕获至少一个 WEP 数据帧，需要用 chopchop 解密该帧时使用；`-b` 过滤目标 AP，`-h` 以已认证/已关联源 MAC 进入 authenticated 模式；省略 `-h` 会改用伪造源 MAC 的非认证/deauth 模式，两种模式对 AP 的适用性不同。
作用：`-4/--chopchop` 发送截断/修改后的 WEP 数据帧逐字节推断明文与 RC4 keystream，不恢复 WEP 密钥本身；成功后当前目录生成 `replay_dec-` 加月日-时分秒时间戳的 `.cap`（明文）与 `.xor`（keystream），打印 `Saving plaintext in ...`、`Saving keystream in ...` 与 `Completed in ...`；AP 丢弃过短帧、不响应或信道不匹配时会超时失败。
`aireplay-ng -5 -b <BSSID> -h <SOURCE_MAC> <MON_IFACE>`
条件：仅限书面授权的 WEP 教学/实验目标，监听接口能收到 AP 发出的 WEP 数据帧，需要取得 PRGA/keystream 供 `packetforge-ng` 构造帧时使用；`-h <SOURCE_MAC>` 指定源 MAC（源码要求 fragment 使用该源 MAC；未给时会以接口 MAC 继续并提示 `No source MAC (-h) specified. Using the device MAC ...`，部分驱动还要求接口 MAC 与 `-h` 一致）；`-b` 过滤目标 AP。
作用：`-5/--fragment` 尝试先取 384 字节、再取最长 1500 字节 PRGA，不恢复 WEP 密钥本身；成功后当前目录生成 `fragment-` 加月日-时分秒时间戳的 `.xor`（前 4 字节 IV + PRGA），打印 `Saving keystream in ...` 并提示可用 `packetforge-ng` 构造数据包；丢包、AP 不回 ACK、距离过远或源 MAC/驱动不匹配时会重复尝试直至失败。
`aireplay-ng -4 -D -b <BSSID> -h <SOURCE_MAC> <MON_IFACE>`
条件：已人工确认 `<MON_IFACE>` 固定在授权目标信道、`<BSSID>` 与 `<SOURCE_MAC>` 正确，但普通 `-4` 卡在等待目标 beacon/AP detection 时使用；`-D` 仅关闭 AP detection，不改变 chopchop 操作，也不替代授权确认。
作用：`-D` 把 `opt.nodetect` 置 1，使 `getnet()` 立即返回，跳过 `Waiting for beacon frame` 与 `attack_check` 的 AP/信道校验；因此必须自行确认接口信道、目标 BSSID 与授权边界；不需要绕过检测时不要加 `-D`。

## 预期输出与失败分支

`aireplay-ng` 会产生真实的 802.11 管理或数据帧，影响不仅是本地接口：deauth 让客户端掉线并可能自动重连，ARP 重放和交互模式会持续占用空口。测试前确认目标 BSSID、信道、授权时间窗与客户端归属，设置很小的 `<COUNT>` 并实时观察客户端是否恢复；生产网络、公共热点、共享办公网络和未知客户端不应执行。握手捕获通常需要 `airodump-ng` 在目标信道同时监听；如果 deauth 已发出但 Wireshark/tshark 未看到 EAPOL，不要不断提高帧数，先排查信道、PMF、客户端图表和捕获位置。所有捕获文件包含 MAC 与握手材料，按敏感数据管理，测试后删除或脱敏。

- `Injection is not working` 或没有响应：网卡/驱动不支持注入、信道不匹配、接口被置回 managed、射频距离过远或监管域限制；换支持注入的网卡并在授权环境复测。
- `No such device`：`<MON_IFACE>` 不存在或已被删除；用 `iw dev` 确认接口并重新建立监听模式。
- AP 或客户端日志出现大量 deauth 但客户端不掉线：可能启用了 802.11w/PMF、客户端忽略伪造帧或发送信道/源地址不匹配；停止注入并核对帧字段。
- 发送后出现 `No ack`/`read failed`：空口忙、信道不匹配或驱动问题；不要以增大 `<COUNT>` 代替排查。
- fakeauth 失败：WPA/WPA2/WPA3 AP 不允许未认证 fakeauth 属正常行为；改在授权 WPA 捕获流程中确认客户端重连，而非反复 fakeauth。
- 捕获不到握手：客户端未连接、使用了不同 BSSID/信道、启用了 WPA3 SAE/PMF、或 AP 未触发四次握手；改用被动等待或受控客户端重连。
- 注入成功后 WIDS/控制器告警或客户端异常：立即停止，记录时间窗和帧数，检查是否影响授权范围外的设备。
- WEP chopchop/分片预期输出：`-4` 成功打印 `Saving plaintext in replay_dec-...cap`、`Saving keystream in replay_dec-...xor` 与 `Completed in ...`；`-5` 成功打印 `Data packet found!`、ACK 计数、`Saving keystream in fragment-...xor` 并提示可用 `packetforge-ng` 构造数据包；成功保存后返回 0。两者仅针对 WEP，不能用于 WPA/WPA2/WPA3，也不会恢复 WEP 密钥；输出文件含明文/PRGA，按敏感材料保存。
- `-4/--chopchop` 失败：常见输出 `The chopchop attack appears to have failed. Possible reasons:`，后接不支持注入的芯片/驱动、距离过远或发送速率过高、目标为不兼容的 802.11g/网卡组合、接口不在正确信道、AP 不响应或认证模式不匹配等提示；按提示核对 `-b`/`-h`、信道和注入能力，可用 fakeauth `-1` 配合同一源 MAC 或按提示切换是否带 `-h`；AP 丢弃短于 42/60 字节的帧时可能无法完成，停止并记录失败，不要改用无限重试。
- `-5/--fragment` 失败：反复出现 `No answer, repeating...`、`Not enough acks, repeating...` 或 `Still nothing, trying another packet...` 时，检查 AP 是否在目标信道、监听接口能否收到 AP 数据帧、距离/丢包以及驱动是否要求接口 MAC 与 `-h` 一致；出现 `The interface MAC ... doesn't match the specified MAC (-h).` 时先按提示调整接口 MAC 或改用匹配源 MAC；没有 AP 数据帧、AP 不回 ACK 或源 MAC 不匹配时不要继续扩大注入。
- 短参与 `-D` 边界：`-0` 缺/非法次数会报 `Invalid deauthentication count or missing value. [>=0]`，`-1` 缺/非法延迟会报 `Invalid reauthentication delay or missing value. [>=0]`，重复指定攻击模式报 `Attack mode already specified.`；`-D` 只把 `opt.nodetect` 置 1 并让 `getnet()` 跳过 beacon 等待与 AP/信道校验，不会校验目标，误用可能在错误信道/错误 BSSID 上注入；必须在已确认 BSSID、信道和授权窗口后使用。

## 对应检测观测

- AP/无线控制器：deauth/disassoc 原因码（1、7 等）、客户端离线/重连、认证失败、BSS 异常管理帧；WIDS/WIPS 可对 deauth flood、重复 reason code、源地址异常和注入特征告警；WEP chopchop/fragment 会产生大量截断/分片数据帧与重复 ACK，可结合 AP 日志中的异常数据帧长度、重放节奏与源 MAC 关联。
- 客户端：无线重连、临时断网、漫游、802.11w 保护帧事件；受管终端日志中的 Wi-Fi 断开记录。
- 网络侧：如果 AP 与控制器日志可导出，按时间窗、目标 BSSID、客户端 MAC 和 reason code 做关联；不要把单个 deauth 帧等同于成功攻击。
- 端点审计：`aireplay-ng` 进程与命令行（含 `-0`..`-9` 短参、`-D`、`-h`）、monitor 接口、USB 无线网卡插入、抓包文件 `eapol`/pcap 与 WEP 产物 `replay_dec-*.cap`/`replay_dec-*.xor`/`fragment-*.xor` 创建；`dmesg` 显示接口模式切换。
- 证据留存：记录授权窗口、命令次数、抓到的帧类型和恢复时间；捕获中的 EAPOL/MAC、chopchop 明文与 fragment PRGA 文件仅作测试证据，按敏感材料限权保存，不上传到公开仓库。

## 来源与许可

- 本机工具核对：`aireplay-ng --help`（aircrack-ng 1.7）：`--test`、`--deauth`、`--fakeauth`、`--arpreplay`、`--interactive`、`--deauth-rc`、`-a`、`-c`、`-e`、`-b`、`-h`、`--ignore-negative-one`（2026-12-23，WSL Kali 无无线 PHY）。
- 来源文档：aircrack-ng 文档、IEEE 802.11 管理帧与 802.11w/PMF 公开资料、Wireshark EAPOL 显示过滤文档。
- 来源（R-KALI-092 补写）：aircrack-ng 1.7 `manpages/aireplay-ng.8.in`（`-0`..`-9`、`-D`、chopchop/fragment 说明与边界）与 `src/aireplay-ng/aireplay-ng.c`（短参/长选项映射、`do_attack_chopchop`/`do_attack_fragment`、`replay_dec-*`/`fragment-*` 命名、`-h` 模式、`opt.nodetect`），<https://github.com/aircrack-ng/aircrack-ng/blob/1.7/manpages/aireplay-ng.8.in>、<https://github.com/aircrack-ng/aircrack-ng/blob/1.7/src/aireplay-ng/aireplay-ng.c>；`lib/libac/support/communications.c`（`getnet()` 在 `nodetect` 时立即返回并跳过 beacon/AP 检测），<https://github.com/aircrack-ng/aircrack-ng/blob/1.7/lib/libac/support/communications.c>；Kali `aircrack-ng` 工具页（1.7 `aireplay-ng --help`）<https://www.kali.org/tools/aircrack-ng/> 与包信息 <https://pkg.kali.org/pkg/aircrack-ng>（Kali 1:1.7+git20230807.4bf83f1a-5）；取得 2026-12-29；补写为文档核对，未执行无线注入或 WEP chopchop/分片操作。
- 许可：aircrack-ng 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于授权隔离靶场与自有网络。
