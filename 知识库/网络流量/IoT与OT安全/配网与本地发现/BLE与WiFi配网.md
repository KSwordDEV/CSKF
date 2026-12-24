# BLE 与 Wi-Fi 配网窗口及配对事件日志检查（R-DEEP-007）

本页面向授权设备配网审计与蓝队检测工程，拆解 BLE 配对/服务授权（BlueZ 5.79 `src/agent.c`、`src/gatt-database.c`）、BLE Core Spec 5.4 Vol 3 Part C 的配对框架，以及 Wi-Fi Easy Connect（DPP）与 SoftAP 配网的窗口与事件面，给出配网窗口与配对事件日志检查卡。

证据状态：**静态摘录**（源码与规范公开页核对；第 4 节蓝队检查卡为 `文档核对`，未在真实设备执行采集）。内容来自 BlueZ 5.79 源码静态阅读与官方规范公开页核对，未在真实 BLE 设备、Wi-Fi 路由器或生产网络执行配对/配网；BLE Core Spec 5.4 与 Wi-Fi Easy Connect 规范全文未取得（官方 PDF 体积较大或需会员下载），本页只引用 BlueZ 源码原文与规范章节位置，不伪造规范条款原文。所有示例限定自有授权设备与隔离射频环境，占位符使用 `<DEVICE_ADDR>`、`<ADAPTER>`、`<SSID>`、`<PASSKEY>`、`<AGENT_PATH>`。

## 1. 范围与占位符

- 覆盖：BlueZ Agent1 配对回调与 60 秒请求超时、GATT 特征值读写与准备写入授权、广播/配网窗口、Wi-Fi Easy Connect 与 SoftAP 的日志字段与误报边界。
- 不在范围：真实第三方设备配网或强制解绑、BLE 密钥破解/重放攻击、Wi-Fi 口令猜测与中间人劫持。
- 占位符：`<DEVICE_ADDR>`、`<ADAPTER>`、`<AGENT_PATH>`、`<SSID>`、`<PASSKEY>`、`<SERVICE_UUID>`、`<WINDOW_SEC>`。
- 相关入口：扩展 R-RF-05/09，衔接 B-RF-05；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 BLE 配对框架与 BlueZ Agent 回调

BLE Core Specification 5.4 的 Vol 3 Part C（Generic Access Profile / Security Manager 相关卷章，官方发布页 [Bluetooth-Core-Spec-5.4.html](上游原文/Bluetooth-Core-Spec-5.4.html)）定义配对、绑定与密钥分发框架；本页仅按 BlueZ 5.79 可核对的实现展开，不臆写规范条款原文。

[BlueZ-5.79/src/agent.c](上游原文/BlueZ-5.79/src/agent.c) 第 40–53 行定义请求超时与回调类型：

> `#define REQUEST_TIMEOUT (60 * 1000) /* 60 seconds */`
> `#define AGENT_INTERFACE "org.bluez.Agent1"`
> `AGENT_REQUEST_PASSKEY, AGENT_REQUEST_CONFIRMATION, AGENT_REQUEST_AUTHORIZATION, AGENT_REQUEST_PINCODE, AGENT_REQUEST_AUTHORIZE_SERVICE, AGENT_REQUEST_DISPLAY_PINCODE`

同一文件第 523–535 行 `RequestPinCode`、第 618–630 行 `RequestPasskey`、第 668–716 行 `RequestConfirmation`/`agent_request_confirmation`、第 735–748 行 `RequestAuthorization`、第 375–405 行 `AuthorizeService` 均把 `REQUEST_TIMEOUT` 作为 D-Bus 应答等待上限；第 393–400 行 `g_dbus_send_message_with_reply(..., REQUEST_TIMEOUT)` 超时后由 `simple_agent_reply` 收尾。蓝队可据此把「60 秒内未确认的待配对请求」视为配网窗口中的正常超时，而非异常成功事件。

### 2.2 GATT 服务与特征值写入授权

