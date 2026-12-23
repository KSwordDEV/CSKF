# Zigbee / IEEE 802.15.4 抓包与注入（R-RF-10）

- 服务：Zigbee / IEEE 802.15.4 网络发现、信道抓包与受控 beacon request/重放 ｜ 端口：无 IP 端口（2.4GHz IEEE 802.15.4 信道 11–26；Sub-GHz 依适配器） ｜ 动作：列出 KillerBee 适配器、按信道/PAN 抓包保存 pcap、主动发送 beacon request 发现协调器/路由器、重放捕获帧 ｜ 工具：`killerbee`（`zbid`、`zbdump`、`zbstumbler`、`zbreplay`、`zbdsniff`、`zbconvert`） ｜ 适用系统与版本：KillerBee 上游 Python 脚本（脚本含 Python 2 语法，需匹配运行时或经审查的兼容分支）；支持 APA/APIMOTE 等 IEEE 802.15.4 适配器与固件；本机未安装 ｜ 前提：仅授权频谱/自有 Zigbee 网络；适配器与天线在目标范围；`zbstumbler`/`zbreplay` 会主动发射帧，先确认信道、PAN 与测试时间窗；禁止干扰生产 OT/楼宇网络 ｜ 占位符：`<ADAPTER>`、`<CHANNEL>`、`<PAN_ID>`、`<PCAP_FILE>`、`<CSV_FILE>`、`<COUNT>`、`<DELAY_SEC>`、`<SLEEP_SEC>` ｜ 证据状态：文档核对

## 适配器与抓包

`zbid`
条件：已安装 KillerBee 并接入受支持的 IEEE 802.15.4 适配器，需要确认设备节点时使用。
作用：列出 KillerBee 识别的适配器接口与名称；没有输出/报错说明驱动、权限或硬件不匹配。
`zbdump -D`
条件：需要由 `zbdump` 自带的设备枚举确认可用适配器名称时使用。
作用：显示可用接口后退出，不启动抓包；与 `zbid` 互为核对。
`zbdump -i <ADAPTER> -c <CHANNEL> -w <PCAP_FILE>`
条件：适配器可用、已确认目标信道且只需被动抓包时使用。
作用：在指定 IEEE 802.15.4 信道监听并写入 libpcap 文件；命令会持续运行，需用 Ctrl-C 或 `-n` 限制包数。
`zbdump -i <ADAPTER> -c <CHANNEL> -P <PAN_ID> -p -n <COUNT> -w <PCAP_FILE>`
条件：已确认目标 PAN ID（十六进制）并需要只保存该 PAN 的有限帧、带 PPI 头时使用。
作用：`-P` 按 PAN 过滤，`-p` 添加 PPI 头，`-n` 限制包数后退出；`<PAN_ID>` 格式与字节序按工具帮助核对，不确定时先不加过滤抓小样本。
`zbdump -i <ADAPTER> -D`
条件：需要确认 `zbdump` 看到的接口名与 `zbid` 一致时使用。
作用：列出设备并退出；如果两工具显示不同，先核对驱动权限与固件。

## 发现与重放

`zbstumbler -i <ADAPTER> -c <CHANNEL> -w <CSV_FILE>`
条件：已获授权在指定信道主动发送 beacon request，发现协调器/路由器并保存 CSV 时使用。
作用：向广播地址发送 beacon request 并监听 beacon，CSV 表头包含 `panid,source,extpanid,stackprofile,stackversion,channel`；属于主动射频发射。
`zbstumbler -i <ADAPTER> -s <DELAY_SEC> -w <CSV_FILE>`
条件：需要跨信道自动跳频发现且已确认 2.4GHz 全部信道均在授权范围内时使用。
作用：不加 `-c` 时从 11 信道开始轮询到 26，`-s` 设置每信道等待秒数；跨多个信道会增加对授权外频谱的影响，应先确认范围。
`zbstumbler -i <ADAPTER> -c <CHANNEL> -v`
条件：需要观察发送 beacon request 与收到 beacon 的调试输出时使用。
作用：打印新网络、PANID、Ext PANID、Stack Profile/Version/Channel 与是否允许新关联等细节。
`zbreplay -i <ADAPTER> -c <CHANNEL> -r <PCAP_FILE> -s <SLEEP_SEC> -n <COUNT>`
条件：仅在授权隔离环境，确需重放已完成审计的少量 802.15.4 帧时使用。
作用：从 libpcap 读取非 ACK 帧按间隔注入；重放会改变网络状态/触发设备动作，必须限制 `<COUNT>` 与停止条件。
`zbreplay -D`
条件：重放前需要确认可用适配器与 `zbreplay` 识别结果时使用。
作用：列出可用设备后退出；不发射任何帧。

