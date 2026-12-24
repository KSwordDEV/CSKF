# BLE 与 Wi-Fi 配网窗口及配对事件日志检查（R-DEEP-007）

本页面向授权设备配网审计与蓝队检测工程，拆解 BLE 配对/服务授权（BlueZ 5.79 `src/agent.c`、`src/gatt-database.c`）、BLE Core Spec 5.4 Vol 3 Part C 的配对框架，以及 Wi-Fi Easy Connect（DPP）与 SoftAP 配网的窗口与事件面，给出配网窗口与配对事件日志检查卡。

证据状态：**静态摘录**。内容来自 BlueZ 5.79 源码静态阅读与官方规范公开页核对，未在真实 BLE 设备、Wi-Fi 路由器或生产网络执行配对/配网；BLE Core Spec 5.4 与 Wi-Fi Easy Connect 规范全文未取得（官方 PDF 体积较大或需会员下载），本页只引用 BlueZ 源码原文与规范章节位置，不伪造规范条款原文。所有示例限定自有授权设备与隔离射频环境，占位符使用 `<DEVICE_ADDR>`、`<ADAPTER>`、`<SSID>`、`<PASSKEY>`、`<AGENT_PATH>`。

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

## 4. 来源与许可

- 上游原文：BlueZ `5.79`（标签对象 `0845b8f6ef2ac004b1c953cf4fe4ca3458cd8e36`，<https://github.com/bluez/bluez>，GPL-2.0-or-later，[COPYING](上游原文/BlueZ-5.79/COPYING)），于 2026-12-24 取得并原样保存，**独立归档，不并入自写 MIT 内容**；Bluetooth Core Specification 5.4 官方发布页（<https://www.bluetooth.com/specifications/specs/core-specification-5-4/>，Bluetooth SIG）与 Wi-Fi Easy Connect 官方介绍页（<https://www.wi-fi.org/discover-wi-fi/wi-fi-easy-connect>，Wi-Fi Alliance）同日抓取 HTML 原样保存，规范全文未取得，仅作章节与版本索引，页面版权归对应组织，独立归档。详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于自有授权设备的配网审计、BlueZ 日志字段设计与蓝队检查；不构成对第三方设备或射频环境的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
