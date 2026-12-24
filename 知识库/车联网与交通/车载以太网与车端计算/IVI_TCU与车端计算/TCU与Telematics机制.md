# TCU 与 Telematics（eSIM、TLS/MQTT 后端）机制与配置拆解（R-DEEP-084）

## 1. 标题与范围

拆解车端 TCU（Telematics Control Unit）连接 TSP 后端时的三条边界：eSIM/eUICC 配置与管理权限、TLS/MQTT 传输与主题 ACL、以及车端调试端口关闭基线。IVI/AAOS 车控权限见同目录 [IVI与AAOS机制.md](IVI与AAOS机制.md)，观测字段见 [检测映射.md](检测映射.md)。

- 上游原文与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 证据状态：**静态摘录**。只读 Android Developers 官方 `EuiccManager` 参考页与 Eclipse Mosquitto v2.1.4 配置原文，未编译、未启动代理、未连接 eUICC/SM-DP+、未连接真实 TCU 或 TSP。
- 安全边界：仅用于离线配置核对与隔离实验台设计；不接触真实车联网 SIM/eSIM 配置、不向生产 TSP 发送 MQTT 报文、不绕过车端鉴权。

## 2. 机制与材料拆解

### 2.1 eSIM/eUICC：配置下载与切换权限

TCU 使用 eUICC（eSIM）时，配置文件（subscription）的下载与启用由平台 eUICC 管理接口控制。官方 [EuiccManager 参考页](上游原文/docs/android-euiccmanager.html)（抓取于 2026-12-24，原始 URL 见 `上游原文/README.md`）在 `downloadSubscription(DownloadableSubscription subscription, boolean switchAfterDownload, PendingIntent callbackIntent)` 条目中写明：

> `Requires the android.Manifest.permission#WRITE_EMBEDDED_SUBSCRIPTIONS or the calling app must be authorized to manage both the currently-active subscription on the current eUICC and the subscription to be downloaded according to the subscription metadata. Without the former, an EMBEDDED_SUBSCRIPTION_RESULT_RESOLVABLE_ERROR will be returned in the callback intent to prompt the user to accept the download.`

`switchToSubscription(int subscriptionId, PendingIntent callbackIntent)` 采用同一权限口径：缺少 `WRITE_EMBEDDED_SUBSCRIPTIONS` 且调用方未被订阅元数据授权管理当前与目标的订阅时，回调返回 `EMBEDDED_SUBSCRIPTION_RESULT_RESOLVABLE_ERROR` 以提示用户确认。页面还给出 `getEid()`（返回标识 eUICC 硬件的 EID）、`isEnabled()`（即使设备具备 `PackageManager.FEATURE_TELEPHONY_EUICC`，也可能因物理 SIM 的运营商限制关闭嵌入式订阅，因此访问前须做运行时检查）以及 `ACTION_MANAGE_EMBEDDED_SUBSCRIPTIONS`（启动 eUICC 管理设置界面）。`deleteSubscription` 条目说明除 `WRITE_EMBEDDED_SUBSCRIPTIONS` 外，从 Android VANILLA_ICE_CREAM 起设备所有者/配置文件所有者或持有 `MANAGE_DEVICE_POLICY_MANAGED_SUBSCRIPTIONS` 的应用可删除自己下载的订阅，删除由他人下载的订阅会失败。

由此可得基线要点：eSIM 配置下载/切换属于特权操作，须核对调用方是否具备 `WRITE_EMBEDDED_SUBSCRIPTIONS` 或运营商授权的订阅元数据；EID 属于设备标识，日志采集需脱敏；`EMBEDDED_SUBSCRIPTION_RESULT_RESOLVABLE_ERROR` 表示需要用户/管理员确认而不是已经生效，不能把回调错误等同于配置成功。GSMA SGP.22 的 SM-DP+ 与 eUICC 证书链细节未在本批归档，写卡时按实际模组与运营商规范核对。

### 2.2 TLS/MQTT 后端：证书校验与 ACL 配置

TCU 常以 MQTT over TLS 连接 TSP。库内已归档的 [Mosquitto v2.1.4 配置原文](上游原文/mosquitto-v2.1.4/mosquitto.conf) 给出后端侧可直接核对的配置项：