[BlueZ-5.79/src/gatt-database.c](上游原文/BlueZ-5.79/src/gatt-database.c) 第 3221–3247 行 `chrc_read_cb` 与第 3249–3280 行 `chrc_write_cb` 从 `att_get_device(att)` 取得设备并分派读写；第 3272–3280 行对准备写入（`BT_ATT_OP_PREP_WRITE_REQ`）明确检查信任关系与授权标志：

> `if (!(chrc->props & BT_GATT_CHRC_PROP_WRITE_WITHOUT_RESP)) queue = chrc->pending_writes; else queue = NULL;`
> `if (opcode == BT_ATT_OP_PREP_WRITE_REQ) { if (!btd_device_is_trusted(device) && !chrc->prep_authorized && chrc->req_prep_authorization) ...`

也就是说，未受信任设备对要求授权准备写入的特征值执行写操作时，需要 Agent 授权；`database_add_app`（第 3497 行）负责外部 GATT 应用注册。配网类 BLE 服务常把 SSID/凭证写入放在特定特征值上，因此日志应关联「配对/绑定事件 → 服务授权 → 特征值写入」三段，而不是只看是否发生连接。广播侧 [BlueZ-5.79/src/advertising.c](上游原文/BlueZ-5.79/src/advertising.c) 管理广播实例，可用于核对配网广播是否仅在预期窗口开启。

### 2.3 Wi-Fi Easy Connect 与 SoftAP 配网窗口

Wi-Fi Easy Connect（DPP，官方介绍页 [Wi-Fi-Easy-Connect.html](上游原文/Wi-Fi-Easy-Connect.html)）使用设备提供的公钥/引导信息（如二维码或 NFC）建立授权配置通道，避免把长期 Wi-Fi 口令直接交给配网设备；SoftAP 模式则由待配网设备临时开启接入点，由配网方连入后下发 `<SSID>` 与凭据。两者共同点是存在**有限配网窗口**：Easy Connect 依赖引导信息与协商会话，SoftAP 依赖临时 AP 的开启时段与接入控制。

蓝队检查应记录窗口起止、引导信息发放主体、临时 AP 的 SSID/BSSID 与客户端 MAC、以及配置下发完成后的 AP 关闭动作；不把「出现临时 AP」或「一次 DPP 协商」直接判为恶意，也不在真实第三方网络上执行配网或探测。

## 3. 蓝队检查卡：配网窗口与配对事件日志

| 事件面 | 关键字段 | 用途与判读 |
| --- | --- | --- |
| BlueZ D-Bus / 系统日志 | `org.bluez.Agent1` 方法名（`RequestPinCode`/`RequestPasskey`/`RequestConfirmation`/`RequestAuthorization`/`AuthorizeService`）、`<DEVICE_ADDR>`、`<AGENT_PATH>`、请求时间戳与 60 s 超时结果 | 核对配对请求是否由授权 Agent 处理，区分确认、拒绝与超时 |
| BlueZ GATT 日志 | `att_get_device` 对应设备、`BT_ATT_OP_PREP_WRITE_REQ`、`btd_device_is_trusted`、`prep_authorized`、`req_prep_authorization`、特征值 UUID | 关联未信任设备的准备写入与授权分支，观察配网凭证写入窗口 |
| 适配器/广播日志 | `<ADAPTER>`、广播实例启停时间、 advertising flags 与窗口时长 `<WINDOW_SEC>` | 核对配网广播是否超出预期窗口，识别异常重复开启 |
| Wi-Fi Easy Connect / SoftAP | 引导信息类型与发放主体、DPP 协商会话 ID、临时 AP `<SSID>`/BSSID、客户端 MAC、AP 关闭时间、配置结果码 | 核对临时 AP 与 DPP 会话生命周期，验证窗口关闭与凭据不下发明文 |
| 资产侧配对清单 | `<DEVICE_ADDR>`、绑定状态、已授权 `<SERVICE_UUID>`、最后变更时间、操作账号 | 与变更单核对，发现非计划绑定或服务授权扩大 |

日志脱敏：不落盘 `<PASSKEY>`、Wi-Fi 口令、DPP 引导码原文或任何令牌值，只记录方法名、事件结果与布尔标志。

