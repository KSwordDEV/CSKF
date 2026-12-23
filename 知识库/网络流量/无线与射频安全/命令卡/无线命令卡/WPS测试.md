# WPS 查询与测试（R-RF-05）

- 服务：Wi-Fi WPS（Wi-Fi Protected Setup）信息查询、PIN/Pixie-Dust 授权测试 ｜ 端口：无固定 IP 端口（monitor/injection 无线接口；AP 管理面另论） ｜ 动作：列出 WPS 状态、检查锁定、测试 PIN 与 Pixie-Dust、保存输出与核对失败分支 ｜ 工具：`wash` 1.6.6、`reaver` 1.6.6、`bully` 1.4 ｜ 适用系统与版本：Linux + 支持 monitor/注入的无线网卡；wash/reaver 1.6.6 与 bully 1.4 帮助已在 WSL Kali 核对；本机无无线 PHY ｜ 前提：仅限书面授权的自有 AP 或隔离靶场；WPS 开启且 AP 允许 WPS 注册；PIN 尝试会触发 AP 锁定/限速，先与授权方约定最大次数与恢复时间；不可对公共或生产 AP 执行 ｜ 占位符：`<MON_IFACE>`、`<CAPTURE_FILE>`、`<BSSID>`、`<SSID>`、`<CHANNEL>`、`<PIN>`、`<OUTPUT_FILE>`、`<SESSION_DIR>` ｜ 证据状态：文档核对

## 识别 WPS 状态

`wash -i <MON_IFACE>`
条件：需要被动查看附近授权范围内 AP 的 WPS 版本、锁定标志与 ESSID 时使用。
作用：默认 survey 模式扫描 WPS 信息；输出 BSSID、Channel、WPS Version、WPS Locked、ESSID 等列。
`wash -i <MON_IFACE> -5 -j`
条件：需要在 5GHz 频段并输出结构化 JSON 以核对 WPS 锁定时使用。
作用：启用 5GHz 信道并输出扩展 JSON；JSON 字段以本版本帮助为准，避免把单次扫描结果当作长期状态。
`wash -f <CAPTURE_FILE> -a`
条件：已有离线捕获，需要复核 AP WPS 信元与隐藏/非 WPS 网络时使用。
作用：从捕获文件读取 WPS 信息并显示所有 AP；不会发射帧，适合在开始 PIN 测试前确认目标是否真的开放 WPS。

## PIN 与 Pixie-Dust 测试

`reaver -i <MON_IFACE> -b <BSSID> -c <CHANNEL> -e <SSID> -vv`
条件：授权目标 WPS 开启且 AP 未锁定，准备使用 reaver 默认流程测试时使用。
作用：固定目标信道与 BSSID 运行 WPS PIN 流程；会持续发送 EAP/WPS 帧，必须限制时间并在 AP 锁定或出现异常时停止。
`reaver -i <MON_IFACE> -b <BSSID> -c <CHANNEL> -e <SSID> -K -vv`
条件：目标芯片/固件可能受 Pixie-Dust 影响，且已确认 `wash` 显示 WPS 开启并获授权时使用。
作用：启用 reaver 的 Pixie-Dust 快速路径；能否成功取决于 AP 随机数实现，失败后不要无限重试。
`reaver -i <MON_IFACE> -b <BSSID> -c <CHANNEL> -e <SSID> -p <PIN> -vv`
条件：已经通过授权渠道得到待验证的 WPS PIN，需要验证 PIN 是否匹配时使用。
作用：用指定 PIN 验证 WPS 流程；只应在自有卡/自有 AP 的验证环节使用，真实 PIN 不得写入仓库。
`reaver -i <MON_IFACE> -b <BSSID> -c <CHANNEL> -e <SSID> -g 5 -l 60 -vv`
条件：需要限制 PIN 尝试次数并在锁定后等待足够时间时使用。
作用：`-g 5` 限制最大尝试次数，`-l 60` 设置锁定等待秒数；只是减少影响，仍应在授权窗口内执行并随时可停止。
`bully -b <BSSID> -c <CHANNEL> -d -w <SESSION_DIR> <MON_IFACE>`
条件：授权 AP 已确认 WPS 开启，准备用 bully 的 Pixie-Dust/会话目录验证时使用。
作用：以 `-d` 尝试 Pixie-Dust 并将 PIN/会话文件保存到 `<SESSION_DIR>`；不同 AP 固件对时序敏感，保持信道固定并确认目录可写。
`bully -b <BSSID> -c <CHANNEL> -T <MON_IFACE>`
条件：只做无注入测试、核对 bully 参数与目标可达性时使用。
作用：`-T` 测试模式不注入数据包；可用于检查接口/目标参数，但不等同于实际 WPS 测试。
`bully -b <BSSID> -c <CHANNEL> -d -o <OUTPUT_FILE> <MON_IFACE>`
条件：需要保存 bully 测试日志以便核对 PIN 结果与错误分支时使用。
作用：将输出写入文件；日志可能包含 PIN/PSK 或目标标识，按敏感数据保护并在测试后清理。

