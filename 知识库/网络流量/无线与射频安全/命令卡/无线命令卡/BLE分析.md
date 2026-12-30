# BLE 与 GATT 分析（R-RF-09，含 R-KALI-095 补写）

- 服务：Bluetooth Low Energy 广播/连接、GATT 服务枚举与授权读写 ｜ 端口：无 IP 端口（BLE 广播与 ATT/GATT over L2CAP） ｜ 动作：BLE 扫描与信息查询、连接/断开、bluetoothctl GATT 菜单枚举/选中/读取与授权写入、gatttool Primary Service/Characteristic 枚举与读写 ｜ 工具：`bluetoothctl`（BlueZ 5.87/5.88，含 GATT 子菜单）、`gatttool`（BlueZ 5.87，已弃用但可用）、`btlejack`（文档核对） ｜ 适用系统与版本：Linux + BlueZ 5.87/5.88（原 `gatttool` 条目按 5.87；GATT 菜单按 5.87/5.88 文档/源码核对）；本地 WSL2 无蓝牙/SDR 嗅探适配器，本机 `bluetoothctl` 5.72 且 `bluetoothd` 未运行；`gatttool --help` 与原 `bluetoothctl` 帮助已核对 ｜ 前提：仅限授权自有 BLE 外设；GATT 写操作或 WriteValue 可能改变设备状态或写入持久配置，先读后写、备份原值并确认可回滚；`bluetoothctl` GATT 选中状态只在当前交互进程有效；`btlejack` 需 micro:bit 等受支持嗅探硬件，禁止未授权 jam/hijack ｜ 占位符：`<TIMEOUT_SEC>`、`<DEVICE_MAC>`、`<ADAPTER>`、`<ADDR_TYPE>`、`<HANDLE>`、`<HEX_VALUE>`、`<ATTRIBUTE_PATH>`、`<UUID>` ｜ 证据状态：文档核对（含 R-KALI-095 补写）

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

## bluetoothctl GATT 菜单枚举与读写（R-KALI-095 补写）

BlueZ 5.87/5.88 的 `bluetoothctl` 提供 `gatt` 子菜单：非交互模式每次调用都是独立进程，只适合 `gatt.list-attributes`/`gatt.attribute-info` 这类单次查询；`select-attribute` 的选中状态只在当前 `bluetoothctl` 进程有效，不能拆成多条 `bluetoothctl --timeout` 调用串联。需要选择后读取/写入时进入交互会话，先确认目标已连接并成为当前设备（在会话内 `connect <DEVICE_MAC>` 成功，或目标已连接后启动交互会话），再用 `menu gatt` 或主菜单的 `gatt.` 点号前缀（如 `gatt.list-attributes`）。`select-attribute` 接受 `list-attributes` 输出中的 D-Bus 属性对象路径（或 UUID；源码不按裸 Handle 匹配）；`read`/`write` 只作用于已选中的 Characteristic/Descriptor。