检查项：

- [ ] 记录每次配网窗口的起止时间、发起主体与授权依据，窗口结束后核对广播/临时 AP 已关闭。
- [ ] 对 `RequestConfirmation`/`RequestAuthorization`/`AuthorizeService` 按 `<DEVICE_ADDR>` 与 Agent 路径建立基线，核对 60 s 超时与拒绝分支。
- [ ] 关联未信任设备的准备写入与 `req_prep_authorization` 授权事件，检查是否存在未经确认的配网特征值写入。
- [ ] Wi-Fi 侧核对 DPP 引导信息发放主体、临时 AP 客户端 MAC 与配置结果码；禁止记录明文凭据。
- [ ] 将配对、绑定、服务授权与 Wi-Fi 配置事件按时间线合并，避免把单一连接事件误判为配网成功。
- [ ] 示例与实测仅限隔离射频/自备设备；ATT&CK ID 不凭猜测填写，**写卡时核对**具体行为与最终编号。

### 误报边界

| 可疑信号 | 误报条件 |
| --- | --- |
| 短时间大量 `Agent1` 配对请求 | 设备集中上线或用户连续重试；结合 60 s 超时、`<DEVICE_ADDR>` 与授权结果判断 |
| 未信任设备触发准备写入 | 合法新设备首次配网必经阶段；需核对 `AuthorizeService` 与窗口内是否有关联确认 |
| 临时 SoftAP 出现 | 恢复出厂/重新配网、售后调试；核对资产工单与窗口关闭时间 |
| 广播实例重启 | 设备唤醒、电池更换或蓝牙开关重启；结合 `BOOTID`/重启记录区分 |

## 4. 蓝队检查卡：配网窗口、配对事件与规则方向（B-DEEP-006）

适用系统与版本：BlueZ `5.79`（`bluetoothd`、`bluetoothctl`、`btmon`、`busctl`）的 Linux 主机与适配器，以及支持 SoftAP/DPP 的授权 Wi-Fi 接入点（`hostapd`/`wpa_supplicant` 日志、`iw`/`nmcli`）；Windows 主机仅作为 `btmon`/抓包分析端或 Wi-Fi 客户端只读核对端 ｜ 权限与前提：自有设备或授权隔离射频环境；`btmon` 抓 HCI 需 root/`CAP_NET_RAW`，读取 `journalctl`/`bluetoothd` 日志与 `nmcli` 状态为只读；**不发起配对、不写入配网凭证、不修改蓝牙/无线配置、不解除他人绑定** ｜ 完整命令：见 4.2（`bluetoothctl`/`busctl`/`journalctl`/`btmon` 只读采集与离线过滤、`iw station dump`/`nmcli` 只读状态） ｜ 预期输出或字段样例：`org.bluez.Agent1` 请求与 60 s 超时结果、ATT Prepare Write 与授权分支记录、适配器广播启停时间、SoftAP 关联客户端与 `<SSID>`、窗口起止时间线 ｜ 失败或空结果判据：BlueZ 默认日志级别可能不打印 GATT 授权分支，`btmon` 未在配对前采集会缺 HCI 记录；Wi-Fi 管理帧和 DPP 协商在普通接口抓包中不可见，日志为空不代表无配对/配网 ｜ 对应事件与日志字段：无固定 Windows `<EVENT_ID>`；BlueZ 日志 `<LOG_PATH>` 的 `_SYSTEMD_UNIT=bluetooth.service`、`MESSAGE`、`org.bluez.Agent1` 方法名、`<DEVICE_ADDR>`、超时/拒绝结果；`btmon` 离线文本的 HCI/ATT 操作码与句柄、`<ADAPTER>`；Wi-Fi 日志的 `<SSID>`/BSSID/客户端 MAC/DPP 结果码（自定义事件 `ble.pairing`/`wifi.provisioning` 写卡时核对） ｜ 来源与许可：BlueZ `5.79`（GPL-2.0-or-later）与 Bluetooth Core Spec 5.4、Wi-Fi Easy Connect 官方页及库内归档；本卡自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

### 4.1 权限、前提与占位符

