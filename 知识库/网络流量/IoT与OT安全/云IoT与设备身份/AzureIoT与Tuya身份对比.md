# Azure IoT Hub/DPS 与 Tuya 设备身份模型对照及检查卡

适用系统与版本：Azure IoT Hub / Device Provisioning Service（DPS，Azure CLI 2.x、`az iot hub`、`az iot dps`）、Tuya IoT 平台与本地协议 3.1–3.5（`tinytuya` 客户端参考实现）｜ 权限与前提：Azure 侧只读审计权限 `iotHubs/read`、`iotHubs/registrations/read`、`dps/enrollments/read`、`monitor/diagnosticLogs/read`（或已配置的 Log Analytics 查询权限）；Tuya 侧仅核对自有账户导出台账、网关/固件配置与客户端协议文档，不申请或导出真实 `local_key`/`access_token`，不调用云端控制设备 ｜ 完整命令：`az iot hub device-identity list`、`az iot dps enrollment-group list`、`az monitor log-analytics query`（见下文）｜ 预期输出或字段样例：Azure `deviceId`、`authenticationType`、`x509Thumbprint`、`status`、`enrollmentGroupId`、`attestationMechanism`、`allocationPolicy`；Azure Monitor `operationName`、`category`、`resultType`、`callerIpAddress`、`deviceId`；Tuya 身份字段 `device_id`、`product_id`、`uuid`、`local_key`（仅占位）｜ 失败或空结果判据：`AuthorizationFailed`/`403` 为权限或订阅范围不足；`ResourceNotFoundError` 为中枢/注册组名称或区域错误；Azure Monitor 无结果需核对诊断设置与保留天数；Tuya 侧无只读统一 CLI 时以自有账户台账与授权网关日志核对，空结果不能推断「无绑定」｜ 对应事件与日志字段：Azure IoT Hub 资源日志类别 `Connections`/`IoTHubRegistry`/`IoTHubDeviceIdentity` 等（以账户实际诊断设置为准）、字段 `operationName`、`category`、`level`、`resultType`、`resultDescription`、`callerIpAddress`、`deviceId`、`protocol`、`correlationId`；DPS 注册/分配日志；Tuya 网关与本地控制日志 `devId`、`localKey` 存在性标记、`ts`、`nonce`、`cmd`、`errCode`；日志路径 `<LOG_PATH>`、`<EVENT_ID>`（云端日志无 Windows 事件号，仅占位）｜ 来源与许可：Microsoft Learn Azure IoT Hub/DPS 官方文档、Azure CLI 参考，以及库内 `tinytuya` 上游协议文档静态摘录；取得时间 2026-12-24；微软文档 CC BY 4.0，tinytuya MIT，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-009`，衔接 [AWS_IoT身份与策略检查卡.md](AWS_IoT身份与策略/AWS_IoT身份与策略检查卡.md)（B-DEEP-008）与 [设备证书生命周期.md](设备证书生命周期.md)（B-DEEP-010）。Tuya 客户端字段语义静态摘录见 [../App设备云信任链/上游原文/tinytuya/PROTOCOL.md](../App设备云信任链/上游原文/tinytuya/PROTOCOL.md) 与 [../App设备云信任链/上游原文/tinytuya/tinytuya/Cloud.py](../App设备云信任链/上游原文/tinytuya/tinytuya/Cloud.py)。

## 适用系统与版本

- **Azure IoT Hub**：设备身份存于 IoT Hub 身份注册表，认证方式为对称密钥（SAS 令牌）或 X.509 证书（自签或 CA 签名，需上传根/中间 CA 并验证证书链）；设备级权限经 IoT Hub 策略或 Azure RBAC 控制。
- **Azure DPS**：提供单个注册（Individual Enrollment）与注册组（Enrollment Group）。对称密钥注册组使用组主密钥按 `registrationId` 派生每设备密钥（HMAC-SHA256）；X.509 注册组上传 CA 证书链，设备证书 CN 必须与 `registrationId` 大小写一致（官方口径，写卡时核对当前文档）。DPS 按分配策略（均匀加权、基于设备数据、静态配置）将设备分配到 IoT Hub。
- **Tuya**：云平台侧 App/开放平台通过 `client_id` + `client_secret` 换取 `access_token`（带 `expire_time`/`refresh_token`），设备通过 App 配网与云端绑定获得 `device_id`、`product_id`、`uuid` 与本地控制用的 `local_key`；局域网控制协议 3.1–3.5 以 `local_key` 派生 AES 密钥与 HMAC，重配对/重置后 `local_key` 会改变（见 `tinytuya/README.md` 与 `PROTOCOL.md` 静态摘录）。Tuya 私有云端认证细节不在本卡推断范围，仅以客户端实现可见字段与自有台账为准。
- 两类平台的共同点：设备身份不是「IP 地址」，蓝队需把 `deviceId`/`registrationId`/`device_id` 与证书或密钥指纹、台账责任人绑定；差异在于 Azure 有可审计的注册表与诊断日志，Tuya 消费级设备的可观测性主要落在 App、网关与厂商云平台侧。

## 权限与前提

- 占位符：`<SUBSCRIPTION>`、`<RESOURCE_GROUP>`、`<HUB_NAME>`、`<DPS_NAME>`、`<WORKSPACE>`、`<DEVICE_ID>`、`<ENROLLMENT_GROUP_ID>`、`<LOG_PATH>`、`<EVENT_ID>`、`<TABLE>`。
- 只读边界：不调用 `az iot hub device-identity create/delete/update`、`az iot dps enrollment-group create/delete`、`az monitor diagnostic-settings create/delete`，不导出或打印真实设备密钥、SAS 令牌、`local_key` 或 `access_token`。
- Tuya 侧只做自有设备台账与本地网络/日志核对，不调用云端 API 读取设备列表，不执行配网、解绑、重置或 LAN 控制；示例值仅合成或文档网段 `192.0.2.0/24`。

## 完整命令

```bash
# 0) Azure CLI 版本与订阅/角色核对
az --version
az account show --query '{Name:name,Subscription:id,User:user.name}' -o json