## 预期输出与失败分支

WPS PIN 流程本质上是反复的 802.11/EAP/WPS 交互，容易被 AP 锁定、被 WIDS 标记，也会干扰同信道客户端。`wash` 中 `WPS Locked` 为 `Yes` 时不要通过 `--ignore-locks`（reaver 的 `-L`、bully 的 `-l` 等）强行绕过，除非明确是自有设备且准备恢复；多数现代 AP 默认关闭 WPS，只有明确开启且未锁定的授权目标才适合测试。`-K`/`-d` 是 Pixie-Dust 路径，对已修补固件无效，不能把 “Pixie-Dust 失败” 等同于 “WPS PIN 一定不可猜”。一旦得到 WPS PIN 或 PSK，应立即停止工具、记录结果并清理会话文件。

- `WPS locked`、`WPS transaction failed` 或大量 `NACK`：AP 启动锁定/限速或 PIN 校验策略；停止尝试，等待锁定窗口结束并核对授权最大次数。
- `Receive timeout`/`No response`：信道不匹配、距离过远、monitor 接口失效或 AP 拒绝 WPS；先核对 `iw dev`、信道和 `wash` 结果。
- `[-] WPS pin not found`：目标并非易受 Pixie-Dust 影响，或固件需要不同工具/时序；不要无限重试，改记录为防护有效并停止。
- `wash` 只显示隐藏/空 ESSID 或没有 WPS 列：目标未广播 WPS、信道不匹配、信号不足或捕获文件不包含 WPS 信元；回到授权 AP 核对配置。
- `No such device`/`Interface not found`：监听接口错误或未创建；用 `iw dev` 确认，必要时先恢复并重新建立 monitor 接口。
- `bully` 输出权限/目录错误：`<SESSION_DIR>` 不可创建或当前用户无写权限；改用可写临时目录并限制文件访问。
- 测试后客户端掉线或 AP 暂时不可用：立即停止并等待恢复；记录时间窗、最大尝试次数和锁定状态。

## 对应检测观测

- AP/无线控制器：WPS 开启状态、WPS 锁定事件、连续 EAP/WPS M1–M8 交互、客户端异常断开；`wash` 扫描本身为被动/低影响，`reaver`/`bully` 会触发明显 WPS 交换。
- WIDS/WIPS：WPS PIN 暴力、Pixie-Dust 特征、重复关联/认证失败、异常 Probe/Deauth；支持 WPS 事件告警的控制器会记录源 MAC 与目标 BSSID。
- 端点审计：`wash`/`reaver`/`bully` 进程、会话目录、输出日志、监听接口变化和 USB 无线网卡事件；`journalctl -k` 可补充驱动/接口日志。
- 网络侧：WPS 成功通常表现为 AP 下发凭据/客户端重新关联；检查是否有异常客户端在测试窗口后成功连接授权 AP。
- 缓解核对：自有 AP 应关闭 WPS 或升级固件、启用锁定与 WIDS；测试报告只记录证据与防护状态，不复述真实 PIN/PSK。

## 来源与许可

- 本机工具核对：`wash --help`（v1.6.6：`-i`、`-f`、`-c`、`-j`、`-a`、`-5`）、`reaver --help`（v1.6.6：`-i`、`-b`、`-e`、`-c`、`-p`、`-K`、`-L`、`-g`、`-l`、`-s`、`-vv`）、`bully --help`（v1.4：`-b`、`-c`、`-d`、`-T`、`-o`、`-w`、`-l` 等）（2026-12-23，WSL Kali）。
- 来源文档：wash/reaver（Tactical Network Solutions）帮助、bully 项目帮助、Wi-Fi Alliance WPS 与路由器 WPS 锁定公开资料。
- 许可：wash/reaver 按其上游仓库许可；bully 按其上游仓库许可；本卡文字与组织采用 MIT。仅用于授权自有 AP 与隔离靶场。