- 仅在自有或授权隔离环境采集；HCI 抓包与 Wi-Fi 抓包需在隔离适配器/隔离 AP 上执行，不在生产无线环境或第三方设备上发启配对/配网动作。
- 日志不记录 `<PASSKEY>`、Wi-Fi 口令、DPP 引导码或任何密钥值；HCI 抓包中的 SMP 密钥分发字节不得入公开仓库，报告只保留事件名、时间、设备地址哈希/占位符与结果。
- 占位符：`<ADAPTER>`（如 `hci0`）、`<DEVICE_ADDR>`、`<AGENT_PATH>`、`<SSID>`、`<WIFI_IFACE>`（如 `wlan0`/`wlan1`）、`<CAP_FILE>`（HCI 抓包文件）、`<LOG_PATH>`、`<WINDOW_SEC>`、`<START_TIME>`、`<END_TIME>`、`<EVENT_ID>`。

### 4.2 完整命令

```bash
# 1) 蓝牙版本、控制器与已配对设备只读状态（-t 0 不交互）
bluetoothctl --version 2>&1 | head -n 1
bluetoothctl list 2>/dev/null
bluetoothctl show <ADAPTER> 2>/dev/null | head -n 40
bluetoothctl devices 2>/dev/null
bluetoothctl info <DEVICE_ADDR> 2>/dev/null | head -n 40

# 2) BlueZ D-Bus 服务与日志只读检索（只看配对/授权/超时相关行）
systemctl is-active bluetooth 2>/dev/null; systemctl is-enabled bluetooth 2>/dev/null
journalctl -u bluetooth --since "<START_TIME>" --until "<END_TIME>" --no-pager -o short-iso 2>/dev/null \
  | grep -Ei 'Agent1|RequestPinCode|RequestPasskey|RequestConfirmation|RequestAuthorization|AuthorizeService|Prepare Write|authorization|rejected|timed out' \
  | tail -n 200 | tee <EVID_DIR>/bluez_<ASSET_ID>.log

# 3) D-Bus 树只读确认 Agent/适配器对象路径（不需要写 D-Bus 属性）
busctl tree org.bluez 2>/dev/null | head -n 60

# 4) HCI 抓包（仅隔离适配器，根权限；先采集再离线分析，不触发配对操作）
btmon -i <ADAPTER> -w <CAP_FILE>
# 离线读取已有抓包：按 ATT/配对操作码与设备地址过滤，输出仅元数据
btmon -r <CAP_FILE> 2>/dev/null \
  | grep -Ei 'Request Confirmation|Passkey|Pairing|Prepare Write|ATT.*(Write Request|Prepare Write Request|Execute Write Request)|Address: <DEVICE_ADDR>' \
  | head -n 200 | tee <EVID_DIR>/btmon_<ASSET_ID>.txt

# 5) Wi-Fi 侧只读状态：客户端连接与 SoftAP 关联客户端/流量统计
nmcli -f GENERAL.STATE,ACTIVE-CONNECTION device show 2>/dev/null | head -n 40
iw dev 2>/dev/null | head -n 40
iw dev <WIFI_IFACE> station dump 2>/dev/null | head -n 80
iw dev <WIFI_IFACE> info 2>/dev/null | head -n 20

# 6) hostapd/wpa_supplicant 日志中的配网窗口与关联事件（只读）
journalctl -u hostapd --since "<START_TIME>" --until "<END_TIME>" --no-pager 2>/dev/null \
  | grep -Ei 'AP-STA|associated|disassociated|deauthentication|DPP|channel switch|ssid|wlan' | tail -n 150
journalctl -u wpa_supplicant --since "<START_TIME>" --until "<END_TIME>" --no-pager 2>/dev/null \
  | grep -Ei 'DPP|EAPOL|CTRL-EVENT-CONNECTED|CTRL-EVENT-DISCONNECTED|provision' | tail -n 150
```

