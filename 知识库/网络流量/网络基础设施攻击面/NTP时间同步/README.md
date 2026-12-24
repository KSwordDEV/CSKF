# NTP 与时间同步攻击面（R-AUDIT-37）

范围：核对时间源与认证配置、伪造/偏移对 Kerberos、日志时间线与 TLS 证书校验的影响，以及检测与加固口径。

安全边界：仅对授权时间源与自备 chrony 配置做静态核对；示例地址使用文档网段，不向公网或第三方 NTP 服务发送伪造报文。

## 机制与材料拆解

### 1. 协议层：NTPv4 报文与认证边界

- [文档/RFC5905.html](上游原文/文档/RFC5905.html) 第 7.3 节 “Packet Header Variables” 原文：“The NTP packet header consists of an integral number of 32-bit (4 octet) words in network byte order. The packet format consists of three components: the header itself, one or more optional extension fields, and an optional message authentication code (MAC).”
- 同节续：“The optional extension fields are used by the Autokey public key cryptographic algorithms described in [ RFC5906 ]. The optional MAC is used by both Autokey and the symmetric key cryptographic algorithm described in this RFC.”
- 报头字段：`LI | VN | Mode | Stratum | Poll | Precision`、`Root Delay`、`Root Dispersion`、`Reference ID` 与四个时间戳字段。
- 第 7.4 节列出 Kiss-o'-Death 报文；附录状态代码含 `A_NONE`/`A_OK`/`A_ERROR`/`A_CRYPTO` 与 `X_STALE`/`X_ERROR`/`X_NKEY`。
- 机制结论：未启用 MAC（对称密钥或 NTS）时，任何能到达 UDP/123 的对端都可影响客户端的偏移与 stratum 选择；Kiss-o'-Death 可主动降低客户端采样频率。

### 2. chrony 实现：时间源、认证与访问控制

- [chrony/conf.c](上游原文/chrony/conf.c) 第 770、741 行分别解析 `server` 与 `pool`（`parse_source(p, command, 1)`）；第 655 行解析 `keyfile`（`parse_string(p, &keys_file)`）。
- 同文件第 596/633 行解析 `allow` 与 `deny`（`parse_allow_deny(p, ntp_restrictions, 1/0)`），第 671 行解析 `makestep`（`parse_makestep(p)`），第 598 行解析 `authselectmode`。
- [chrony/examples/chrony.conf.example3](上游原文/chrony/examples/chrony.conf.example3) 第 86–97 行：“If you want to enable NTP authentication with symmetric keys, you will need to uncomment the following line and edit the file to set up the keys.” 对应 `! keyfile /etc/chrony.keys`。
- 同文件 NTS 部分：“If you specify an NTP server with the `nts` option to enable authentication with the Network Time Security (NTS) mechanism, or enable server NTS with the `ntsservercert` and `ntsserverkey` directives below, the following line will allow the client/server to save the NTS keys and cookies”，对应 `ntsdumpdir /var/lib/chrony`。
- [chrony/examples/chrony.keys.example](上游原文/chrony/examples/chrony.keys.example)：“It should be readable only by root and the user under which chronyd is running.”
- 同文件警告：“Don't use the example keys! It's recommended to generate random keys using the `chronyc keygen` command.” 文件中示例键为 MD5/SHA1/AES128/AES256 格式；本库不复制任何真实密钥，密钥值一律用 `<NTP_KEY>` 占位。
- [chrony/ntp_auth.c](上游原文/chrony/ntp_auth.c) 的 `NAU_CheckResponseAuth()`：“The authentication must match the expected mode”。
  - 对称密钥分支要求 `info->auth.mac.key_id == instance->key_id` 且 `check_symmetric_auth(response, info)` 为真。
  - NTS 分支调用 `NNC_CheckResponseAuth()`。
  - `NAU_CheckRequestAuth()` 对 `NTP_AUTH_NONE` 直接放行、对 `NTP_AUTH_MSSNTP` 注释为“MS-SNTP requests are not authenticated”，对 `NTP_AUTH_MSSNTP_EXT` 返回 0。
- 配置 `keyfile` 同时配合 `authselectmode` 与 `allow`/`deny` 才能限定谁可同步、谁可提供时间。
- [chrony/ntp_core.c](上游原文/chrony/ntp_core.c) 的 `parse_packet()`（第 1545 行起）先校验 `length < NTP_HEADER_LENGTH || length % 4U != 0` 与版本范围，再按 `info->version <= 3` 把头部之后全部视为 MAC，v4 再解析扩展字段与认证模式。
- `NCR_ProcessRxKnown()`（第 2530 行起）按 `info.mode` 与实例 `inst->mode` 决定是否处理报文，决定伪造包能否进入选源流程。

### 3. 时间偏移的下游影响

- Kerberos：票据有效期与 authenticator 时间戳依赖客户端与 KDC 时钟一致；偏移超过现场 `clockskew` 阈值会导致 `Clock skew too great` 类认证失败，具体阈值按 `krb5.conf` 与实现写卡时核对。反向场景是允许的时间窗内重放窗口被放大。
- 日志时间线：NTP `step` 造成时钟跳变会打乱本机 syslog、审计与 SIEM 的事件顺序；`slew` 平滑调整不产生跳变但会在跨越窗口时缓慢偏移。多主机关联时，偏移方向与大小比绝对时间更重要。
- TLS / X.509：证书 `notBefore`/`notAfter` 校验、OCSP/CRL 有效期判断及签名时间戳验证依赖本地时钟；时钟被拨到证书有效期之外会产生“证书尚未生效/已过期”类误报，且可绕过基于时间窗的短期凭据校验。
- 选源与降级：`local` 指令与 stratum 降级、单一时间源、无认证的 `pool` 都会扩大偏移面；`makestep` 允许启动时大步纠正，但缺失上限约束会放大异常源的跳变影响。

