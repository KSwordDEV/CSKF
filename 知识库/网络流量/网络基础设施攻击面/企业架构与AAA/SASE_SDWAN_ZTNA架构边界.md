# SASE / SD-WAN / ZTNA 架构边界：策略执行点、控制面与隧道/身份绑定（R-DEEP-117）

- 范围：SASE（Secure Access Service Edge）融合架构下的 SD-WAN、SWG、CASB、ZTNA 能力边界，聚焦 NIST SP 800-207 的逻辑组件（PE/PA/PEP）、控制面与数据面分离，以及 ZTNA/SDP 中 tunnels 与身份/会话的绑定关系；以 CSA SDP 1.0 官方落地页与 OpenZiti 开源文档为可核验锚点，给出策略执行点审计、检测观测字段与误报边界。
- 与已有材料的关系：网络准入侧见 [NAC 与 802.1X 机制](NAC与8021X机制.md)，运维通道侧见 [堡垒机与 PAM 运维路径](堡垒机与PAM运维路径.md)，AAA 日志字段见 [AAA 与管理面日志检测映射](../../防守检查命令卡/AAA与管理面日志检测映射.md)；本目录 [上游原文清单](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 已归档本卡引用的全部上游文件。
- 安全边界：仅作架构与静态文本核对，不在真实 SASE PoP、SD-WAN 控制器、ZTNA 代理或第三方生产网络执行策略变更、隧道探测或身份伪造；文中示例域名 `acme.example.ziti` 为上游文档原有示例，示例网段 `10.0.0.0/8` 与 192.0.2.0/24 仅作结构说明，占位符统一 `<IDENTITY>`、`<SERVICE>`、`<EDGE_ROUTER>`、`<ZONE>` 等尖括号写法，不含真实凭据、令牌或目标地址。导入与检索本文不执行代码。
- 证据状态：`静态摘录`（逐条对照 NIST SP 800-207 官方 PDF 正文提取快照、OpenZiti 官方文档固定提交与 CSA SDP 1.0 官方落地页；未部署 SASE/SD-WAN/ZTNA 环境，未运行隧道或策略验证）。

## 机制与材料拆解

### 1. NIST SP 800-207 的逻辑组件：PE、PA 与 PEP 的职责切分

[NIST-SP-800-207.html 第 656–664 行（PDF 第 18 页，§3 开头）](上游原文/文档/NIST-SP-800-207.html) 给出核心关系：

> "From Figure 1, the policy decision point (PDP) is broken down into two logical components: the policy engine and policy administrator (defined below). The ZTA logical components use a separate control plane to communicate, while application data is communicated on a data plane (see Section 3.4)."

同文件第 669–701 行（PDF 第 18–19 页）逐项定义三个组件，摘录关键句：

- **Policy engine (PE)**（第 669–675 行）："responsible for the ultimate decision to grant access to a resource for a given subject"，输入包含企业策略与 CDM/威胁情报等外部来源，送入信任算法作出 grant/deny/revoke 决策；"The policy engine makes and logs the decision (as approved, or denied), and the policy administrator executes the decision."
- **Policy administrator (PA)**（第 676–693 行）："responsible for establishing and/or shutting down the communication path between a subject and a resource (via commands to relevant PEPs)"；可生成会话级认证与 token/credential；批准后 "configures the PEP to allow the session to start"，拒绝或撤销前批准时 "signals to the PEP to shut down the connection"；PA 与 PEP 的通信走控制面。
- **Policy enforcement point (PEP)**（第 694–701 行）："responsible for enabling, monitoring, and eventually terminating connections between a subject and an enterprise resource"，向 PA 转发请求并接收策略更新；它虽然是单一逻辑组件，但可拆成客户端侧（如笔记本上的 agent）与资源侧（如资源前的 gateway），也可由单一门户组件充当。

审计要点：决策（PE）、执行（PA）、数据面放行/阻断（PEP）三者是逻辑分工，同一台设备可能承担多个角色（第 842–849 行 §3.2 明确 "They do not necessarily need to be unique systems"，部分产品把 PE 与 PA 合为一个服务）。因此审计时不能只看“有没有 PEP”，必须核对 **决策日志、通道建立/撤销日志、数据面实际连接** 三者能否按同一会话 ID 关联。

### 2. 控制面与数据面分离：SASE/SD-WAN 与 ZTNA 的分界线

[NIST-SP-800-207.html 第 1117–1130 行（PDF 第 30 页，§3.4 Network/Environment Components）](上游原文/文档/NIST-SP-800-207.html)：

> "there should be a separation (logical or possibly physical) of the communication flows used to control and configure the network and application/service communication flows used to perform the actual work of the organization. ... The control plane is used by various infrastructure components ... to maintain and configure assets; judge, grant, or deny access to resources; and perform any necessary operations to set up communication paths between resources. The data plane is used for actual communication between software components. This communication channel may not be possible before the path has been established via the control plane."

第 1131–1154 行（§3.4.1）列出支撑 ZTA 的五项网络要求，其中两条直接决定 SASE/SD-WAN 的设计边界：

- **第 2 条（第 1135–1138 行）**："The enterprise must be able to distinguish between what assets are owned or managed by the enterprise and the devices’ current security posture. This is determined by enterprise-issued credentials and not using information that cannot be authenticated information (e.g., network MAC addresses that can be spoofed)." 即私网 IP、VLAN、MAC 或 SD-WAN 边缘的接入位置都不能单独当作身份。
- **第 4 条（第 1144–1151 行）**："Enterprise resources should not be reachable without accessing a PEP. Enterprise resources do not accept arbitrary incoming connections from the internet. Resources accept custom-configured connections only after a client has been authenticated and authorized." 同时注明例外："not all resources should be hidden this way; some network infrastructure components (e.g., DNS servers) must be accessible."

由此可区分三类常见架构语义：

| 架构 | 控制面做什么 | 数据面做什么 | 与 PEP 的关系 |
| --- | --- | --- | --- |
| SD-WAN | 控制器下发隧道/overlay 路由、链路 SLA 与分支策略 | 分支/边缘间封装转发用户流量 | 传统 SD-WAN 常先建全互联隧道再按路由转发，本身不等于按身份逐会话授权 |
| ZTNA / SDP | PA 依据 PE 决策下发会话通道参数（IP、端口、会话密钥等，见 NIST 第 875–877 行） | 仅经 PEP 的已批准通道传输应用数据 | 先认证授权、再建通道；资源默认不对未授权客户端可达 |
| SASE（融合） | 统一身份/策略平面协调 SD-WAN、SWG、CASB、ZTNA 策略执行点 | 就近 PoP 转发与检查，按策略分流至互联网/SaaS/内网 | 策略执行点分散在 PoP、分支与端点，须证明所有访问路径均受 PEP 约束 |

### 3. 部署形态与 CSA SDP 1.0 的位置

[NIST-SP-800-207.html 第 801–821 行（§3.1.2）](上游原文/文档/NIST-SP-800-207.html) 描述基于微分段的实现：由智能交换机/路由器、NGFW 或专用网关充当 PEP，管理这些设备的组件充当 PE/PA，并要求 PEP "are managed and should be able to react and reconfigure as needed to respond to threats or change in the workflow"（第 817–818 行）；仅用无状态防火墙拼凑微分段虽可行，但变更适应成本极高（第 819–821 行）。

[同文件第 822–840 行（§3.1.3 ZTA Using Network Infrastructure and Software Defined Perimeters）](上游原文/文档/NIST-SP-800-207.html) 把基于网络基础设施/overlay 的实现称为 SDP 方法："the PA acts as the network controller that sets up and reconfigures the network based on the decisions made by the PE"（第 833–835 行）；在应用层（L7）落地时最常见的模型即 [§3.2.1 设备 agent/网关模型（第 853–887 行）](上游原文/文档/NIST-SP-800-207.html)：本地 agent 转发请求给 PA，PA 转给 PE 评估，批准后 PA 通过控制面在 agent 与资源网关之间建立通信通道（可含 "an internet protocol (IP) address, port information, session key, or similar security artifacts"，第 875–877 行），工作流完成或安全事件触发时由 PA 终止连接（第 879–881 行）。第 884–886 行明确："For enterprises that heavily utilize cloud services, this is a client-server implementation of the Cloud Security Alliance (CSA) Software Defined Perimeter (SDP)"。§3.2.2 Enclave 模型（第 888–897 行）则把网关放在资源飞地边界，用于无法逐个直连网关的遗留系统。

CSA 侧可核对的官方信息见 [csa-sdp-v1.html 第 2、104 行](上游原文/文档/csa-sdp-v1.html)：页面标题 `SDP Specification v1.0`，`Released: 04/30/2014`，描述为 "This document outlines a Cloud Security Alliance (CSA) initiated protocol for the Software Defined Perimeter specification, and requests discussion and suggestions for improvements." **CSA SDP 1.0 PDF 全文未归档**（许可限制，详见 [上游原文/README.md 第 107 行](上游原文/README.md)），因此本卡不虚构其 Section/页码条款，只以 NIST 的引用与官方落地页事实为界。SASE 是架构融合概念而非单一 IETF 标准，[上游原文/README.md 第 109 行](上游原文/README.md) 已如实记录未取得可自由再分发的“CSA SASE 框架标准全文”；各厂商 SASE PoP、SD-WAN 隧道编排与 SWG/CASB API 字段一律「写卡时核对」。

### 4. 开源锚点：OpenZiti 的分层与“先有身份再有连接”

[software-architecture.md 第 8–26 行](上游原文/openziti-doc/docusaurus/docs/learn/software-architecture.md) 将系统分为 Fabric、Edge、SDKs、Clients 四层；仅用 Fabric 建网状网时原文直指缺口（第 23–26 行）："there will be a general lack of initiation-side security (i.e., anything can connect)"，"The Fabric is 'blind' to the concepts beyond its mesh network." 这正是“隧道可达”与“身份授权”不等价的源码级说明。

[同文件第 52–69 行（## Edge）](上游原文/openziti-doc/docusaurus/docs/learn/software-architecture.md) 给出补上身份层的方式：Edge 通过 `xctrl` 扩展点 "adds API Session/Session control and enforcement to the controller and router"，通过 `xweb` 暴露 Edge 管理与 Client REST API，通过 `xgress` 定义 `xgress_edge` 协议让 SDK 接入；第 71–80 行说明 SDK "do not directly interact with the Fabric"，而是经 Edge 完成注册、认证、服务发现与连接。

[overview.md 第 45–78 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/overview.md) 把认证授权到建连拆成八步：注册 → 主/次认证获 API Session token → 列服务与持续 Posture Checks → 请求特定服务的 Session（含可用 edge router 列表）→ 以 API Session token 连接目标 router → router 校验证书 → 以 Session token 请求 service 连接 → router 协调服务连接。第 113–124 行补充策略基于 `roleAttributes` 的 ABAC 模型，Posture Checks 的评估在 legacy 会话发生于 controller、在 OIDC 会话发生于各 router。

### 5. 隧道与身份的绑定、吊销与策略交集

[connection-security.md 第 6–15 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/connection-security.md) 区分五类连接：`control`（controller↔router，管理网络状态）、`link`（router 间 mesh）、`edge`（SDK↔router 的复用连接）、`controller APIs`（HTTPS/secure websockets）均为 mTLS 1.2+；`service` 承载在 `edge` 连接内，应用数据 "is end-to-end encrypted via libsodium public private key cryptography"。

绑定条件见 [connection-security.md 第 50–65 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/connection-security.md)：建立 `edge` 连接必须同时具备 "a valid API Session represented by a token"、"a valid x509 certificate associated with the supplied API Session" 与 "a target router"；第 69–83 行要求 `dial` / `bind` 还需对应服务与意图的 Session token，且 "Routers validate API Session tokens continuously"、"Should a Session become invalid at any point, any existing service connection that was established using the invalidated Session will be terminated"。

[sessions.md 第 191–203 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/sessions.md) 说明了级联失效："When an API Session is removed for any reason, all associated data is also removed. ... Removing a Session will also terminate any existing connections that used the security token associated with that Session"；第 14–27 行区分 OIDC 短时 JWT（`edge.oidc.accessTokenDuration` 默认 30 分钟、refresh token 默认 24 小时）与旧式 `zt-session` 不透明 UUID（legacy `sessionTimeout` 默认 30 分钟，见第 211–227 行）；第 43–65 行给出 OIDC 吊销的三种作用域（Identity / API Session / jti，`/edge/management/v1/revocations`）；第 249–259 行说明 Session 会在父 API Session 移除、策略改为拒绝或 Posture Checks 进入无效状态时被删除。这三类条件直接决定“身份失效后旧隧道是否仍能传数据”。

策略最小权限由三类策略交集决定：[policies/overview.mdx 第 8–41、43–75 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/authorization/policies/overview.mdx) 定义 Service Policy 的 **Dial（使用服务）与 Bind（提供服务）分离**、Edge Router Policy（哪些身份可用哪些 edge router）、Service Edge Router Policy（哪些服务可经哪些 edge router）；第 77–103 行给出 `#tag` 角色属性、`@id` 直列、`#all` 与 `allOf`/`anyOf` 语义（"No matter the semantic, any entities that are listed by `@id` will be included in the policy"）；第 105–118 行明确身份与服务必须至少有一台共同在线的 edge router 才能建连，`ziti edge policy-advisor services -q` 可用于只读诊断（第 120–141 行）。拦截代理侧见 [config-type-intercept-v1.md 第 3–9、28–49 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/config-store/config-type-intercept-v1.md)：`intercept.v1` 让 tunneler 充当服务代理并提供 DNS 名称服务，按 `addresses`（域名/通配符/IP 段）、`portRanges`、`protocols` 拦截本地出向流量；上游示例中的 `acme.example.ziti` 与 `10.0.0.0/8` 仅作格式演示，配置过宽会把本应显式授权的服务误纳入拦截。

## 检测观测与核对清单

### 信号与日志/事件字段

下表按“控制面 → 隧道/数据面 → 融合策略面”分层列信号；具体字段名以实际部署的控制器/网关日志字典为准（厂商字段「写卡时核对」）：

| 层面 | 观测信号 | 可关联字段（OpenZiti 文档语义 / 通用含义；厂商名「写卡时核对」） |
| --- | --- | --- |
| 身份与认证 | API Session 签发、MFA 质询未完成、令牌吊销、OIDC refresh | `identity`、`api_session_id`（legacy `id` / OIDC `z_asid`、`jti`）、`authQuery`、`auth_policies`、时间戳（[sessions.md](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/sessions.md) 第 87–97、191–193、55–62 行） |
| 策略决策（PE/PA） | Service/Edge Router/Service Edge Router Policy 变更、Dial/Bind 拒绝、Posture Check 由通过转无效 | `service`、`dial`/`bind` 意图、`roleAttributes`、`posture_check_state`、`edge_router`、决策结果 approve/deny/revoke（[NIST 第 674 行](上游原文/文档/NIST-SP-800-207.html)、[overview.md 第 61–78 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/overview.md)） |
| 隧道与会话 | `control`/`link`/`edge` mTLS 握手、`service` 连接建立与终止、Session 失效导致的强制断连 | 证书主体与指纹、`api_session` token 与证书关联、`session_id`、`edge_router`、`control`/`link`/`edge`/`service` 类型（[connection-security.md](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/connection-security.md) 第 6–15、52–83 行） |
| 数据面与拦截 | 经 PEP 的流量、tunneler 本地 DNS 解析与拦截命中、绕过 PEP 的直连尝试 | `src_ip`、`dst_ip`、`port`、`protocol`、`addresses`/`portRanges` 命中项；NIST §3.4.1 第 3 条要求观测数据面元数据（目的、时间、设备身份）以反馈给 PE（[NIST 第 1139–1143 行](上游原文/文档/NIST-SP-800-207.html)） |
| SD-WAN/SASE 融合面 | 分支隧道上下线、PoP 就近接入切换、路由/策略下发与回退 | 控制器审计日志、边缘设备隧道状态、PoP 标识、策略版本号；字段名与留存格式「写卡时核对」 |

### 误报边界

1. **就近 PoP 与漫游**：同一身份在短时间从不同公网出口或不同 edge router 接入，可能是 SASE 就近接入或终端网络切换，不能仅凭源 IP 变化判定凭据复用；应结合 API Session/证书绑定关系与策略允许的 edge router 集合（[policies/overview.mdx 第 105–118 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/authorization/policies/overview.mdx)）。
2. **OIDC 令牌轮换**：access token 默认 30 分钟到期并用 refresh token 换取新 token 属正常流程，不等于重放或盗用（[sessions.md 第 17–22 行](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/sessions.md)）；撤销条目自身有有效期且只能创建不能删除（第 55–65 行），核对吊销时效时须计入该窗口。
3. **策略/姿态驱动的合法批量断连**：策略改为拒绝或 Posture Checks 失效会主动删除 Session 并终止连接（第 249–259 行），与攻击导致的中断需用策略变更时间线区分。
4. **SD-WAN 链路切换与双活**：主备链路或控制器切换会引发隧道重建和策略重下发，应与身份维度告警做时间窗关联，避免把可用性事件当成身份异常。
5. **身份判据不可靠**：按 NIST §3.4.1 第 2 条，不能以 MAC、私网 VLAN 或未认证 IP 作为设备身份（[NIST 第 1135–1138 行](上游原文/文档/NIST-SP-800-207.html)）；以这类字段作为白名单会产生绕过面。
6. **只有数据面日志**：若缺控制面 PE/PA/PEP 日志，netflow 只能说明“某 IP 连到某 PoP”，无法归因到身份、策略和会话，容易把正常业务访问判成异常或漏掉越权访问。

### 上线前核对清单

1. 控制面（PE/PA/PEP 通信）与数据面是否逻辑隔离，且控制面不直接暴露给普通企业资产（[NIST 第 1152–1154 行](上游原文/文档/NIST-SP-800-207.html)）？
2. PE 决策、PA 通道建立/撤销、PEP 监控终止是否有可关联的统一会话标识，并按留存要求归档？
3. 能否证明企业资源仅经 PEP 可达，且已显式列出必须直接可达的基础设施例外（如 DNS，见 NIST 第 1148–1151 行）？
4. SD-WAN 分支隧道、MPLS 回传、VPN 或运维旁路是否存在绕过 ZTNA PEP 直达内网资源的路径（对照 [堡垒机与 PAM 运维路径](堡垒机与PAM运维路径.md) 的分段绕过条件）？
5. 隧道端点证书与 API Session/身份是否绑定，令牌或 Session 吊销后既有数据面连接能否在规定窗口内终止？
6. Service Policy 的 Dial/Bind、Edge Router Policy 与 Service Edge Router Policy 是否按最小权限交集配置，`#all` 与过宽的 `intercept.v1` 地址/端口范围是否已收敛？
7. 时钟同步与日志字段字典是否已核对，能否把控制面决策与数据面连接按时间线拼合？
- **ATT&CK 映射**：`写卡时核对`（本卡未在线逐条核对 ATT&CK 当前版本 Technique ID，不臆造编号）。

## 来源与许可

- **自写部分**：本文正文、分层对照表、检测信号表、误报边界与核对清单为本项目原创补写，采用 MIT 许可。证据状态 `静态摘录`；所有英文摘录、行号与版本号均基于下述固定来源核对，未部署 SASE/SD-WAN/ZTNA 环境，未做隧道建连、策略下发或令牌吊销实测。
- **NIST SP 800-207**（NIST，2020-08，*Zero Trust Architecture*，DOI `https://doi.org/10.6028/NIST.SP.800-207`，官方 PDF `https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf`，官方介绍页 `https://csrc.nist.gov/pubs/sp/800/207/final`）：库内 [文档/NIST-SP-800-207.html](上游原文/文档/NIST-SP-800-207.html) 为官方 PDF 正文纯文本 HTML 快照（保留 `===== PDF PAGE n =====` 页码标记，非原始网页），另存 [文档/nist-sp800-207-page.html](上游原文/文档/nist-sp800-207-page.html)；许可：NIST 政府作品不受美国版权保护，第三方图示权利以原文为准；取得时间 2026-12-24；**独立归档，不并入自写 MIT 内容**。
- **openziti/ziti-doc**（`https://github.com/openziti/ziti-doc`，固定提交 `98ae8b5f19874e1b8b32f19a2208cf332f92e138`，`git clone --depth 1` 默认分支 HEAD；许可 Apache License 2.0，见 `上游原文/openziti-doc/LICENSE`）：摘录文件为 [software-architecture.md](上游原文/openziti-doc/docusaurus/docs/learn/software-architecture.md)、[overview.md](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/overview.md)、[connection-security.md](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/connection-security.md)、[sessions.md](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/sessions.md)、[policies/overview.mdx](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/security/authorization/policies/overview.mdx) 与 [config-type-intercept-v1.md](上游原文/openziti-doc/docusaurus/docs/learn/core-concepts/config-store/config-type-intercept-v1.md)；取得时间 2026-12-24；**独立归档，不并入自写 MIT 内容**。适用条件：仅作 ZTNA 身份/会话/策略绑定机制的开源文档静态核对，不代表所有商业 SASE 实现。
- **Cloud Security Alliance**：[文档/csa-sdp-v1.html](上游原文/文档/csa-sdp-v1.html) 为 `https://cloudsecurityalliance.org/artifacts/sdp-specification-v1-0/` 官方落地页原始 HTML，SDP Specification 1.0 发布日 2014-04-30；PDF 全文因原文 "All rights reserved" 与禁止再分发条款未归档（详见 [上游原文/README.md 第 107 行](上游原文/README.md)），版权归 Cloud Security Alliance；取得时间 2026-12-24；**独立归档，不并入自写 MIT 内容**。
- **归档索引与校验**：[上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 记录本目录全部上游文件的来源 URL、固定版本、许可与 SHA-256。
- **适用条件**：仅用于授权环境的架构评审、配置审计与检测规则编写；不针对真实第三方部署开展隧道探测、策略绕过或身份伪造。正式单文件均小于 5 MB，不含二进制、真实凭据或真实目标地址。
- **仍未覆盖的缺口**：CSA SDP 1.0 规范 PDF 全文与“CSA SASE 框架”可再分发标准文本未归档；各厂商 SASE PoP、SD-WAN 控制器与 ZTNA 网关的日志字段字典、API 版本与隧道封装细节需「写卡时核对」；ATT&CK Technique ID 未在线核对。