参数就地说明：`bluetoothctl info <DEVICE_ADDR>` 只读显示设备信息，不执行配对；`btmon -i` 抓本机 HCI，`-r` 离线读抓包；ATT `Prepare Write Request` 对应 BlueZ `gatt-database.c` 的 `BT_ATT_OP_PREP_WRITE_REQ` 授权分支，是否需要 Agent 授权取决于特征值 `req_prep_authorization` 与设备信任状态；`iw station dump` 只列已关联客户端，需要驱动支持；`journalctl --since/--until` 只按时间窗筛选，不更改服务配置。

### 4.3 预期输出或字段样例

HCI/BlueZ 合成片段（地址、值均为占位）：

```text
# btmon 离线片段（合成）
Address: <DEVICE_ADDR>
Pairing Request: IO Capability: KeyboardOnly, AuthReq: Bonding
Pairing Response: IO Capability: DisplayYesNo
ATT: Prepare Write Request (0x16) Handle: 0x002a Offset: 0x0000
ATT: Execute Write Request (0x18) Flags: 0x01
```

```json
{
  "window_start": "2026-12-24T02:00:00Z",
  "window_end": "2026-12-24T02:04:30Z",
  "agent_requests": {"RequestConfirmation": 2, "RequestAuthorization": 1, "AuthorizeService": 1},
  "agent_results": {"confirmed": 2, "rejected": 0, "timeout_60s": 1},
  "prep_write_events": 1,
  "untrusted_prep_write_without_auth": 0,
  "softap_clients": ["<CLIENT_MAC>"],
  "ssid": "<SSID>",
  "window_closed": true
}
```

判读：`timeout_60s` 对应 BlueZ `REQUEST_TIMEOUT` 60 秒超时，是配网窗口正常失败分支；只有「未信任设备的 `Prepare Write` 在无 `AuthorizeService`/确认记录下成功」或窗口结束后广播/临时 AP 仍持续开启，才进入异常调查。

### 4.4 失败或空结果判据

- **`journalctl` 无 BlueZ 配对行**：`bluetoothd` 日志级别不足或日志被轮转；改用 `btmon` 在隔离适配器复采，或检查 `bluetoothctl`/D-Bus 调用记录；日志为空不表示未发生配对。
- **`btmon` 报 `Can't open HCI socket` / 权限拒绝**：当前用户无 `CAP_NET_RAW`/root 或 `<ADAPTER>` 被其他抓包/管理进程占用；先核对接入权限，不修改生产适配器状态。
- **`btmon` 无 ATT/配对记录**：抓包在配对结束后才启动、连接已缓存未重新配对、设备使用未经过该适配器，或 HCI 过滤过窄；需在授权窗口前开始采集并确认 `<ADAPTER>` 正确。
- **`iw station dump` 为空**：接口非 AP 模式、无客户端关联或驱动不支持；改用 `hostapd` 日志与 AP 管理面核对，不把空输出当「无客户端」。
- **DPP/Easy Connect 协商不可见**：普通客户端接口不抓管理帧，DPP 过程主要在 `wpa_supplicant`/控制器日志；需要在隔离环境开启相应日志级别，或用专用监控接口（仅授权测试环境）。
- **窗口结束判据缺失**：若只有开始时间没有关闭事件/广播停止记录，说明采集未覆盖关闭动作或日志未记录；结论写「关闭时间未核实」，不推断窗口已关闭。

### 4.5 对应事件与日志字段

