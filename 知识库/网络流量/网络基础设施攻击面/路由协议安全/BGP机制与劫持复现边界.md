# BGP 机制与劫持复现边界（R-DEEP-106）

范围：按 RFC 4271 核对 BGP-4 会话建立、路径属性与决策过程；按 RFC 2385/5925 核对外部会话的 TCP MD5 与 TCP-AO 保护差异；说明前缀劫持与路由泄露的机制边界、隔离实验环境要求与案例核对口径。本页不连接任何公网对等体，不向真实自治系统或前缀发布路由；拓扑示例只使用 RFC 5737 文档网段与占位 AS 号。

## 机制与材料拆解

### 1. 会话与报文基础

- BGP-4 运行在 TCP/179 之上；RFC 4271 第 4.2 节说明 TCP 连接建立后双方先发送 OPEN 报文，若 OPEN 可接受再回 KEEPALIVE 确认。OPEN 字段包含 Version、My Autonomous System、Hold Time、BGP Identifier 与可选参数。
- 第 8 节描述有限状态机（FSM）：Idle、Connect、Active、OpenSent、OpenConfirm、Established；会话属性含 ConnectRetryCounter、ConnectRetryTimer、HoldTimer、KeepaliveTimer 等。仅处于 Established 且协商通过的邻居才会处理 UPDATE。
- 路由更新以 UPDATE 报文携带 NLRI 与路径属性；第 9.1.4 节说明长度更长的前缀是更具体的路由（more specific），更长前缀与较短前缀形成重叠关系——这也是子前缀劫持在转发层面抢占流量的基础之一。

### 2. 路径属性与决策过程

- AS_PATH（第 5.1.2 节）是 well-known mandatory 属性，记录路由经过的自治系统，由 AS_SEQUENCE 或 AS_SET 组成；向内部对等体通告时不修改，向外部对等体通告时按规则追加本地 AS。
- NEXT_HOP（第 5.1.3 节）是 well-known mandatory 属性，定义到达 UPDATE 所列目的地的下一跳地址；向内部对等体与本地发起路由的取值规则不同，写卡时应按原文逐项核对。
- MULTI_EXIT_DISC（第 5.1.4 节）是可选非传递属性，四字节无符号度量，用于同一邻居 AS 的多个出入口比较，数值越小越优先；从邻居 AS 收到的 MED 不得继续传播给其他邻居 AS。
- LOCAL_PREF（第 5.1.5 节）是 well-known 属性，内部对等体 UPDATE 必须携带；数值越高越优先，且不得发送给外部对等体（联邦场景除外）。
- 第 9.1 节的决策过程是概念模型：第一阶段按本地策略计算路由偏好度，第二阶段对同偏好路由按顺序打破平局，第三阶段把 Loc-RIB 中的路由按策略安装到 Adj-RIBs-Out。第 9.1.2.2 节给出的平局顺序包括：最短 AS_PATH、最小 ORIGIN、最低 MED（仅同一邻居 AS 比较）、优先 EBGP、最低到 NEXT_HOP 的内部代价、最低 BGP Identifier、最低对等体地址；实现可以不同但要表现相同外部行为。
- 第 9.3 节提醒：若新路由的 AS_PATH 中出现本地 AS，不能视为优于其他路由，否则可能形成环路。

### 3. 路径属性与选路核对速查

| 属性 | 类别 | 携带方向 | 选路影响 | 核对要点 |
| --- | --- | --- | --- | --- |
| ORIGIN | well-known mandatory | 每条 UPDATE | 平局阶段数值越小越优先 | 区分 IGP/EGP/INCOMPLETE，防伪造源类型 |
| AS_PATH | well-known mandatory | eBGP 追加 AS_SEQUENCE | 平局阶段最短优先 | 检查首 AS、重复 AS、异常 AS_SET 与 prepend |
| NEXT_HOP | well-known mandatory | 按内外对等体规则改写 | 决定内部代价与转发下一跳 | 防止指向不可达或异常接口地址 |
| MED | optional non-transitive | 同邻居 AS 比较 | 同邻居 AS 时越小越优先 | 不跨邻居 AS 比较；缺省视为最低值 |
| LOCAL_PREF | well-known | 仅 iBGP 携带 | 数值越高越优先 | 外部收到的 LOCAL_PREF 应忽略 |
| COMMUNITY | optional transitive（RFC 1997） | 依策略传递 | 通过策略影响本地偏好 | 追踪策略标签与泄漏边界 |