`bluetoothctl --timeout <TIMEOUT_SEC> gatt.list-attributes <DEVICE_MAC>`
条件：目标 BLE 设备已在 BlueZ 对象列表中且已连接、完成 GATT 服务解析，需要非交互单次列出 Service/Characteristic/Descriptor 时使用；`<TIMEOUT_SEC>` 取小值限制等待；`local` 只列本机注册服务。
作用：等待 BlueZ 对象加载后输出 `Primary Service (Handle 0x....)`、`Secondary Service (Handle 0x....)`、`Characteristic (Handle 0x....)`、`Descriptor (Handle 0x....)` 及各自的 D-Bus 对象路径与 UUID（16-bit 标准 UUID 会附带名称）；设备未连接或服务未解析时可能为空；`--timeout` 到期退出。
`bluetoothctl`
条件：需要交互执行 `connect`/`menu gatt`/`select-attribute`/`read`/`write` 并在同一进程保留选中状态时使用；需系统 D-Bus 与 `bluetoothd` 运行且有可用控制器。
作用：进入交互提示符；`bluetoothd` 未运行时会停在 `Waiting to connect to bluetoothd...`，无可用控制器时命令报 `No default controller available`；`quit`/`exit` 退出会话。
`menu gatt`
条件：已在 `bluetoothctl` 交互会话并准备操作 GATT 属性时使用。
作用：从主菜单切换到 `gatt` 子菜单并打印 `Menu gatt:` 与命令列表；随后可直接输入 `list-attributes`/`attribute-info`/`select-attribute`/`read`/`write`，`back` 返回主菜单；主菜单也可直接使用 `gatt.list-attributes` 等点号形式；菜单不存在或拼错时报 `Unable find menu with name: ...`。
`list-attributes <DEVICE_MAC>`
条件：已在 `gatt` 子菜单，需要枚举指定设备的 GATT 服务、特征与描述符时使用；省略参数使用当前默认设备；目标应已连接且服务已解析。
作用：输出 `Primary Service`/`Secondary Service`、`Characteristic`、`Descriptor` 的 Handle、对象路径与 UUID；记录目标 Characteristic/Descriptor 的对象路径供 `select-attribute` 使用；设备不存在报 `Device <DEVICE_MAC> not available`，无默认设备且省略参数报 `Missing device address argument`。
`attribute-info <ATTRIBUTE_PATH>`
条件：需要查看属性 UUID、Service、Value 缓存、Flags、MTU、Descriptors 等信息时使用；可在交互 `gatt` 菜单中运行，也可非交互用 `bluetoothctl --timeout <TIMEOUT_SEC> gatt.attribute-info <ATTRIBUTE_PATH>` 单次查询；省略参数使用当前选中属性。
作用：输出 `Service - ...`/`Characteristic - ...`/`Descriptor - ...` 及属性列表，不发起 GATT Read；路径/UUID 找不到时输出 `Attribute <ATTRIBUTE_PATH> not available`，省略参数且未选中时输出 `Missing attribute argument`。
`select-attribute <ATTRIBUTE_PATH>`
条件：已在交互会话并连接目标（或启动时目标已连接为当前设备），需要把 Characteristic/Descriptor/Service 设为后续 `read`/`write`/`notify` 目标时使用；参数用 `list-attributes` 输出的对象路径，源码也支持完整 UUID 或 4 位短后缀（如 `2a19`，不带 `0x` 前缀；不是 `Handle 0x...` 数值）。
作用：在已加载的属性中查找并设为当前选中项，成功时提示符附加属性路径；未连接报 `No device connected`；路径未找到时不切换选中项且通常无错误行；选中状态只在当前 `bluetoothctl` 进程有效，退出即失效。
`read [offset]`
条件：已在交互会话用 `select-attribute` 选中可读的 Characteristic/Descriptor，需要读取当前值或从指定字节偏移读取（可选，默认 0）时使用。
作用：调用 ReadValue；先输出 `Attempting to read <ATTRIBUTE_PATH>`，成功后以十六进制字节和 ASCII 预览显示值（空值无 hexdump）；未选中报 `No attribute selected`，选中 Service 或偏移非法时输出 `Unable to read attribute <ATTRIBUTE_PATH>`/`Invalid offload: ...`（上游源码拼写），设备拒绝读或需要认证时报 `Failed to read: ...`。
`write "<HEX_VALUE>" [offset] [type]`
条件：已在交互会话选中授权可写且已备份原值的 Characteristic/Descriptor；`<HEX_VALUE>` 为空格分隔的字节串，每字节写 `0xNN` 或十进制 0–255，整体加引号；可选字节偏移（默认 0）与类型 `request`/`command`/`reliable`（默认 `request`）；不要写未授权设备。
作用：调用 WriteValue；先输出 `Attempting to write <ATTRIBUTE_PATH>`，成功无独立成功行（需用 `read` 回读设备侧值核对），失败输出 `Failed to write: ...`；未选中报 `No attribute selected`；源码用 `strtol(...,0)` 逐字节解析，未加 `0x` 且含 A–F 的十六进制（如手册示例中的 `6C`）会报 `Invalid value at index ...`，且解析失败后仍会进入 WriteValue 调用路径，需立即修正并回读确认。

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

BLE 设备常使用随机地址与广播地址类型（public/random），同一设备在不同时间可能呈现不同地址；只凭 `devices` 列表里的 MAC 无法稳定识别，应结合广播名称、服务 UUID、RSSI 与授权清单核对。`gatttool` 已被 BlueZ 标记为弃用，旧版本对随机地址、MTU 和某些通知/写入语义支持有限；读取结果为十六进制原始值，不能直接把一个 Handle 的值当作可写配置。写操作前先备份原值、确认属性权限（read/write/notify/indicate）和是否需要在设备端确认；有些写入会永久改变传感器校准、配对信息或锁状态。`bluetoothctl` 的 GATT 菜单同样按每个 Characteristic/Descriptor 的对象路径操作；选中状态只保存在当前交互进程，且 `write` 按源码 `strtol(...,0)` 解析字节序列（不是任意十六进制字符串），与手册示例存在差异，操作前应以 `attribute-info` 核对 Flags、MTU 与值。