## 预期输出与失败分支

KillerBee 上游工具以 Python 2 语法编写（例如 `print >>sys.stderr`、`except Exception, e`），在 Python 3 环境直接运行可能语法失败；卡片使用上游脚本参数，实际部署应选择受支持的 Python 2 运行环境或经过审查的兼容移植，并先在隔离设备确认硬件固件。`zbdump` 默认保存 IEEE 802.15.4 帧且不主动发射；`zbstumbler` 发送 beacon request、`zbreplay` 重放帧属于主动操作，可能让协调器/路由器响应、触发入网事件或影响现场设备。Zigbee 使用信道 11–26（2.4GHz），PAN ID 与扩展 PAN ID 不是同一字段；CSV 中的 `panid`/`source` 为十六进制格式，`stackprofile`/`stackversion` 可能显示 Unknown，应按原始值记录而不是猜测设备型号。

- `Interface Error`/`No such file or directory`/`Permission denied`：适配器未接入、驱动未加载、设备节点权限不足或 KillerBee 不支持该硬件；用 `zbid`/`zbdump -D` 核对。
- `ERROR: Must specify a channel.`：`zbdump`/`zbreplay` 未传 `-c`/`-f`；补上目标信道，并在抓包前确认该信道在授权范围。
- `ERROR: Must specify a savefile with -w (libpcap) or -W (Daintree SNA)`：`zbdump` 缺少输出文件参数；添加 `-w <PCAP_FILE>`。
- `ERROR: Must specify a valid IEEE 802.15.4 channel for the selected device.`：信道超出适配器/固件支持范围或 Sub-GHz page 错误；核对 `-s` 子频段页与硬件手册。
- 抓包为空或只有噪声：信道与目标网络不匹配、距离过远、适配器天线不匹配或 PAN 过滤错误；先不加 `-P` 短时抓取再核对 beacon。
- `zbstumbler` 没有任何 New Network：目标未在上述信道、beacon 被丢弃、PAN/信道范围错误或主动请求被网络防护丢弃；停止重复发送，核对现场授权与网络状态。
- Python 语法错误（`SyntaxError: invalid syntax` 指向 print/except）：当前解释器为 Python 3 而脚本为 Python 2 语法；切换到匹配环境，不要直接改系统脚本。
- 重放/请求后现场设备异常：立即停止 `zbstumbler`/`zbreplay`，断开适配器并记录时间窗与信道；不要在未隔离的 OT 网络继续试验。

## 对应检测观测

- Zigbee 协调器/网关日志：网络发现、Associate/Rejoin、Beacon 响应、PAN 冲突与设备掉线；主动 beacon request 会增加短时间管理帧。
- WIDS/频谱：2.4GHz 频谱仪或 802.15.4 嗅探器可观察到指定信道上的 beacon request/重放帧、发射强度与源/目的 PAN；没有对应硬件时不要用主机日志声称已验证射频发射。
- OT/楼宇系统：设备行为异常、网关告警与现场操作日志；测试时与授权方约定最小信道/时间窗。
- 端点审计：USB 适配器热插拔、`zbid`/`zbdump`/`zbstumbler`/`zbreplay` 进程与 pcap/CSV 文件创建；驱动 `dmesg` 日志。
- 数据保护：pcap/CSV 可能含 PAN、设备地址、网络密钥/应用负载；按授权要求脱敏保存，不写入仓库。

## 来源与许可

- 本机工具核对：未安装 KillerBee，本卡依据上游仓库 `tools/zbdump`、`tools/zbstumbler`、`tools/zbreplay` 脚本参数与帮助文本（2026-12-23 获取）；本地仅有系统软件包与帮助。
- 来源文档：River Loop Security KillerBee 项目脚本与 README、IEEE 802.15.4 信道/PAN 公开规范。
- 许可：KillerBee 按其上游仓库许可；本卡文字与组织采用 MIT。仅用于授权频谱、自有 Zigbee 网络与隔离靶场。
