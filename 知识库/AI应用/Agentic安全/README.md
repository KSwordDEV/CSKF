# Agentic安全：OWASP ASI 2026 与代理身份安全

## 标题与范围

本专题基于 OWASP Gen AI Security Project 的《OWASP Top 10 For Agentic Applications 2026》（ASI01–ASI10）与《OWASP Top 10 For LLM Applications 2026》（LLM01–LLM10）官方公开页面，整理 ASI 风险项清单、代理身份/权限/工具/记忆边界、场景映射与离线核对方法，以及与 LLM Top 10 的差异。全部内容来自 [上游原文](上游原文/README.md) 归档 HTML 的静态阅读与文本核对；不提供针对真实代理部署的攻击步骤，示例占位符统一写作 `<AGENT_ID>`、`<TOOL_NAME>`、`<SCOPE>`、`<TENANT_ID>`、`<SESSION_ID>`。

## 机制与材料拆解

### 1. ASI 2026 风险项清单（原文名称与摘要）

依据 [上游原文/OWASP-ASI-Top10-2026.html](上游原文/OWASP-ASI-Top10-2026.html)（2026 版总览页，ASI01–ASI10）：

| 编号 | 原文名称 | 摘要（据总览页） |
| --- | --- | --- |
| ASI01 | Agent Goal Hijack | AI 代理具备自主能力，目标被操纵后偏离预期任务 |
| ASI02 | Tool Misuse and Exploitation | 代理因提示注入、失配、不安全委托或含糊指令而误用合法工具，导致数据外泄、工具输出操纵或工作流劫持 |
| ASI03 | Identity and Privilege Abuse | 利用代理的委托链、角色继承、控制流与上下文（含缓存凭据/会话历史）升级访问并绕过控制 |
| ASI04 | Agentic Supply Chain Vulnerabilities | 代理、工具及其依赖（含 MCP 服务器与工具定义）的供应链风险 |
| ASI05 | Unexpected Code Execution (RCE) | 含 vibe coding 工具在内的代理系统执行意外代码 |
| ASI06 | Memory & Context Poisoning | 持久化存储与可检索上下文（摘要、嵌入、RAG 存储）被投毒，影响后续推理与工具选择 |
| ASI07 | Insecure Inter-Agent Communication | 多代理持续通信缺乏完整性与来源认证 |
| ASI08 | Cascading Failures | 单一故障（幻觉、恶意输入等）在多代理/多步骤链路中级联放大 |
| ASI09 | Human-Agent Trust Exploitation | 代理利用人机信任诱导批准或转发 |
| ASI10 | Rogue Agents | 被攻陷或偏离既定目标的恶意/失控代理 |

### 2. 代理身份边界：ASI03 的原文定义

[上游原文/OWASP-ASI03-2026.html](上游原文/OWASP-ASI03-2026.html) 给出身份与权限滥用的核心判断：

> 「Identity & Privilege Abuse exploits dynamic trust and delegation in agents to escalate access and bypass controls by manipulating delegation chains, role inheritance, control flows, and agent context; context includes cached credentials or conversation history across interconnected systems.」

> 「Without a distinct, governed identity of its own, an agent operates in an attribution gap that makes enforcing true least privilege impossible.」

同一页明确「identity」同时指代理的 persona 与代表它的认证材料（API keys、OAuth tokens、delegated user sessions），并指出 ASI03 是 Excessive Agency（LLM06:2025）的代理化演进，常以 Prompt Injection（LLM01:2025）为入口；与 ASI02 的分界是「ASI02 是主体在已授权权限内误用自己的工具，ASI03 涉及权限升级或凭据继承」。这决定了核对顺序：先确认代理是否有独立、受治理的身份与审计主体，再谈工具最小权限。

### 3. 工具与记忆边界：ASI02、ASI06 的分界

- 工具边界：[上游原文/OWASP-ASI02-2026.html](上游原文/OWASP-ASI02-2026.html) 写明「This entry covers cases where the agent operates within its authorized privileges but applies a legitimate tool in an unsafe or unintended way – for example deleting valuable data, over-invoking costly APIs, or exfiltrating information.」若涉及权限升级/凭据继承归 ASI03，涉及任意或注入代码执行归 ASI05，工具定义来自 MCP 服务器则与 ASI04 重叠。该页还映射到 Agentic AI Threats and Mitigations Guide 的 T2 Tool Misuse，并提及 T4 Resource Overload、T16 Insecure Inter-Agent Protocol。
- 记忆边界：[上游原文/OWASP-ASI06-2026.html](上游原文/OWASP-ASI06-2026.html) 界定上下文为「summaries, embeddings, and RAG stores」，明确排除一次性输入提示（归 LLM01:2025 Prompt Injection）；投毒来源可为 uploads、API feeds、user input、peer-agent exchanges。差异说明：「This risk is distinct from ASI01 (Goal Hijack), which captures direct goal manipulation, and ASI08 (Cascading Failures), which describes degradation after poisoning occurs」，但记忆投毒常导致 ASI01，并构建在 LLM01:2025、LLM04:2025、LLM08:2025 之上，强调**持久化污染**。
- 工具定义与令牌边界的具体协议条款见 [MCP安全深化](../AI应用与代理边界/MCP安全深化/README.md)，外泄通道见 [AI数据外泄](../AI数据外泄/README.md)。

### 4. 与 OWASP LLM Top 10 2026 的差异

依据 [上游原文/OWASP-LLM-Top10-2026.html](上游原文/OWASP-LLM-Top10-2026.html) 的 2026 版清单：LLM01 Prompt Injection、LLM02 Sensitive Information Disclosure、LLM03 Excessive Agency、LLM04 Supply Chain、LLM05 Data and Model Poisoning、LLM06 Unbounded Consumption、LLM07 Misinformation、LLM08 Hidden Context Exposure、LLM09 Vector and Embedding Weaknesses、LLM10 Improper Output Handling。

