# z/OS 网络入口检测观测映射（R-DEEP-163）

适用系统与版本：IBM z/OS 及 z/OS Communications Server（VTAM/APPN、TN3270E、AT-TLS/PAGENT、OMVS/FTP、z/OS Connect EE；SMF 记录类型、子类型与日志格式按现场版本核对） ｜ 权限与前提：只读核对 SMF 转储、通信服务器日志、PAGENT/安全日志与配置快照；不修改 AT-TLS 策略、不刷新 PAGENT、不启停 FTP/TN3270E/z/OS Connect 服务 ｜ 完整命令：见 [TN3270与AT-TLS核查](../命令卡/TN3270与AT-TLS核查.md) 与 [SMF审计检测映射](SMF审计检测映射.md) ｜ 预期输出或字段样例：监听端口与作业名、连接来源 IP/端口、AT-TLS 策略名与 TLS 版本/套件、证书标签/指纹、FTP 登录与传输记录、SAF 授权与登录返回码 ｜ 失败或空结果判据：SMF 类型未启用、通信日志未归档或 syslog 未收集属覆盖缺口；无连接记录不代表无扫描；日志字段偏移随 z/OS CS 版本变化，写卡时按现场手册核对 ｜ 对应事件与日志字段：SMF Type 80/81 等 SAF 安全记录、z/OS CS TCP/IP 与服务器相关 SMF 记录（类型写卡时核对）、PAGENT/TN3270E/FTP/z/OS Connect 作业日志；`<LOG_PATH>`、`<EVENT_ID>`（记录类型/子类型写卡时核对） ｜ 来源与许可：IBM z/OS Communications Server 与 RACF 公开文档口径；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 RED-HANDOFF 条目 `R-DEEP-163`，与只读核查卡 [TN3270与AT-TLS核查](../命令卡/TN3270与AT-TLS核查.md) 配对；不重复通用网络检测卡，只补充 z/OS 通信入口特有对象与字段。所有观测与规则均为文档核对结果，未在真实大型机采集日志。

## 1. 覆盖对象与入口

| 对象 | 入口/配置线索 | 主要观测源 |
| --- | --- | --- |
| VTAM/APPN | `SYS1.VTAMLST` major node/APPL 定义、VTAM 启动与活动会话 | VTAM 日志、SMF、操作员显示命令输出（写卡时核对） |
| TN3270E | TN3270E 服务器监听端口（默认 23 或自定义）、LU 映射、TLS/AT-TLS 覆盖 | TN3270E 作业日志、TCP/IP 连接与 SMF、AT-TLS 日志、SAF 登录记录 |
| AT-TLS/PAGENT | 策略文件（TTLS 规则）、密钥环/证书标签、PAGENT 启停与加载状态 | PAGENT 日志、`NETSTAT TTLS` 输出、TLS 握手失败/证书错误记录 |
| OMVS/FTP | RACF `USER` OMVS 段与 `BPX` profile、FTP 服务配置与作业日志 | RACF/SMF Type 80、FTP 日志、文件系统/登录审计 |
| z/OS Connect EE | Liberty/服务监听端口、TLS 配置、SAF/用户注册表认证、API 暴露 | 运行时日志、HTTP 访问日志、SMF/安全日志、`NETSTAT PORT` |

## 2. 字段映射

| 来源 | 事件/记录（写卡时核对） | 关键字段 | 用途 |
| --- | --- | --- | --- |
| SAF/RACF（SMF Type 80/81 等） | 登录、资源授权检查、管理命令与属性变更 | `SMFID`/`SYSID`、时间、`UserID`、组、资源类/资源名、访问意图、返回码/原因码、终端/来源 IP | 认证失败后成功、非授权资源访问、高权限变更、匿名/默认账号使用 |
| 通信服务器 TCP/IP 相关 SMF | 连接/端口/统计类记录（类型与子类型按现场版本手册核对） | 本地/远程地址与端口、作业名、时间、字节/连接状态 | 外部连接异常、端口扫描探测、异常流量与连接峰值 |
| TN3270E/AT-TLS/FTP 作业日志 | 会话启动/结束、TLS 握手失败、证书/策略错误、FTP 登录与传输 | 时间、连接 ID、策略名、TLS 版本/套件、证书标签、用户、返回码 | 明文/弱 TLS 线索、匿名 FTP、异常来源与传输 |
| PAGENT 日志 | 策略加载/刷新失败、配置错误 | 时间、策略文件、规则名、错误码 | 策略未生效或回落明文导致的入口暴露 |
| z/OS Connect EE 日志 | HTTP 访问、TLS、认证与授权失败、服务启动 | 时间、来源 IP、路径/服务、授权 ID、状态码、TLS 信息 | API 探测、异常来源、认证失败与暴露面变更 |

## 1.1 采集与归一化流程

