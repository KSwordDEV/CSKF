# WPS 查询与测试（R-RF-05，含 R-KALI-093 补写）

- 服务：Wi-Fi WPS（Wi-Fi Protected Setup）信息查询、PIN/Pixie-Dust 授权测试与离线 PIN 复算 ｜ 端口：无固定 IP 端口（monitor/injection 无线接口；AP 管理面另论） ｜ 动作：列出 WPS 状态、检查锁定、测试 PIN 与 Pixie-Dust、用 `pixiewps` 离线复算候选 PIN、保存输出与核对失败分支 ｜ 工具：`wash` 1.6.6、`reaver` 1.6.6、`bully` 1.4、`pixiewps` 1.4.2 ｜ 适用系统与版本：Linux + 支持 monitor/注入的无线网卡；wash/reaver 1.6.6 与 bully 1.4 帮助已在 WSL Kali 核对；`pixiewps` 1.4.2 按 Kali 工具页/包信息与上游 1.4.2 手册/源码核对；本机无无线 PHY ｜ 前提：仅限书面授权的自有 AP 或隔离靶场；WPS 开启且 AP 允许 WPS 注册；PIN 尝试会触发 AP 锁定/限速，先与授权方约定最大次数与恢复时间；不可对公共或生产 AP 执行；`pixiewps` 离线阶段只在本机 CPU 计算，但参数必须来自授权抓包/工具输出，命中只给候选 PIN，仍需在授权范围验证，参数与结果按敏感材料保存 ｜ 占位符：`<MON_IFACE>`、`<CAPTURE_FILE>`、`<BSSID>`、`<SSID>`、`<CHANNEL>`、`<PIN>`、`<OUTPUT_FILE>`、`<SESSION_DIR>`、`<PKE_HEX>`、`<PKR_HEX>`、`<EHASH1_HEX>`、`<EHASH2_HEX>`、`<AUTHKEY_HEX>`、`<ENONCE_HEX>` ｜ 证据状态：文档核对（含 R-KALI-093 补写）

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
条件：目标芯片/固件可能受 Pixie-Dust 影响，已确认 `wash` 显示 WPS 开启并获授权，且 `pixiewps` 在 PATH 中时使用；`-K` 与 `-Z` 同义，先核对目标随机数实现与授权窗口。
作用：启用 reaver 的 Pixie-Dust 快速路径；采集到 M1/M2/M3 后打印 `executing pixiewps ...` 并自动调用 pixiewps：`-e` 对应 M1 的 PKE、`-r` 对应 M2 的 PKR（使用 `-S` 小 DH 时改传 `-S`）、`-s`/`-z` 对应 M3 的 E-Hash1/E-Hash2、`-a` 对应派生 AuthKey、`-n` 对应 M1 的 E-Nonce；成功输出 `[+] WPS PIN: '...'`/`[+] Pixiewps: success...`，失败输出 `[-] Pixiewps fail...`；能否成功取决于 AP 随机数实现，失败后不要无限重试。
`reaver -i <MON_IFACE> -b <BSSID> -c <CHANNEL> -e <SSID> -p <PIN> -vv`
条件：已经通过授权渠道得到待验证的 WPS PIN，需要验证 PIN 是否匹配时使用。
作用：用指定 PIN 验证 WPS 流程；只应在自有卡/自有 AP 的验证环节使用，真实 PIN 不得写入仓库。
`reaver -i <MON_IFACE> -b <BSSID> -c <CHANNEL> -e <SSID> -g 5 -l 60 -vv`
条件：需要限制 PIN 尝试次数并在锁定后等待足够时间时使用。
作用：`-g 5` 限制最大尝试次数，`-l 60` 设置锁定等待秒数；只是减少影响，仍应在授权窗口内执行并随时可停止。
`bully -b <BSSID> -c <CHANNEL> -d -w <SESSION_DIR> <MON_IFACE>`
条件：授权 AP 已确认 WPS 开启，准备用 bully 的 Pixie-Dust/会话目录验证时使用。
作用：以 `-d` 尝试 Pixie-Dust（调用 pixiewps）并将 PIN/会话文件保存到 `<SESSION_DIR>`；不同 AP 固件对时序敏感，保持信道固定并确认目录可写。
`bully -b <BSSID> -c <CHANNEL> -T <MON_IFACE>`
条件：只做无注入测试、核对 bully 参数与目标可达性时使用。
作用：`-T` 测试模式不注入数据包；可用于检查接口/目标参数，但不等同于实际 WPS 测试。
`bully -b <BSSID> -c <CHANNEL> -d -o <OUTPUT_FILE> <MON_IFACE>`
条件：需要保存 bully 测试日志以便核对 PIN 结果与错误分支时使用。
作用：将输出写入文件；日志可能包含 PIN/PSK 或目标标识，按敏感数据保护并在测试后清理。