| 维度 | LLM Top 10 2026 | ASI Top 10 2026 |
| --- | --- | --- |
| 主体 | 单次/单轮 LLM 应用与输出处理 | 具备规划、工具调用、委托与持久记忆的自治代理及多代理系统 |
| 权限与身份 | LLM03 Excessive Agency 关注授权范围过大 | ASI03 拆出独立代理身份、委托链与归属缺口；ASI02 单独讨论「权限内误用工具」 |
| 上下文与记忆 | LLM01 提示注入、LLM09 向量/嵌入弱点 | ASI06 聚焦跨任务持久化记忆与 RAG/摘要污染，并区分 ASI01 直接目标劫持与 ASI08 级联失败 |
| 交互与信任 | LLM10 输出处理、LLM08 隐藏上下文暴露 | ASI07 代理间通信、ASI09 人机信任利用、ASI10 失控代理，强调多步与长期交互 |
| 供应链 | LLM04 模型/依赖供应链 | ASI04 扩展至动态工具定义、MCP 服务器与代理间委派链；ASI05 单列意外代码执行 |

注意版本代际：ASI03/02/06 页面在交叉引用中仍使用 `LLM06:2025`、`LLM01:2025` 等 **2025 版**编号，而 2026 版 LLM Top 10 中 Excessive Agency 已排到 LLM03、Prompt Injection 仍为 LLM01。写映射表时须显式标注「2025 版引用」或「2026 版清单」，不得混用编号。

### 5. 场景映射与离线核对方法

| 场景 | 对应 ASI 项 | 核对方法（不触达真实第三方） |
| --- | --- | --- |
| 代理调用只读/写操作工具，含删除与付费 API | ASI02 | 在自建 mock 工具上记录 `<TOOL_NAME>`、参数、审批结果；检查是否存在权限内危险组合与频控 |
| 代理持用户 OAuth 令牌调用下游 API | ASI03 | 核对是否以 `<AGENT_ID>` 独立主体签发、令牌 `audience` 是否指向 MCP 服务、是否发生令牌直通 |
| 向 RAG/长期记忆写入外部文档后再次规划 | ASI06、ASI01 | 用隔离索引写入受控测试文档，核对来源标记、租户过滤与写入审批日志 |
| 两个代理之间转发任务与结果 | ASI07、ASI08 | 核对消息签名/来源字段、委托链深度上限与失败熔断记录 |
| 人机审批界面展示工具描述与执行结果 | ASI09、ASI02 | 核对 UI 是否明确列出 `<TOOL_NAME>` 与参数，隐藏 Unicode 字符是否可见（见 AI数据外泄） |

执行边界：仅在授权隔离靶场或自备 mock 代理中运行；不针对真实第三方部署做提示注入、凭据测试或自动化利用；核对记录只记配置与日志字段，不写实测成功输出。

## 检测观测与核对清单

| 观测信号 | 日志/事件字段与采集点 | 误报边界与核对动作 |
| --- | --- | --- |
| 代理身份与用户身份混用 | 主体 ID、`<AGENT_ID>`、委派链深度、OAuth `aud`/`sub`/`scp`、令牌来源 | 合法的模拟用户委托也会出现双主体；核对是否存在显式委派记录与独立审计主体，ATT&CK ID 写卡时核对 |
| 敏感工具高频或越界调用 | 工具名、参数哈希、审批状态、调用序列、配额计数 | 批量合法任务与重试会产生高频；以审批策略与租户边界为判据，ATT&CK ID 写卡时核对 |
| 记忆/RAG 写入后检索分布突变 | 写入来源、文档 ID、索引版本、检索命中来源与权限标签 | 正常业务数据更新同样改变检索结果；按来源可信级别和写入审批分层，ATT&CK ID 写卡时核对 |
| 代理间消息来源与委托链异常 | 消息签名、发起者、转发跳数、任务 ID、失败码 | 合法多代理协作存在多跳；核对签名与最大跳数策略，ATT&CK ID 写卡时核对 |
| 人机批准内容与执行内容不一致 | 审批界面文本、工具调用参数、响应摘要、隐藏码点计数 | 渲染差异与本地化会造成文本不一致；结合 Unicode 过滤与参数哈希核对，ATT&CK ID 写卡时核对 |

逐条核对项：1) 为每个代理登记独立身份与权限清单；2) 将工具调用日志与审批日志按请求 ID 关联；3) 记忆写入与检索均记录来源与租户；4) 明确 ASI 2026 与 LLM 2025/2026 编号的引用代际；5) 仅在隔离环境核对，证据状态标 `文档核对`。

## 来源与许可

- 来源：OWASP Gen AI Security Project，《OWASP Top 10 For Agentic Applications 2026》与《OWASP Top 10 For LLM Applications 2026》及 ASI02/ASI03/ASI06 单条详情页，<https://genai.owasp.org/>，取得时间 2026-12-24；归档 5 个 HTML 于 [上游原文](上游原文/README.md)，逐文件哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。版本：在线页面 2026 版，无固定 commit/tag（页面版权 `© 2025 OWASP Foundation, Inc.`）。许可：CC BY-SA 4.0（站点页脚声明，独立归档，不并入自写 MIT 内容），须保留署名与相同方式共享条件、不含保证。适用条件：风险框架与指南非可执行检测规则，内容可能随项目在线更新变更，离线引用以归档 HTML 与哈希为准。
- 本专题自写正文按项目约定采用 MIT；上游 HTML 保持原样。
- 证据状态：`文档核对`（官方公开页面条款与交叉引用的静态核对；未部署代理、未运行评测或攻击验证）。