- 路由反射、联盟与路由服务器会改变 AS_PATH 与下一跳呈现方式，读数前先确认拓扑角色；表中标准属性来自 RFC 4271，COMMUNITY 仅作概念提示，写卡时另核对 RFC 1997 原文。
- 第 9.1.4 节说明重叠路由（NLRI overlap）总呈子集关系；更长前缀更具体，这会放大“更具体前缀劫持”的影响，但也可能只是合法的子网划分或流量工程，需要结合所有权记录判断。

### 4. 会话保护：TCP MD5 与 TCP-AO

- RFC 2385 第 2 节规定受保护连接每个 TCP 段携带 16 字节 MD5 摘要，输入依次为 TCP 伪首部、排除选项且校验和置零的 TCP 首部、TCP 数据与双方共享密钥。校验失败必须丢弃该段且不回包；该选项没有协商机制，是否启用由站点策略决定。
- RFC 5925 第 1 节指出 TCP MD5 使用简单带密钥哈希、缺乏密钥管理与算法灵活性，因此定义 TCP-AO 取代它：支持更强哈希、长连接重放保护、密钥轮换协调，并兼容 IPv6。原文：“TCP-AO obsoletes TCP MD5, although a particular implementation may support both mechanisms for backward compatibility. For a given connection, only one can be in use.”
- TCP-AO 的边界（第 1.2/1.3 节）：它不是完整的带内密钥管理，仍需要外部密钥管理；不能把已建立的 TCP MD5 连接在线迁移到 TCP-AO；也不能代替 IPsec 的保密性能力。
- 运维核对：会话两端算法、密钥 ID、密钥、角色与重放窗口参数必须匹配；只在一端启用 MD5/TCP-AO 会导致 OPEN 前 TCP 段被丢弃，表现为会话无法建立或反复重连，而非 BGP Notification 明确报认证错误。

### 5. 前缀劫持与路由泄露的机制区分

- 前缀劫持（prefix hijack）：非授权自治系统对外通告自己无权源起的地址前缀，常见形式是通告更具体前缀、伪造源 AS 或伪造 AS_PATH。由于 BGP-4 默认不验证源 AS 授权，且最长前缀匹配优先，流量可能被引向劫持者；即使上游按 RPKI/IRR 过滤，也取决于部署覆盖范围。
- 路由泄露（route leak）：本意是正常发布某条路由，但把从一类对等体学到的路由错误导出给另一类对等体（例如把上游/对等体路由泄露给其他上游或对等体），放大传播范围并可能导致大量重路由或环路。它不一定涉及伪造前缀，因此 RPKI ROV 不能单独覆盖，需要结合 IRR/AS-SET 过滤、bogon 过滤、AS_PATH 长度与对等体关系检查。
- 两者共同点：都依赖 BGP 的策略信任而非加密身份；会话保护（MD5/TCP-AO）只防止 TCP 段伪造，不能阻止已建立会话的对等体发送错误路由。

### 6. 隔离复现边界与案例口径