## Pixie-Dust 离线 PIN 复算（R-KALI-093 补写）

`pixiewps` 是独立离线计算工具，`reaver -K -vv`/`bully -d` 在抓齐参数后会自动调用它；也可手工执行以下命令复算同一组参数。参数只来自授权抓包/工具输出，PKE/PKR/E-Hash/AuthKey/E-Nonce 与结果 PIN 均按敏感材料保护，不写入仓库。

`pixiewps -e <PKE_HEX> -r <PKR_HEX> -s <EHASH1_HEX> -z <EHASH2_HEX> -a <AUTHKEY_HEX> -n <ENONCE_HEX>`
条件：已从授权靶场的 M1/M2/M3 或 `reaver -K -vv` 的 `executing pixiewps ...` 行取得参数，需要在本机 CPU 上复算弱 PRNG 目标的 WPS PIN 时使用；不接触无线接口；`-n` 为 pixiewps 1.4.2 必需参数，漏给会报 `Not all required arguments have been supplied!`；只用于已验证的授权测试。
作用：`-e` PKE（M1，192 字节）、`-r` PKR（M2，192 字节，`-S` 小 DH 时省略并改用 `-S`）、`-s`/`-z` E-Hash1/E-Hash2（M3，各 32 字节）、`-a` AuthKey（32 字节）、`-n` E-Nonce（M1，16 字节）；十六进制可用连续形式或 `:`/`-`/空格分隔；默认自动尝试已知弱随机模式（`--mode 1` RT/MT/CL、`--mode 2` eCos simple、`--mode 3` RTL819x，4/5 为实验模式），命中输出 `WPS pin:` 及 8 位 PIN（空 PIN 时显示空占位标记）并返回 0，未命中输出 `WPS pin not found!` 并返回 1；没有 `-a` 时可用已弃用的 `-S` 配合 R-Nonce/BSSID 计算会话密钥，新测试优先使用显式 `-a` 与 `-n`。

## 预期输出与失败分支

WPS PIN 流程本质上是反复的 802.11/EAP/WPS 交互，容易被 AP 锁定、被 WIDS 标记，也会干扰同信道客户端。`wash` 中 `WPS Locked` 为 `Yes` 时不要通过 `--ignore-locks`（reaver 的 `-L`、bully 的 `-l` 等）强行绕过，除非明确是自有设备且准备恢复；多数现代 AP 默认关闭 WPS，只有明确开启且未锁定的授权目标才适合测试。`-K`/`-d` 是 Pixie-Dust 路径，对已修补固件无效，不能把 “Pixie-Dust 失败” 等同于 “WPS PIN 一定不可猜”。一旦得到 WPS PIN 或 PSK，应立即停止工具、记录结果并清理会话文件。

- `WPS locked`、`WPS transaction failed` 或大量 `NACK`：AP 启动锁定/限速或 PIN 校验策略；停止尝试，等待锁定窗口结束并核对授权最大次数。
- `Receive timeout`/`No response`：信道不匹配、距离过远、monitor 接口失效或 AP 拒绝 WPS；先核对 `iw dev`、信道和 `wash` 结果。
- `[-] WPS pin not found`：目标并非易受 Pixie-Dust 影响，或固件需要不同工具/时序；不要无限重试，改记录为防护有效并停止。
- `wash` 只显示隐藏/空 ESSID 或没有 WPS 列：目标未广播 WPS、信道不匹配、信号不足或捕获文件不包含 WPS 信元；回到授权 AP 核对配置。
- `No such device`/`Interface not found`：监听接口错误或未创建；用 `iw dev` 确认，必要时先恢复并重新建立 monitor 接口。
- `bully` 输出权限/目录错误：`<SESSION_DIR>` 不可创建或当前用户无写权限；改用可写临时目录并限制文件访问。
- 测试后客户端掉线或 AP 暂时不可用：立即停止并等待恢复；记录时间窗、最大尝试次数和锁定状态。
- `pixiewps` 参数错误（退出码 3）：漏 `-n` 或必要参数会报 `Not all required arguments have been supplied!`；十六进制格式/长度不符会报 `Bad enrollee public key`、`Bad registrar public key`、`Bad hash`、`Bad authentication session key` 或 `Bad enrollee nonce`（PKE/PKR 各 192 字节、E-Hash/AuthKey 各 32 字节、E-Nonce 16 字节；连续十六进制或 `:`/`-`/空格分隔）；同时给 `-S` 与 `-r` 会报 `Options --dh-small and --pkr are mutually exclusive!`，两者都不给会报 `Either --pkr or --dh-small must be specified!`。按报错修正参数，不要把真实十六进制值贴入工单或仓库。
- `pixiewps` 离线未命中：输出 `WPS pin not found!` 并返回 1（`PIN_ERROR`），只表示该组参数在已尝试的弱随机模式中未恢复 PIN，不等于在线 WPS PIN 一定强或 AP 不可测；自动模式可能提示 `The AP /might be/ vulnerable. Try again with --force or with another (newer) set of data.`；`--mode 1/2/3` 分别对应 RT/MT/CL、eCos simple、RTL819x，4/5 为实验模式；`--force` 只对 mode 3 做全范围枚举、耗时长，须在授权窗口内小范围核对并停止，不要无限运行；`-S` 小 DH 已被上游标为 deprecated，避免新测试依赖。退出码：0 找到 PIN，1 未找到，3 参数错误，2/4 为内存或未预期错误。
- `reaver -K -vv` 自动调用失败：若输出没有 `executing pixiewps ...` 或报 `Pixiewps fail`/`Pixiewps timeout`，先确认 `pixiewps` 已安装且在 PATH、目标已抓齐 M1/M2/M3 且 `-K` 生效；Realtek AP 不要使用 `-S`；出现失败或超时后停止在线尝试并记录为未命中，成功输出 `[+] WPS PIN: '...'` 或 `Pixiewps: success` 后立即停止并保护 PIN/PSK。

