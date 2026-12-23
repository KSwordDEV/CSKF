# BLE 与 GATT 分析（R-RF-09）

- 服务：Bluetooth Low Energy 广播/连接、GATT 服务枚举与授权读写 ｜ 端口：无 IP 端口（BLE 广播与 ATT/GATT over L2CAP） ｜ 动作：BLE 扫描与信息查询、连接/断开、Primary Service/Characteristic 枚举、Handle 读取与授权写入 ｜ 工具：`bluetoothctl`（BlueZ 5.87）、`gatttool`（BlueZ 5.87，已弃用但可用）、`btlejack`（文档核对） ｜ 适用系统与版本：Linux + BlueZ 5.87；本地 WSL2 无蓝牙/SDR 嗅探适配器；`gatttool --help` 与 `bluetoothctl` 帮助已核对 ｜ 前提：仅限授权自有 BLE 外设；GATT 写操作可能改变设备状态或写入持久配置，先读后写并确认可回滚；`btlejack` 需 micro:bit 等受支持嗅探硬件，禁止未授权 jam/hijack ｜ 占位符：`<TIMEOUT_SEC>`、`<DEVICE_MAC>`、`<ADAPTER>`、`<ADDR_TYPE>`、`<HANDLE>`、`<HEX_VALUE>`、`<UUID>` ｜ 证据状态：文档核对

## BLE 扫描与连接

`bluetoothctl --timeout <TIMEOUT_SEC> scan le`
条件：授权适配器可用且只需要发现 BLE 广播设备时使用。
作用：启动 LE 扫描；配合 `--timeout` 限时结束后再用 `devices` 查看结果，避免长期收集无关广播。
`bluetoothctl --timeout <TIMEOUT_SEC> devices`
条件：LE 扫描结束，需要列出当前缓存中的设备地址与名称时使用。
作用：输出设备地址和广播名称；BLE 地址可能为随机地址，需要在 `info` 中核对地址类型与 UUID。
`bluetoothctl --timeout <TIMEOUT_SEC> info <DEVICE_MAC>`
条件：已从设备列表获得目标地址，需要查看 RSSI、Paired、Trusted、Connected 和 UUID 时使用。
作用：读取目标 BLE 设备属性；如果目标已更换随机地址，旧地址会显示不可用。
`bluetoothctl --timeout <TIMEOUT_SEC> connect <DEVICE_MAC>`
条件：仅连接自有/授权 BLE 外设且目标正在广播时使用。
作用：发起连接；未配对、地址类型不匹配或设备已连接其他主机时会失败，先核对广播与配对状态。
`bluetoothctl --timeout <TIMEOUT_SEC> disconnect <DEVICE_MAC>`
条件：测试完成或需要释放连接以便重新枚举 GATT 时使用。
作用：断开指定设备；完成后核对 `info` 的 Connected 状态，避免残留连接占用外设。

## gatttool 服务与特征枚举

`gatttool -i <ADAPTER> -b <DEVICE_MAC> -t <ADDR_TYPE> --primary`
条件：已确认 BLE 适配器与目标地址/地址类型（`public` 或 `random`），需要列出 Primary Service 时使用。
作用：连接并输出 Primary Service 的 Handle 范围与 UUID；地址类型错误时通常连接失败或超时。
`gatttool -i <ADAPTER> -b <DEVICE_MAC> -t <ADDR_TYPE> --characteristics`
条件：已获取服务范围，需要查看 Characteristic 的 Handle、属性与 UUID 时使用。
作用：输出 Characteristic 声明；据此确定后续 `--char-read`/`--char-write-req` 使用的 Handle。
`gatttool -i <ADAPTER> -b <DEVICE_MAC> -t <ADDR_TYPE> --char-read -a <HANDLE>`
条件：已枚举 Handle 并需要读取当前 Characteristic 值时使用。
作用：发送 GATT Read 请求并以十六进制显示值；需要认证/加密的特征会返回权限或认证错误。
`gatttool -i <ADAPTER> -b <DEVICE_MAC> -t <ADDR_TYPE> --char-write-req -a <HANDLE> -n <HEX_VALUE>`
条件：仅对授权设备、已确认属性可写且已备份原始值时才使用。
作用：发送带响应的 GATT Write Request；写入可能改动配置、触发配对或使设备不可逆变化，执行前确认值含义。
`gatttool -i <ADAPTER> -b <DEVICE_MAC> -t <ADDR_TYPE> -I`
条件：需要进入交互模式并连续执行多个 GATT 命令时使用。
作用：打开 gatttool 交互提示符；随后在会话内执行连接、枚举、读写与退出，不要同时开多个连接抢占外设。

## gatttool 交互会话命令