# 1) IoT Hub 设备身份盘点：认证类型、证书指纹、状态与孪生标签（不输出密钥）
az iot hub device-identity list -g <RESOURCE_GROUP> -n <HUB_NAME> \
  --query '[].{DeviceId:deviceId,Auth:authenticationType,Status:status,Thumbprint:x509Thumbprint.primaryThumbprint,SecondaryThumbprint:x509Thumbprint.secondaryThumbprint,LastActivity:lastActivityTime,ConnectionState:connectionState}' -o table
az iot hub device-identity show -g <RESOURCE_GROUP> -n <HUB_NAME> -d <DEVICE_ID> \
  --query '{DeviceId:deviceId,Auth:authenticationType,Status:status,Created:creationTime,LastActivity:lastActivityTime,ConnectionState:connectionState,TwinTags:twinTags}' -o json

# 2) DPS 注册组与分配策略核对（不导出对称密钥）
az iot dps enrollment-group list -g <RESOURCE_GROUP> -n <DPS_NAME> \
  --query '[].{GroupId:enrollmentGroupId,Attestation:attestationMechanism.type,Enabled:enabled,AllocationPolicy:allocationPolicy,Hubs:iotHubs,Created:createdDateTimeUtc}' -o table
az iot dps enrollment-group show -g <RESOURCE_GROUP> -n <DPS_NAME> -e <ENROLLMENT_GROUP_ID> \
  --query '{GroupId:enrollmentGroupId,Attestation:attestationMechanism.type,AllocationPolicy:allocationPolicy,Hubs:iotHubs,Reprovision:reprovisionPolicy}' -o json
```

参数就地说明：`-g` 资源组、`-n` IoT Hub 或 DPS 名称、`-d` 设备 ID、`-e` 注册组 ID；`--query` 显式白名单字段，避免 `device-identity show` 默认输出 `authentication.symmetricKey.primaryKey` 等机密。

```bash
# 3) 诊断设置与 Azure Monitor 查询：连接设备、注册表变更与 DPS 分配日志
az monitor diagnostic-settings list --resource "/subscriptions/<SUBSCRIPTION>/resourceGroups/<RESOURCE_GROUP>/providers/Microsoft.Devices/IotHubs/<HUB_NAME>" \
  --query '[].{Name:name,Enabled:enabled,Categories:logs[].category,Destination:workspaceId}' -o json

az monitor log-analytics query -w <WORKSPACE> --analytics-query '
AzureDiagnostics
| where ResourceProvider == "MICROSOFT.DEVICES"
| where TimeGenerated > ago(24h)
| where Category in ("Connections", "IoTHubRegistry", "IoTHubDeviceIdentity")
| project TimeGenerated, Category, OperationName, ResultType, ResultDescription, CallerIPAddress, deviceId_s, protocol_s, CorrelationId
| order by TimeGenerated desc
| take 100' -o json > <LOG_PATH>