### 4. 加固配置核对表

| 目标 | 核对项 | 依据 |
| --- | --- | --- |
| 时间源数量 | 至少两个独立来源，避免单一 `<NTP_SOURCE_IP>` 决定全网时钟 | `conf.c` 的 `server`/`pool` 解析 |
| 源认证 | 每个来源启用 `nts` 或对称 `key`，`keyfile` 仅授权用户可读 | `chrony.conf.example3`、`chrony.keys.example`、`NAU_CheckResponseAuth()` |
| 访问限制 | `allow`/`deny` 限定客户端网段，`cmdport` 不对非管理网段开放 | `conf.c` 的 `parse_allow_deny()` |
| 跳变控制 | `makestep` 限启动窗口与阈值，避免运行中无约束 `step` | `conf.c` 的 `parse_makestep()` |
| 本地降级 | `local` 指令与 stratum 配置需显式登记，避免失联后自认权威 | `conf.c` 的 `parse_local()` |
| 密钥轮换 | 用 `chronyc keygen` 生成随机 `<NTP_KEY>`，禁止复用示例键 | `chrony.keys.example` |

### 5. 取证时间线核对

- 采集顺序：先记录 `chronyc tracking` 与 `chronyc sources -v`，再导出设备 syslog、认证失败日志与证书校验报错，避免核对动作改变时钟状态。
- 对齐维度：按主机记录 `Last offset`、偏移方向、跳变时刻（step/slew）、Kerberos 认证失败时刻与 TLS 报错时刻是否同源同向。
- 多主机判据：若多个主机在同一窗口出现同向偏移，优先核查共同上游时间源与网络路径；单机偏移优先核查本机配置与虚拟机时钟同步。
- 证据边界：本页未启动 chronyd、未解析真实时间源、未生成或使用对称密钥；所有配置结论为静态摘录。

### 6. 与相邻时间/协议攻击面的区分

- 时间偏移与 NTP 反射放大不同：前者关注客户端选源与认证，后者关注服务端 UDP/123 放大与访问控制；两者可共用 `allow`/`deny` 加固但检测信号不同。
- `chronyc` 的 `cmdmon` 管理通道与 UDP/123 时间通道分离，核对时分别验证来源网段。
- PTP（IEEE 1588）与硬件时间戳不经过 NTP 选源流程，但会改变系统时钟基线；混合部署时先标明主时间源。
- 使用 `<NTP_SOURCE_IP>` 作为占位符，不在文档中写真实公网时间服务器地址或共享密钥。

## 检测观测与核对清单

- 配置核对：`chronyc tracking`（System time、Last offset、RMS offset、Stratum、Leap status）。
- 选源核对：`chronyc sources -v`（M/S、Stratum、Offset、Reach、LastRx）、`chronyc authdata`（认证模式与密钥 ID）；字段含义与版本差异写卡时核对。
- 认证核对：每个 `server`/`pool` 条目是否带 `nts` 或对应对称 `key` 选项；`keyfile` 权限是否为仅 root/chrony 用户可读。
- 访问核对：是否存在未登记 `allow` 网段；`cmdport`/`port` 是否对非管理网段开放。
- 网络侧信号：来自非授权 `<NTP_SOURCE_IP>` 的 UDP/123 响应或 Kiss-o'-Death、异常 `Stratum` 与 `Root Delay`、同一时段多主机同向偏移、偏移幅度与 Kerberos/TLS 报错时间重合。
- 时间线核对：对比 NTP 偏移变化与主机时钟跳变、认证失败、证书校验失败三类事件；跨越 leap second 或计划内维护窗口需先排除。
- 误报边界一：上游 `chrony.keys.example` 中的示例键仅是格式说明，不能部署；公网 NTP 池在隔离环境不可达属正常。
- 误报边界二：虚拟机时钟与宿主机同步、PTP 硬件时间戳会改变偏移基线；仅凭 `Stratum` 数值不能判定时间源可信。
- ATT&CK ID：写卡时核对（本批未逐条映射 technique ID）。

## 来源与许可

- 来源：mlichvar/chrony（https://github.com/mlichvar/chrony），固定提交 `484d5c507665f6f69fe7892431328c47bcc2315a`，许可 GNU GPL v2（[上游原文/chrony/COPYING](上游原文/chrony/COPYING)）。
- 来源：IETF RFC 5905（https://www.rfc-editor.org/rfc/rfc5905.html），许可见 RFC 文档版权条款。
- 取得时间：2026-12-24；GPL 上游独立归档，不并入自写 MIT 内容。
- 适用条件：仅作时间源配置与认证机制核对；不复制示例密钥中的真实值，不执行对外部时间服务的探测或伪造；现场部署版本与指令支持情况按厂商/发行版手册复核。
- 证据状态：静态摘录。