- `No default controller available`/`Index list with 0 items`：无蓝牙适配器或未直通；先确认 `bluetoothctl list`、`btmgmt info` 与 USB 设备。
- `connect` 超时或 `Device not available`：目标未广播、已连接其他主机、随机地址变化、地址类型错误或距离过远；重新短时扫描并核对 `public`/`random`。
- `Error: Characteristic Write Request failed: Request Not Supported`/`Insufficient Authentication`：特征不支持写或需要配对/加密/授权；不要反复强写，核对设备 GATT 文档与授权。
- `char-read-uuid` 返回 `Characteristic not found`：UUID 不存在、服务未枚举或目标使用 16-bit/128-bit UUID 格式差异；先用 `primary`/`characteristics` 核对完整 UUID。
- `gatttool` 报告 `connect error: Connection refused (111)`/`Host is down`：外设拒绝连接、已连接其他中央设备或地址类型不匹配。
- `No device connected`/`No attribute selected`：`bluetoothctl` GATT 交互会话没有已连接目标或未执行 `select-attribute`；先确认 `connect <DEVICE_MAC>` 成功并保持同一会话，或把 `select-attribute` 放在 `read`/`write` 之前，不能拆成独立 `bluetoothctl --timeout` 调用。
- `Device <DEVICE_MAC> not available`/`Missing device address argument`/`Attribute <ATTRIBUTE_PATH> not available`/`Missing attribute argument`：设备不在 BlueZ 对象列表、控制器不可用、未连接/服务未解析，或属性路径拼错；先运行 `gatt.list-attributes`/`list-attributes` 核对对象路径，再确认 `info` 与连接状态。
- `Failed to read: ...`/`Failed to write: ...`/`Unable to read attribute ...`/`Unable to write attribute ...`：所选对象是 Service 而非 Characteristic/Descriptor、属性不接受读/写、需要配对/加密/授权、MTU 或偏移越界；先看 `attribute-info` 的 Flags/MTU，按设备 GATT 文档处理，不要反复强写。
- `Invalid value at index ...`/`Too much data`/`Invalid offload: ...`：`write` 的字节序列格式或长度错误，或 `read`/`write` 偏移不是 0–65535 的有效数字（`Invalid offload` 为上游源码拼写）；`write` 解析失败后仍可能进入 WriteValue 调用路径，遇到该提示应立即修正输入并用 `read` 回读确认，不能把本次写入当作成功。
- `Waiting to connect to bluetoothd...`/`Failed to connect to system D-Bus`：系统 D-Bus 或 `bluetoothd` 未运行、无权限或未启动蓝牙服务；交互模式会一直等待，先核对 `systemctl status bluetooth`、`rfkill` 与适配器，不要误以为已执行 GATT 命令。
- `btlejack` 报设备/固件错误：未连接受支持的 micro:bit 适配器或固件版本不匹配；本机未安装硬件，不要用文档命令替代实测结论。
- 写操作后外设异常或无法回连：立即停止并尝试恢复备份值；无法恢复时标记为授权设备损坏风险并上报。

## 对应检测观测

- 目标外设：GATT 读写/通知日志、配对与绑定状态变化、连接间隔与断开事件；自有设备可通过调试日志记录 Handle 访问。
- 主机 BlueZ 与 HCI：`journalctl -u bluetooth`、`btmon`/HCI snoop 日志、`bluetoothctl` 扫描/连接/配对事件及 GATT 子菜单的 `select-attribute`/`read`/`write` 操作（经 D-Bus 调用 BlueZ GATT 接口）；`bluetoothctl`/`gatttool` 进程与命令行审计，可结合 D-Bus/auditd 记录关联 Handle 读写时间窗。
- 无线侧：BLE 嗅探或频谱工具可见连接/广播活动，但无硬件时不能由主机日志推断实际射频成功；禁止用被动嗅探收集无关人员设备数据。
- 端点审计：USB 蓝牙适配器插拔、`gatttool`/`btlejack` 进程、写入前后的配置备份文件；EDR 可关联时间窗。
- 数据保护：GATT 读取可能包含序列号、校准值、令牌或个人信息，按授权最小化保存，不写入仓库。

## 来源与许可

- 本机工具核对（2026-12-23 原卡记录）：`bluetoothctl --version/--help`、`gatttool --help`（BlueZ 5.87：`-i`、`-b`、`-t`、`-I` 与 GATT 参数）；本机 WSL2 无蓝牙适配器。2026-12-29 复核本机 WSL2 `bluetoothctl --version` 为 5.72、`bluetoothd` 未运行（交互停在 `Waiting to connect to bluetoothd...`）。
- 来源文档：BlueZ 5.87 `gatttool`/`bluetoothctl` 文档、btlejack 上游项目文档、Bluetooth SIG GATT/ATT 规范公开说明。
- 来源（R-KALI-095 补写）：BlueZ 5.87/5.88 `doc/bluetoothctl-gatt.rst`（GATT 子菜单命令、参数与示例）、`doc/bluetoothctl.rst`（`--timeout` 非交互模式与菜单入口）、`client/main.c`（`gatt_menu` 命令表、`cmd_list_attributes`/`cmd_select_attribute`/`cmd_attribute_info`/`cmd_read`/`cmd_write` 及错误串）、`client/gatt.c`（属性列表格式、`gatt_select_attribute` 匹配、`str2bytearray` 字节解析、ReadValue/WriteValue 回调）、`src/shared/shell.c`（`menu` 与 `gatt.` 前缀子菜单调度、`--timeout` 行为），<https://github.com/bluez/bluez/tree/5.88>、<https://github.com/bluez/bluez/blob/5.88/client/gatt.c>；取得 2026-12-29；补写为文档/源码核对，未执行 GATT 读写。
- 许可：BlueZ 工具源码为 GPL-2.0-or-later（`client/main.c`/`client/gatt.c`），`src/shared/shell.c` 为 LGPL-2.1-or-later，手册为 LGPL；btlejack 按其上游仓库许可；本卡文字与组织采用 MIT。仅用于授权自有 BLE 设备与隔离靶场。