`connect`
条件：已在 `gatttool -i <ADAPTER> -b <DEVICE_MAC> -t <ADDR_TYPE> -I` 会话中并准备连接目标时使用。
作用：建立 BLE 连接并进入可执行 GATT 命令的状态；地址类型不匹配或设备未广播时失败。
`primary`
条件：交互会话已连接，需要列出 Primary Service UUID 与 Handle 范围时使用。
作用：显示服务列表；记录服务的 start/end handle 供后续特征枚举。
`characteristics`
条件：已经看到目标服务范围，需要列出 Characteristic 的 Handle 与属性时使用。
作用：输出每个 Characteristic 的 Handle、Properties（read/write/notify）和 UUID。
`char-read-uuid <UUID>`
条件：已连接且知道目标 Characteristic UUID，需要按 UUID 读取值时使用。
作用：发送 GATT Read；若 UUID 不唯一或不可读，返回错误或空结果，改用 Handle 方式核对。
`char-write-cmd <HANDLE> <HEX_VALUE>`
条件：仅对授权设备且已确认该 Handle 支持无响应写/已了解副作用时使用。
作用：发送 Write Command（无响应）；与 `--char-write-req` 不同，不保证写入被设备确认，避免用于关键配置写入。
`disconnect`
条件：交互会话完成读写，需要断开目标时使用。
作用：断开 BLE 连接并释放外设；若会话仍占用适配器，后续连接可能失败。
`exit`
条件：需要退出 `gatttool -I` 交互提示符时使用。
作用：结束会话并返回 shell；确认连接已断开且没有残留进程。

## btlejack 与边界

`btlejack -h`
条件：需要核对本机 btlejack 版本支持的嗅探/列表参数时使用。
作用：输出帮助；本机未安装 btlejack，具体可用参数以上游版本帮助为准。
`btlejack -l`
条件：已安装 btlejack 并连接受支持的 micro:bit 等适配器时使用。
作用：列出可用嗅探接口；没有硬件或固件不匹配时会报错。
`btlejack -s`
条件：仅限在授权隔离环境、已配置受支持嗅探硬件并获准被动嗅探 BLE 通信时使用。
作用：进入 BLE 嗅探流程；本机未验证硬件与固件，实际参数与输出以上游文档为准，禁止对未授权设备执行 jam/hijack。

## 预期输出与失败分支

BLE 设备常使用随机地址与广播地址类型（public/random），同一设备在不同时间可能呈现不同地址；只凭 `devices` 列表里的 MAC 无法稳定识别，应结合广播名称、服务 UUID、RSSI 与授权清单核对。`gatttool` 已被 BlueZ 标记为弃用，旧版本对随机地址、MTU 和某些通知/写入语义支持有限；读取结果为十六进制原始值，不能直接把一个 Handle 的值当作可写配置。写操作前先备份原值、确认属性权限（read/write/notify/indicate）和是否需要在设备端确认；有些写入会永久改变传感器校准、配对信息或锁状态。

- `No default controller available`/`Index list with 0 items`：无蓝牙适配器或未直通；先确认 `bluetoothctl list`、`btmgmt info` 与 USB 设备。
- `connect` 超时或 `Device not available`：目标未广播、已连接其他主机、随机地址变化、地址类型错误或距离过远；重新短时扫描并核对 `public`/`random`。
- `Error: Characteristic Write Request failed: Request Not Supported`/`Insufficient Authentication`：特征不支持写或需要配对/加密/授权；不要反复强写，核对设备 GATT 文档与授权。
- `char-read-uuid` 返回 `Characteristic not found`：UUID 不存在、服务未枚举或目标使用 16-bit/128-bit UUID 格式差异；先用 `primary`/`characteristics` 核对完整 UUID。
- `gatttool` 报告 `connect error: Connection refused (111)`/`Host is down`：外设拒绝连接、已连接其他中央设备或地址类型不匹配。
- `btlejack` 报设备/固件错误：未连接受支持的 micro:bit 适配器或固件版本不匹配；本机未安装硬件，不要用文档命令替代实测结论。
- 写操作后外设异常或无法回连：立即停止并尝试恢复备份值；无法恢复时标记为授权设备损坏风险并上报。

## 对应检测观测

- 目标外设：GATT 读写/通知日志、配对与绑定状态变化、连接间隔与断开事件；自有设备可通过调试日志记录 Handle 访问。
- 主机 BlueZ 与 HCI：`journalctl -u bluetooth`、`btmon`/HCI snoop 日志、`bluetoothctl` 扫描/连接/配对事件；`gatttool` 进程与命令行审计。
- 无线侧：BLE 嗅探或频谱工具可见连接/广播活动，但无硬件时不能由主机日志推断实际射频成功；禁止用被动嗅探收集无关人员设备数据。
- 端点审计：USB 蓝牙适配器插拔、`gatttool`/`btlejack` 进程、写入前后的配置备份文件；EDR 可关联时间窗。
- 数据保护：GATT 读取可能包含序列号、校准值、令牌或个人信息，按授权最小化保存，不写入仓库。

## 来源与许可

- 本机工具核对：`bluetoothctl --version/--help`（BlueZ 5.87）、`gatttool --help`（BlueZ 5.87：`-i`、`-b`、`-t`、`-I` 与 GATT 参数）；本机无蓝牙适配器（2026-12-23，WSL2）。
- 来源文档：BlueZ 5.87 `gatttool`/`bluetoothctl` 文档、btlejack 上游项目文档、Bluetooth SIG GATT/ATT 规范公开说明。
- 许可：BlueZ 为 GPL-2.0；btlejack 按其上游仓库许可；本卡文字与组织采用 MIT。仅用于授权自有 BLE 设备与隔离靶场。