| 观测源与路径占位符 | 事件/字段（`<EVENT_ID>` 写卡时核对） | 关键字段 | 说明 |
| --- | --- | --- | --- |
| BlueZ `bluetoothd` journal `<LOG_PATH>` | 自定义 `ble.pairing.request`/`ble.pairing.result` | `_SYSTEMD_UNIT`、`__REALTIME_TIMESTAMP`、`MESSAGE`、`org.bluez.Agent1` 方法名、`<DEVICE_ADDR>`、`<AGENT_PATH>`、`result`（confirmed/rejected/timeout） | 对应 `src/agent.c` 的 Pair/Authorize 回调与 60 秒 `REQUEST_TIMEOUT` |
| `btmon` 离线 HCI 文本 `<LOG_PATH>` | 自定义 `ble.hci.att`/`ble.smp` | `time`、`Address`、`ATT` opcode（`0x12`/`0x16`/`0x18`）、`Handle`、`Offset`、`Flags`、SMP `Pairing Request/Response`、`AuthReq` | 用于补齐 BlueZ 日志未输出的准备写入与配对参数；不输出 SMP 密钥字节 |
| `hostapd`/`wpa_supplicant` `<LOG_PATH>` | 自定义 `wifi.assoc`/`wifi.dpp`/`wifi.softap` | `time`、`iface`、`AP-STA-CONNECTED`/`DISCONNECTED`、`BSSID`、`<SSID>`、`DPP` 会话/结果码、`provision` 状态 | SoftAP/DPP 窗口与客户端 MAC；DPP 引导码与口令不落盘 |
| `iw`/`nmcli` 只读快照 `<LOG_PATH>` | 非事件；主机/接口基线 | `Interface`、`type`、`addr`、`ssid`、`channel`、`station` MAC、`signal`、`rx/tx bytes` | 核对 AP/客户端角色、当前关联与窗口期客户端清单 |
| 资产侧配对/绑定清单 `<LOG_PATH>` | 自定义 `ble.bond.list` | `device_addr`、`bonded`、`trusted`、`services`（`<SERVICE_UUID>`）、`last_changed`、`operator` | 与变更单核对非计划绑定或服务授权扩大 |

### 4.6 规则方向与误报基线

- **窗口基线**：记录每次配网窗口计划起止时间、授权操作者、允许的 `<DEVICE_ADDR>`/`<SSID>`、预期 `<WINDOW_SEC>`；窗口结束核对广播实例与临时 AP 已关闭。
- **规则方向**：
  1. 非计划窗口出现 `RequestConfirmation`/`RequestAuthorization`/`AuthorizeService`，或同一 `<DEVICE_ADDR>` 在 60 秒内反复超时/拒绝后持续尝试。
  2. 未信任设备触发 `Prepare Write Request`，且在该窗口未找到对应的确认/`AuthorizeService` 成功记录，或准备写入特征值属于配网服务（`<SERVICE_UUID>`）。
  3. 适配器广播/SoftAP 在窗口关闭后持续开启超过基线，或同一资产短时间多次启停广播实例；临时 AP 出现未知客户端 MAC 且未完成配置。
  4. 绑定/信任状态非变更窗口变化、新增未知 `<DEVICE_ADDR>` 或被授予额外 `<SERVICE_UUID>`。
- **误报边界**：恢复出厂/重新配网、设备集中上线、用户重复点击、BLE 60 秒正常超时、合法新设备首次写入配网特征值、广播重启（唤醒/换电池）均会命中，必须结合资产台账、变更工单与窗口起止时间判断；不以单次连接或单次准备写入定论。
- **ATT&CK**：不凭猜测填编号；**写卡时核对**具体行为与编号。

## 5. 来源与许可

- 上游原文：BlueZ `5.79`（标签对象 `0845b8f6ef2ac004b1c953cf4fe4ca3458cd8e36`，<https://github.com/bluez/bluez>，GPL-2.0-or-later，[COPYING](上游原文/BlueZ-5.79/COPYING)），于 2026-12-24 取得并原样保存，**独立归档，不并入自写 MIT 内容**；Bluetooth Core Specification 5.4 官方发布页（<https://www.bluetooth.com/specifications/specs/core-specification-5-4/>，Bluetooth SIG）与 Wi-Fi Easy Connect 官方介绍页（<https://www.wi-fi.org/discover-wi-fi/wi-fi-easy-connect>，Wi-Fi Alliance）同日抓取 HTML 原样保存，规范全文未取得，仅作章节与版本索引，页面版权归对应组织，独立归档。详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；机制正文证据状态为**静态摘录**，第 4 节蓝队检查卡证据状态为**文档核对**（未运行命令）。适用条件：仅用于自有授权设备的配网审计、BlueZ 日志字段设计与蓝队检查；不构成对第三方设备或射频环境的测试授权。本页对应 `R-DEEP-007` 与 `B-DEEP-006`。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