## 对应检测观测

- AP/无线控制器：WPS 开启状态、WPS 锁定事件、连续 EAP/WPS M1–M8 交互、客户端异常断开；`wash` 扫描本身为被动/低影响，`reaver`/`bully` 会触发明显 WPS 交换。
- WIDS/WIPS：WPS PIN 暴力、Pixie-Dust 特征、重复关联/认证失败、异常 Probe/Deauth；支持 WPS 事件告警的控制器会记录源 MAC 与目标 BSSID。
- 端点审计：`wash`/`reaver`/`bully`/`pixiewps` 进程、`reaver` 输出的 `executing pixiewps ...` 参数、`pixiewps` stdout（`WPS pin:`/`WPS pin not found!`）、会话目录、输出日志、监听接口变化和 USB 无线网卡事件；`pixiewps` 离线阶段无射频与网络流量，仅 CPU/内存及本地输出；`journalctl -k` 可补充驱动/接口日志。
- 网络侧：WPS 成功通常表现为 AP 下发凭据/客户端重新关联；检查是否有异常客户端在测试窗口后成功连接授权 AP。
- 缓解核对：自有 AP 应关闭 WPS 或升级固件、启用锁定与 WIDS；测试报告只记录证据与防护状态，不复述真实 PIN/PSK，也不复述 `pixiewps` 命令中的 PKE/PKR/E-Hash/AuthKey/E-Nonce 十六进制值。

## 来源与许可

- 本机工具核对：`wash --help`（v1.6.6：`-i`、`-f`、`-c`、`-j`、`-a`、`-5`）、`reaver --help`（v1.6.6：`-i`、`-b`、`-e`、`-c`、`-p`、`-K`、`-L`、`-g`、`-l`、`-s`、`-vv`）、`bully --help`（v1.4：`-b`、`-c`、`-d`、`-T`、`-o`、`-w`、`-l` 等）（2026-12-23，WSL Kali）。
- 来源文档：wash/reaver（Tactical Network Solutions）帮助、bully 项目帮助、Wi-Fi Alliance WPS 与路由器 WPS 锁定公开资料。
- 来源（R-KALI-093 补写）：pixiewps 1.4.2 手册与源码（`src/pixiewps.c`/`src/pixiewps.h` 的必需参数 `-e/-r/-s/-z/-a/-n`、输入长度、模式与退出码、`WPS pin:` 输出），<https://github.com/wiire-a/pixiewps>、<https://github.com/wiire-a/pixiewps/blob/master/pixiewps.1>；Kali `pixiewps` 工具页与包信息（1.4.2-5），<https://www.kali.org/tools/pixiewps/>、<https://pkg.kali.org/pkg/pixiewps>；reaver t6x 源码 `src/pixie.c`（自动拼接 `pixiewps -e/-s/-z/-a/-n/-r` 参数并处理 `-S`）、`src/wps/wps_registrar.c`、`src/wps/wps_common.c`、`src/wps/wps_attr_build.c` 与 README（PKE/PKR/E-Hash1/E-Hash2/E-Nonce/AuthKey 映射），<https://github.com/t6x/reaver-wps-fork-t6x>；Kali `reaver`/`bully` 工具页（1.6.6 / 1.4），<https://www.kali.org/tools/reaver/>、<https://www.kali.org/tools/bully/>；取得 2026-12-29；补写为文档核对，未执行 WPS 注入或离线 PIN 复算。
- 许可：wash/reaver 按其上游仓库许可；bully 按其上游仓库许可；pixiewps 为 GPL-3.0；本卡文字与组织采用 MIT。仅用于授权自有 AP 与隔离靶场。