- 第 384–391 行：`certfile` 与 `keyfile` 必须同时定义才启用证书认证；服务端证书链与私钥须成对配置。
- 第 395 行：`#tls_version tlsv1.2` 注释给出最低 TLS 版本示例；生产基线应禁用旧版本并核对实际编译的 OpenSSL 支持矩阵。
- 第 408–426 行：`require_certificate false` 说明仅加密不验证客户端证书；若要双向认证（mTLS），须设为 `true` 并配合 `cafile`/`capath` 验证客户端证书签发链，第 430 行提醒 `require_certificate true` 时还会检查证书有效期。
- 第 433–443 行：`cafile` 指向 PEM CA 文件，`capath` 指向需 `openssl rehash` 的 CA 目录，且 `capath` 不支持 websockets。
- 第 621 行：`#allow_anonymous false` 与第 332–336 行 `listener_allow_anonymous` 优先于全局 `allow_anonymous`：TCU 后端应显式禁用匿名接入。
- 第 700 行 `acl_file` 与第 702 行注释说明插件与 `acl_file` 同时存在时插件检查先执行；第 668 行说明匿名连接也有主题 ACL 范围。主题与模式语法见 [aclfile.example](上游原文/mosquitto-v2.1.4/aclfile.example) 与库内 [Mosquitto 消息代理解析与 ACL 边界](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/机制与源码拆解.md)、[Mosquitto 检测映射](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/检测映射.md)。

车端侧对应要求：内置 CA 只接受 TSP 证书链并校验主机名与有效期（不做全信任或忽略证书错误的调试实现）；客户端证书私钥存于安全元件/keystore，mTLS 失败即断开并写事件；MQTT 主题按 `<VIN>`/`<ECU_ID>` 隔离，遵循最小权限，禁止 `#` 宽泛订阅。

### 2.3 蓝队基线：调试端口关闭与证书轮换

1. **调试端口关闭**：关闭 TCU 以太网侧 ADB（5555/tcp）、未鉴权的 UART shell、JTAG/SWD、AT 命令调试口与工程模式刷写入口；诊断服务（DoIP/UDS）只在授权维修会话开放并记录工单与时长。
2. **证书与密钥基线**：记录 TCU 客户端证书指纹、CA 有效期与吊销检查方式；轮换或撤销旧证书时同步更新车端信任库与后端 `cafile`/`capath`，避免遗留双信任窗口。
3. **eSIM 权限基线**：仅允许 TSP 签名管理应用持有 `WRITE_EMBEDDED_SUBSCRIPTIONS`；核对 EID/ICCID 采集的脱敏与留存策略，禁止明文记录 SM-DP+ 激活码或令牌。
4. **MQTT 最小权限**：按车端角色划分 `read`/`write`/`deny` 条目，拒绝匿名与 `$SYS` 写入（桥接状态主题除外），记录 ACL 拒绝与 CONNACK/DISCONNECT 原因码。

### 2.4 TLS/MQTT 配置核对清单

| 配置项 | 静态出处 | 蓝队基线方向 | 误报与条件 |
| --- | --- | --- | --- |
| `certfile` / `keyfile` | [mosquitto.conf](上游原文/mosquitto-v2.1.4/mosquitto.conf) 384–391 行 | 两者成对配置，私钥权限限制为服务账号可读 | 仅启用服务端单向 TLS 时不能用它推断客户端身份 |
| `tls_version` | 同上 395 行 | 固定最低 TLS 版本并核对编译支持矩阵 | 示例 `#tls_version tlsv1.2` 是注释，须以实际生效配置为准 |
| `require_certificate` | 同上 408–430 行 | 车端 mTLS 场景设为 `true` 并核对有效期检查 | 默认 `false` 只加密不认证客户端，不能当鉴权证据 |
| `cafile` / `capath` | 同上 433–443 行 | 固定 CA 指纹，`capath` 变更后执行 `openssl rehash` | `capath` 不支持 websockets；目录未 rehash 会误报链失败 |
| `allow_anonymous` / `listener_allow_anonymous` | 同上 332–336、621 行 | 显式禁用匿名；核对监听器级设置覆盖全局的优先级 | 监听器级与全局值并存时以 `listener_allow_anonymous` 为准 |
| `acl_file` 与插件 | 同上 668、700–715 行 | 按 `<VIN>`/`<ECU_ID>` 最小权限；插件先于 `acl_file` 执行，桥接连接直通 | 只看到订阅成功不能推断读取权限通过；桥接日志须单独统计 |

## 3. 检测观测与核对清单