- 隔离环境：只在自建虚拟机/容器网络命名空间或专用实验设备中搭建，至少包含两个 AS（例如本地 AS `<AS_LOCAL>` 与邻居 AS `<AS_TRANSIT>`），用 FRRouting、BIRD 或开放网络模拟器完成；所有接口地址取自 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`，不使用任何真实公网前缀或真实对等体地址。
- 禁止项：不向公网 BGP 对等体、路由服务器、IXP 或真实上游发送 OPEN/UPDATE；不注册或抢注真实 IRR 对象；不向公网 RPKI 仓库提交对象；不在生产网复用实验 AS 号与密钥。
- 观察项：实验内只记录邻居状态、UPDATE 中的前缀/AS_PATH/NEXT_HOP/MED/LOCAL_PREF、FIB 变化与 RPKI 校验状态；用抓包或 BMP 导出核对“通告了什么”与“安装了哪条路由”。实验结束拆除虚拟链路并清理临时邻居配置。
- 案例边界：本页不复述未经原始报告核对的时间线、AS 号或前缀数量；写卡时只引用公开事后报告、RIR/NOG 分析或路由收集器的原始记录，明确区分“来源报告”与本机实验结果。原文事件名、责任方与影响范围在回填前必须逐项核对。
- 与相邻主题区分：源验证与 RTR 校验见 [RPKI 与 ROV 校验配置拆解](RPKI与ROV校验配置拆解.md)；IGP 邻接与认证见 [OSPF 与 IS-IS 认证及 LSDB 机制](OSPF与ISIS认证及LSDB机制.md)。

| 复现项 | 隔离环境做法 | 明确禁止 | 证据落点 |
| --- | --- | --- | --- |
| 前缀劫持 | 自建 `<AS_ORIGIN>` 与 `<AS_HIJACK>` 发布 `198.51.100.0/24` 及其更具体前缀 | 不在公网发布任何真实或文档前缀 | UPDATE 抓包、BMP/日志、受影响路由表 |
| 路由泄露 | 用 `192.0.2.0/24` 模拟客户/对等体/上游三类关系 | 不连接公网 IXP、路由服务器或上游 | 邻居导出策略配置、AS_PATH 与传播范围 |
| 会话保护 | 在实验邻居上分别启用 MD5 与 TCP-AO | 不在生产会话上混用或单端改密钥 | OPEN 前后 TCP 段、认证失败日志 |
| 案例引用 | 只引用原始事后报告或路由收集器记录 | 不复述未核对的 AS 号、前缀与时间线 | 来源 URL、取得日期、报告原文摘录 |

## 检测观测与核对清单

- 会话层信号：邻居从 Established 掉回 Idle/Active、Hold Timer 超时、TCP 179 连接重置、OPEN 参数不匹配（版本、AS 号、Hold Time、能力）、认证不匹配造成的握手无响应、同一邻居频繁建连。
- 路由更新信号：本组织前缀出现未授权的更具体路由、源 AS 变化、AS_PATH 异常变长或出现重复 AS、异常 AS_SET、首 AS 与预期对等体关系不符、MED/LOCAL_PREF 突然翻转导致选路变化、大规模新增/撤销前缀。
- 路由泄露信号：从客户/对等体收到本应只来自上游或全网的大量前缀、某邻居前缀数远超基线、AS_PATH 中第一次出现的 AS 与对等体关系不一致、路由策略变更后多邻居同时变更。
- 基础设施与日志字段：路由器 BGP 日志中的邻居地址、AS 号、状态迁移、Notification 错误码/子码、UPDATE 计数；BMP、sFlow/NetFlow、Netconf/CLI 配置变更审计；RPKI 校验状态（Valid/Invalid/NotFound）与 RTR 会话状态；IRR 对象与 RPKI ROA 差异。
- 误报边界：正常的流量工程（AS_PATH prepend、MED/LOCAL_PREF 调整）、新申请前缀尚未同步到 RPKI/IRR、双归属故障切换、维护窗口、路由聚合导致前缀数变化、graceful restart 期间的短暂撤销，都可能产生类似信号；应结合变更工单、基线时间窗与多源数据判断。
- 核对流程：先确认告警前缀所有权与预期源 AS，再比对邻居配置、过滤策略、RPKI/IRR 记录与抓包/BMP 证据；对实验复现，逐条对应“本地配置改动—UPDATE 报文—FIB/校验状态”三段证据。
- 关联观测：[路由协议与分段绕过检测](../../防守检查命令卡/路由协议与分段绕过检测.md)、[网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 来源与许可

- 来源：IETF RFC 4271（BGP-4）、RFC 2385（TCP MD5 Signature Option）、RFC 5925（TCP Authentication Option），https://www.rfc-editor.org/ ，许可见 RFC 文档版权条款；官方 HTML 快照与 SHA-256 见 [上游原文清单](上游原文/README.md)。
- 取得时间：2026-12-24。
- 适用条件：仅作协议机制与隔离复现边界说明；不提供对真实第三方网络或公网对等体的攻击步骤，示例仅使用文档网段与占位 AS 号；实际设备对 TCP-AO 的支持与命令语法写卡时按厂商版本核对。
- 证据状态：文档核对（字段、决策顺序与安全限制均已对照归档 RFC，未在实验环境运行 BGP 实例）。