# 4) 离线分析与台账差集（字段以本账户诊断设置返回为准）
jq -r '.[] | [.TimeGenerated,.Category,.OperationName,.ResultType,.CallerIPAddress,.deviceId_s] | @tsv' <LOG_PATH>
```

参数就地说明：`--analytics-query` 中的 `AzureDiagnostics` 为传统诊断日志表；若使用专用表（如 `IoTHubConnections`、`IoTHubDeviceIdentity`）需按当前 Azure Monitor 表结构改写，写卡时核对；`CallerIPAddress` 与 `deviceId_s` 为合成字段名示例，实际列名随表/架构变化。

```bash
# 5) Tuya 自有设备台账与异常上线只读核对（本机自有资产，不调用厂商云端 API）
# 5a) 只列台账中存在的字段键名，不打印 local_key / token 值
python3 - <<'PY'
import json, pathlib
ledger = json.loads(pathlib.Path('<LOG_PATH>').read_text(encoding='utf-8'))
for row in ledger:
    print({k: ('<REDACTED>' if k.lower() in {'local_key', 'localkey', 'access_token', 'client_secret'} else v)
           for k, v in row.items() if k in {'device_id', 'product_id', 'uuid', 'local_key', 'access_token', 'ip', 'last_seen'}})
PY

# 5b) 授权局域网网关侧被动抓包只读解析（不发送 LAN 控制帧，不解密载荷）
tcpdump -nn -r <PCAP_PATH> -s 0 'tcp port 6667 or udp port 6667 or tcp port 443' -c 200 > <LOG_PATH>
```

参数就地说明：`tcpdump -r` 仅离线读取已授权采集的 pcap；`-nn` 不做反向解析；`-c 200` 限制输出条数；端口 6667/443 仅为 Tuya 常见 LAN/云通道示例，具体端口依设备固件与区域核对；不打印或还原 `local_key`/`access_token`。

## 预期输出或字段样例

Azure 设备身份合成样例：

```text
DeviceId           Auth              Status    Thumbprint      LastActivity         ConnectionState
<DEVICE_ID>        X509              Enabled   <THUMBPRINT>    2026-12-24T10:00:00Z Connected
<DEVICE_ID>        SymmetricKey      Disabled  -               2026-12-20T08:00:00Z Disconnected
```

Azure Monitor 合成行：`TimeGenerated=2026-12-24T10:00:00Z, Category=Connections, OperationName=DeviceConnect, ResultType=Success, CallerIPAddress=192.0.2.45, deviceId_s=<DEVICE_ID>, protocol_s=MQTT`；注册表变更样例：`Category=IoTHubRegistry, OperationName=CreateDeviceIdentity, ResultType=Success`；DPS 分配样例：注册组 `attestationMechanism.type=X509`、`allocationPolicy=Hashed`、`iotHubs=["<HUB_NAME>"]`。

Tuya 身份字段对照（仅字段名与占位值）：

| 层次 | 字段（合成/占位） | 来源与用途 |
| --- | --- | --- |
| 开放平台/App | `client_id`、`client_secret`、`access_token`、`refresh_token`、`expire_time` | 云端 API 鉴权；`client_secret` 与令牌不得落盘明文 |
| 设备绑定 | `device_id`、`product_id`、`uuid`、`local_key` | 云端设备标识与 LAN 会话密钥输入；重配对/重置后 `local_key` 改变 |
| LAN 帧 | `devId`、`ts`、`nonce`、`cmd`、`errCode` | 本地协议 3.1–3.5 帧头与结果字段；密钥派生与载荷加密见 [PROTOCOL.md](../App设备云信任链/上游原文/tinytuya/PROTOCOL.md) |

## 失败或空结果判据

- `AuthorizationFailed` / `403`：当前主体缺少 IoT Hub/DPS 读取或 Log Analytics 查询权限，换只读审计角色；不将空列表视为无设备。
- `ResourceNotFoundError` / `404`：资源组、Hub、DPS 或注册组名称/订阅/区域不匹配；先用 `az resource list --resource-type Microsoft.Devices/IotHubs` 核对。
- `az monitor diagnostic-settings list` 返回空数组：诊断设置未启用，Hub 资源日志不会进入 Log Analytics；需先核对组织日志留存策略，空查询不能推断「无异常连接」。
- `az monitor log-analytics query` 报列名不存在：诊断日志表从 `AzureDiagnostics` 迁移到专用表或字段后缀变化；按工作区实际 schema 调整列名（`写卡时核对`）。
- `device-identity` 的 `x509Thumbprint` 为空但 `authenticationType=X509`：核对是否使用 CA 签名证书链（此时以 CA 信任与 CN/`deviceId` 匹配为准，而非仅看指纹）；具体行为写卡时核对。
- Tuya 台账字段缺失或 `local_key` 变更：重配对、固件重置、更换 App 账户均会改变本地密钥；把密钥变更与绑定变更单关联，不直接等同于入侵。
- 无 Tuya 云端只读 API 授权：本卡不提供绕过方式；改由自有台账、网关日志与设备侧版本信息核对，并在结果中写明覆盖盲区。

## 对应事件与日志字段

| 平台 | 事件/日志来源 | 关键字段 | 蓝队用途与前提 |
| --- | --- | --- | --- |
| Azure IoT Hub | `<EVENT_ID>`=`Connections` / `DeviceConnect`（诊断日志类别与操作名按账户核对） | `TimeGenerated`、`Category`、`OperationName`、`ResultType`、`ResultDescription`、`CallerIPAddress`、`deviceId_s`、`protocol_s`、`CorrelationId` | 异常上线、失败连接、来源网段与协议核对；需开启诊断设置 |
| Azure IoT Hub | `<EVENT_ID>`=`IoTHubRegistry` / `IoTHubDeviceIdentity` | `OperationName`（创建/更新/删除设备身份）、`ResultType`、`CallerIPAddress`、`identity` | 审计设备身份新增/禁用/认证方式变更；需开启对应类别 |
| Azure DPS | 注册/分配日志（`<EVENT_ID>` 按服务诊断设置核对） | `registrationId`、`enrollmentGroupId`、`deviceId`、`allocatedHub`、`resultType`、`callerIpAddress` | 核对非审批注册组与异常分配目标；字段以实际诊断日志为准 |
| Tuya | 自有台账、授权网关/本机日志（`<LOG_PATH>`） | `device_id`、`product_id`、`uuid`、`local_key` 存在性标记、`ts`、`nonce`、`cmd`、`errCode`、`src_ip` | 绑定清单对账、密钥轮换时间线与异常 LAN 上线；不解密载荷、不记录明文密钥 |

蓝队观测方向：设备注册/密钥轮换需有变更单与时间戳；同一 `deviceId`/`device_id` 在非常规网段上线、DPS 注册组认证方式由 X.509 改为对称密钥、IoT Hub 设备身份被批量创建或禁用、Tuya `local_key` 在非维修窗口变更，均作为告警方向。ATT&CK ID 写卡时核对。

## 来源与许可

- 来源 1：Microsoft Learn《Azure IoT Hub device identity and authentication》《Device Provisioning Service enrollment groups and attestation》《Azure IoT Hub diagnostic logs / Monitor IoT Hub》《Azure CLI `az iot` reference》，原始地址 <https://learn.microsoft.com/azure/iot-hub/iot-hub-devguide-security>、<https://learn.microsoft.com/azure/iot-dps/concepts-service>、<https://learn.microsoft.com/cli/azure/iot>；版本：Azure CLI 2.x / 文档 2026-12-24 在线口径；取得时间：2026-12-24；许可：微软文档 CC BY 4.0。
- 来源 2：tinytuya（`jasonacox/tinytuya`，<https://github.com/jasonacox/tinytuya>，提交 `a263fe51aa4592f752846844814c91a8a36b5459`），库内 [上游原文/README.md](../App设备云信任链/上游原文/README.md)、[PROTOCOL.md](../App设备云信任链/上游原文/tinytuya/PROTOCOL.md)、[Cloud.py](../App设备云信任链/上游原文/tinytuya/tinytuya/Cloud.py)；取得时间：2026-12-24；许可：MIT。仅作客户端字段语义静态摘录，不代表 Tuya 官方云端接口规范。
- 自写部分：项目补写，MIT 许可。适用条件：仅用于自有或已授权账户与资产的只读核对；不导出真实密钥、令牌、设备控制指令或生产日志；Azure 诊断日志类别与列名、Tuya 协议版本端口需现场核对。
- 证据状态：文档核对（Azure 官方文档与 CLI 参考 + 库内 tinytuya 静态摘录；未调用 Azure API、未登录 Tuya 账户、未抓包或运行命令）。

## 证据状态

证据状态：文档核对。Azure 部分依据官方文档/CLI 参考，Tuya 部分依据库内 `tinytuya` 客户端静态摘录；未调用 Azure API、未登录 Tuya 账户、未抓包或运行命令，样例均为合成值。