| 层次 | 信号与日志/事件字段 | 误报边界 |
| --- | --- | --- |
| eSIM 配置 | `downloadSubscription`/`switchToSubscription` 调用方 UID 与 `WRITE_EMBEDDED_SUBSCRIPTIONS` 授予状态；回调 `EMBEDDED_SUBSCRIPTION_RESULT_RESOLVABLE_ERROR`；`isEnabled()` 状态变化；EID 读取审计 | 合法运营商配置文件更新、换卡/维修重配会产生同类调用；须与 TSP 工单及订阅元数据授权核对 |
| TLS 证书 | 证书链验证失败、`certificate verify failed`、主机名不匹配、证书过期、TLS 版本低于基线、双向认证下 `require_certificate true` 的客户端证书缺失 | 测试台自签 CA、过期测试证书与离线代理会触发；仅与已部署 CA 指纹和有效期基线比对 |
| MQTT 认证与 ACL | `allow_anonymous` 生效时的匿名 CONNECT、CONNACK 未授权码、ACL 拒绝主题与客户端标识、危险字符拒绝日志、`$SYS` 写入拒绝 | 后端配置变更或插件重载会造成批量拒绝；桥接连接按 `mosquitto_acl_check` 直通，不套用普通客户端 ACL 结果 |
| 调试端口 | 5555/tcp 监听、UART/JTAG 接入、AT 调试命令、工程模式与诊断会话开启事件 | 产线刷写与授权维修窗口内属预期；按授权工单和时间窗过滤 |
| 证据口径 | 以 TCU 系统日志、`EuiccManager` 回调意图、Mosquitto 代理日志与车载以太网抓包旁证关联；EID/ICCID/`<VIN>` 仅保留脱敏片段 | 代理端 ACL 拒绝只代表消息动作被拒，不等于车端执行结果；TLS 加密下无解密能力时不能断言 MQTT 主题内容 |

- 占位符与示例约束：配置与记录只使用 `<VIN>`、`<ECU_ID>`、`<TSP_HOST>`、`<CA_BUNDLE>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<TOPIC_PREFIX>`；地址仅用回环或 `192.0.2.0/24` 文档网段，不写入真实 VIN、EID、ICCID、激活码、客户端私钥或 TSP 端点。
- 核对顺序：先核对 eSIM 管理权限与订阅变更工单，再核对证书链与 TLS 版本，随后核对 MQTT 身份/ACL，最后核对调试端口与诊断会话。
- ATT&CK ID：写卡时核对（本页提供官方 API 与配置条款口径，不强行映射 technique ID）。
- 版本边界：`EuiccManager` 权限条款随 Android 版本演进（页面明示 VANILLA_ICE_CREAM 起设备所有者删除规则变化）；Mosquitto 配置以 `v2.1.4` 为准，量产 TSP 若为其他代理或私有实现须重新核对字段名。

### 3.1 隔离核对流程（未执行）

1. 在离线环境记录 TCU 客户端证书指纹、CA 有效期、eSIM 管理应用 UID 与 `<VIN>`/`<ECU_ID>` 主题授权清单，计算配置文件哈希。
2. 核对 `isEnabled()`、`getEid()` 与 `ACTION_MANAGE_EMBEDDED_SUBSCRIPTIONS` 的调用方权限，确认非 TSP 管理应用不持有 `WRITE_EMBEDDED_SUBSCRIPTIONS`。
3. 在隔离代理上核对 `allow_anonymous`、`require_certificate`、`tls_version`、`cafile` 与 `acl_file` 的实际生效值，记录与默认配置的差异。
4. 用一次性自签 CA 与 `<CLIENT_CERT>` 验证证书链/主机名校验失败日志字段是否被完整记录；不连接生产 TSP 或 eUICC。
5. 核对 ADB、UART、JTAG、AT 调试口与 DoIP/UDS 诊断会话默认关闭，记录授权工单与复查结果。

## 4. 来源与许可

- 来源 1：Android Developers《EuiccManager》官方 API 参考（<https://developer.android.com/reference/android/telephony/euicc/EuiccManager>），库内 [上游原文/docs/android-euiccmanager.html](上游原文/docs/android-euiccmanager.html)；版本：页面为抓取时在线最新版（含 Android VANILLA_ICE_CREAM 条款）；取得 2026-12-24；许可：Google Developers Site Policies 及页面所示许可。**独立归档，不并入自写 MIT 内容**。
- 来源 2：Eclipse Mosquitto `v2.1.4` / `d69b6b757d05857fc54fd3c12628f22cf4b1540d`（从库内 [Mosquitto 上游原文](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/README.md) 复制），库内 [上游原文/mosquitto-v2.1.4/](上游原文/mosquitto-v2.1.4/)；取得 2026-12-24；许可 EPL-2.0 OR BSD-3-Clause（`LICENSE.txt`、`epl-v20`、`edl-v10`）。**独立归档，不并入自写 MIT 内容**。
- 复用来源：[Mosquitto 消息代理解析与 ACL 边界](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/机制与源码拆解.md) 与其 [检测映射](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/检测映射.md)，仅链引用。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录官方 API 与代理配置用于 TCU 机制学习与蓝队基线核对，不操作真实 eUICC、不连接生产 TSP、不验证 SM-DP+ 交互。
- 证据状态：静态摘录。