1. 确认观测面：记录 TCP/IP 栈过程名 `<TCPIP_PROC>`、TN3270E/FTP/z/OS Connect 启动作业名、PAGENT 策略文件与 SMF 记录类型是否启用。
2. 只读采集：按 [TN3270与AT-TLS核查](../命令卡/TN3270与AT-TLS核查.md) 获取 `NETSTAT PORT`/`CONN`/`TTLS` 快照；从 SMF 转储（见 [SMF采集与留存](../检查卡/SMF采集与留存.md)）提取安全与通信相关记录；收集通信服务器、PAGENT 与 z/OS Connect 日志到 `<EVID_DIR>`。
3. 归一化：统一时间为 UTC（记录源时区与 `<CLOCK_SKEW_SEC>`），将来源 IP/端口、目标端口、用户 ID、作业名、策略名、TLS 版本/套件、证书标签、返回码映射为统一字段；内部地址用私网/文档网段占位。
4. 基线与关联：建立批准监听端口、允许来源网段、证书轮换窗口、维护窗口与扫描授权清单；把入口事件与 SAF 登录/授权事件按时间窗、用户与来源地址关联。
5. 输出：仅生成聚合统计与脱敏事件摘要，保留原始日志哈希与采集时间；日志缺失、采样不完整或字段未对齐时标记覆盖缺口。

## 2.1 入口与事件关联方式

| 关联场景 | 关联键 | 说明 |
| --- | --- | --- |
| 外部连接 → 登录尝试 | 来源 IP、时间窗、终端/端口 | 通信日志与 SAF Type 80/81 关联，判断失败后成功或匿名访问 |
| 端口探测 → 监听变化 | 目标端口、作业名、策略名 | `NETSTAT PORT` 快照差异与连接失败日志关联，识别新增未登记入口 |
| AT-TLS 握手失败 → 策略变更 | 策略名、证书标签、时间 | PAGENT 日志与变更工单、证书到期时间关联，区分轮换与配置错误 |
| FTP 传输 → 账号行为 | 用户 ID、来源 IP、时间、数据通道端口 | 与批处理排程/业务基线对比，识别非排程或异常目标地址 |
| z/OS Connect 请求 → SAF 授权 | 来源 IP、路径/服务、授权 ID、状态码 | 识别非预期 API 来源、权限探测与授权失败 |

## 2.2 字段核对清单

- 时间：事件时间、采集时间、源时区/UTC 偏移、SMF 记录时间与日志时间是否一致。
- 网络：来源 IP（占位）、来源端口、目标 IP、目标端口、协议、连接 ID/会话 ID、字节数与连接状态。
- 身份：SAF 用户 ID/组、FTP 用户、z/OS Connect 授权 ID、OMVS UID/GID 映射线索。
- 策略与 TLS：AT-TLS 规则名、TLS 版本、密码套件、证书主题/标签、校验结果、PAGENT 加载状态。
- 结果：允许/拒绝、返回码/原因码、认证失败次数、作业名（`TCPIP`/`TN3270`/`FTPD`/Liberty 等）。
- 工单：`<TICKET_ID>`、维护窗口、授权扫描源 `<TEST_HOST_IP>` 与扫描时间窗。

## 3. 规则方向

1. **异常外部访问与探测**：同一来源短时间访问多个 z/OS 入口端口或高频握手失败；TN3270E/FTP/z/OS Connect 出现非批准网段来源；非工作时间首次出现的连接。关联 `NETSTAT PORT`/`CONN` 快照与通信日志。
2. **明文与弱 TLS 暴露**：AT-TLS 策略加载失败/刷新失败后握手失败骤增；允许的 TLS 版本过低或弱套件；证书即将/已经过期或主题与主机不匹配；FTP 控制通道出现未加密登录尝试（若日志含明文 FTP 认证失败）。
3. **认证与身份异常**：FTP 匿名登录或匿名上传；重复认证失败后成功；OMVS 账号映射异常（如普通账号获得 UID=0 或共享 daemon 账号）；z/OS Connect EE 非预期授权 ID 访问高敏感 API。
4. **配置与监听变更**：TN3270E/TCPIP 新增未登记监听端口；PAGENT 策略文件或 FTP/TN3270E 配置在非变更窗口修改；z/OS Connect 服务新增或端口暴露变化；VTAM APPL 定义新增外部可访问入口。
5. **数据外流线索**：非排程时段大流量 FTP 数据通道传输、异常目标地址或多次重试；与登录账号的业务角色不符（需结合业务基线）。

## 3.1 检测断言示例（伪代码，非可执行规则）

```text
# 示例：核对新出现的监听入口（输入为两次 NETSTAT PORT 快照解析结果）
IF port in current_ports AND port not in approved_ports
   AND job_name not in approved_jobs:
    emit "unapproved_listener" (port, job_name, first_seen, ticket_id)

# 示例：AT-TLS 策略加载失败后出现明文/握手异常
IF pagent_log has "policy_load_failed" WITHIN 15m
   AND tls_handshake_failure_count > baseline:
    emit "tls_policy_degradation" (policy_name, failure_count, source_ips)

# 示例：FTP 匿名或失败后成功
IF ftp_event.auth_result == "anonymous" OR
   (failed_login_count >= 5 AND success WITHIN 10m FOR SAME user, source_ip):
    emit "ftp_auth_anomaly" (user, source_ip, result, ticket_id)
```

上述断言只是检测逻辑说明，阈值、字段名与记录类型需按现场日志格式调整；所有聚合结果不得输出完整真实地址或凭据。

## 4. 误报与调优

- 授权漏洞扫描、合规抽测、负载均衡健康检查、LPAR 间/集群内部心跳、批处理 FTP 与软件发布会产生大量连接与握手记录；按源 IP/网段、作业名、维护窗口与工单号 `<TICKET_ID>` 建白名单。
- 证书轮换、PAGENT 策略刷新和系统升级会造成短期握手失败或策略日志增多，先核对变更记录再判定为暴露。
- 日志缺失、SMF 转储空窗、通信日志被覆盖或 syslog 未收集时属覆盖缺口，不能判为“无事件”；端口未监听时扫描无响应也不等于无风险（可能被前置防火墙拦截）。
- 规则阈值需按站点连接基线与时段分别建立，避免跨 LPAR 直接比较；所有字段偏移与 SMF 记录类型须写卡时对照现场手册确认。

## 4.1 ATT&CK 方向对照

| 方向 | 可能对应 ATT&CK（写卡时核对） | 本观测面证据 |
| --- | --- | --- |
| 网络服务发现/端口探测 | `T1046` Network Service Discovery | 多端口握手失败聚集、防火墙/通信日志拒绝记录 |
| 外部远程服务入口滥用 | `T1133` External Remote Services | TN3270E/FTP/z/OS Connect 非批准来源连接、认证成功 |
| 有效账户滥用 | `T1078` Valid Accounts | SAF 登录成功事件与来源/时间异常 |
| 账户权限变更 | `T1098` Account Manipulation | SMF 管理命令记录与入口使用变化关联 |

表中编号为方向对照，具体技术/子技术适用性与版本以当前 ATT&CK 数据核对；ATT&CK 对 z/OS 专用产品未必有专门条目，不强行映射。

## 5. 响应与复测核对清单

| 阶段 | 动作 | 证据/产出 |
| --- | --- | --- |
| 初判 | 核对工单、授权扫描窗口、变更记录与基线 | 事件摘要、来源/目标占位、时间线 |
| 复核 | 只读导出 `NETSTAT PORT/CONN/TTLS` 与相关 SMF/作业日志片段 | `NETSTAT` 快照、日志哈希、字段映射表 |
| 收敛 | 与负责人确认是否为批准业务、维护或扫描 | 误报/真实事件结论与判定依据 |
| 处置建议 | 仅给出配置/策略建议（如收紧来源、强制 TLS、禁用匿名、更新证书） | 建议项、影响范围、需走变更的步骤 |
| 复测 | 变更后在授权窗口重新只读核对入口与握手 | 前后对照与残余风险 |

响应过程不执行 `SETROPTS`、AT-TLS 刷新、FTP/TN3270E 停止或防火墙绕过等修改动作；如确需变更，另走变更审批。

## 6. 留存与脱敏

- 网络入口日志与安全日志按现场留存与合规要求归档；转储与归档文件记录时间范围与完整性校验，避免覆盖造成空窗。
- 对外材料只保留占位地址、端口与聚合计数；真实 IP、证书序列号、用户与系统标识不进入文档正文。
- 未取得日志的类型或时段标记「未核实」，不用其他来源推断补齐。

## 7. 来源与许可

- 来源：IBM z/OS Communications Server 公开文档（TCP/IP、AT-TLS/PAGENT、TN3270E、FTP、z/OS Connect EE）与 IBM z/OS Security Server RACF 文档口径；库内 [TN3270与AT-TLS核查](../命令卡/TN3270与AT-TLS核查.md)、[SMF审计检测映射](SMF审计检测映射.md)；待办来源 `RED-HANDOFF.md` 条目 `R-DEEP-163`。
- 版本与取得时间：按公开手册通用口径核对，IBM Documentation 返回 HTTP 403，上游原文未取得；未在真实大型机验证；取得时间 2026-12-24。
- 许可：IBM 文档与产品名称归 IBM 所有，按公开引用口径核对；本映射补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 环境的只读网络审计与检测设计；不修改通信配置、策略或服务；具体 SMF 类型、字段偏移与日志路径以现场版本手册核对。
- 证据状态：文档核对。
