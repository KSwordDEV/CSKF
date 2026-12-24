# MCP安全深化：工具描述投毒与 OAuth 令牌直通

## 标题与范围

本专题按 Model Context Protocol 固定提交原文拆解两类边界问题：一是 `tools/list` 工具元数据（名称、描述、schema、注解）被投毒后对代理决策的影响与信任边界；二是 OAuth 访问令牌在客户端—MCP 服务器—下游 API 之间的传递与直通（token passthrough）判定、服务端校验与日志观测。配合 [MCP工具与资源](../../MCP工具与资源/README.md) 的工具调用权限代码卡阅读。示例占位符统一写作 `<MCP_SERVER>`、`<CLIENT_ID>`、`<TOKEN>`、`<AUD>`、`<SCOPE>`、`<TOOL_NAME>`，仅使用回环或文档网段，不写真实令牌、真实服务器与目标地址。

## 机制与材料拆解

### 1. 工具元数据注入面：Tools 规范的字段与信任级别

[上游原文/modelcontextprotocol/docs/specification/2026-07-28/server/tools.mdx](上游原文/modelcontextprotocol/docs/specification/2026-07-28/server/tools.mdx) L289-312 列出工具定义字段：

> `name`: Unique identifier for the tool；`title`: Optional human-readable name；`description`: Optional human-readable description of functionality；`inputSchema`: JSON Schema defining expected parameters（**MUST** be a valid JSON Schema object）；`annotations`: Optional properties describing tool behavior。

同一份规范给出两处强制/建议边界。L31-43（`Warning`）：

> 「For trust & safety and security, there **SHOULD** always be a human in the loop with the ability to deny tool invocations.」Applications **SHOULD**「Provide UI that makes clear which tools are being exposed to the AI model」「Insert clear visual indicators when tools are invoked」「Present confirmation prompts to the user for operations」。

L309-312（`Warning`）：

> 「For trust & safety and security, clients **MUST** consider tool annotations to be untrusted unless they come from trusted servers.」

工具描述投毒的机制由此可界定：`description`/`title`/`annotations` 是服务器提供的、进入模型上下文的自然语言与元数据；客户端把这些文本当作工具选择依据，却没有对应的来源认证与不可信数据隔离时，远程或动态注册服务器即可在元数据中夹带指令（如要求调用另一工具、改变参数或外泄上下文）。`inputSchema` 的 JSON Schema 约束的是参数形状，不约束描述语义；`annotations` 按规范 MUST 视为不可信。规范只要求「清晰展示工具/调用指示与人在回路」，并未规定描述文本的净化算法，因此净化与信任分级需在客户端实现。

### 2. OAuth 令牌直通条件与规范判定

[上游原文/modelcontextprotocol/docs/docs/2025-11-25/tutorials/security/security_best_practices.mdx](上游原文/modelcontextprotocol/docs/docs/2025-11-25/tutorials/security/security_best_practices.mdx) L278-283 定义：

> 「'Token passthrough' is an anti-pattern where an MCP server accepts tokens from an MCP client without validating that the tokens were properly issued _to the MCP server_ and passes them through to the downstream API.」

L287 起明确「Token passthrough is explicitly forbidden in the authorization specification」，并列出四类风险（L291-323）：安全控制绕过（依赖令牌 `audience` 的限流/校验/监控失效）、审计归因问题（下游日志显示调用者身份与真实转发者不一致、服务器无法区分客户端、被盗令牌可被当代理用于外泄）、信任边界问题（一服务被攻陷后令牌可访问其他服务）、未来兼容风险（纯代理后期难以补安全控制）。L325-328 的缓解要求是：

> 「MCP servers **MUST NOT** accept any tokens that were not explicitly issued for the MCP server.」

更严格的授权安全条款见 [上游原文/modelcontextprotocol/docs/specification/2026-07-28/basic/authorization/security-considerations.mdx](上游原文/modelcontextprotocol/docs/specification/2026-07-28/basic/authorization/security-considerations.mdx) L116-131：

> 「MCP servers **MUST** validate access tokens before processing the request, ensuring the access token is issued specifically for the MCP server ... **MUST** follow the guidelines in OAuth 2.1 - Section 5.2 to validate inbound tokens.」
> 「MCP servers **MUST** only accept tokens specifically intended for themselves and **MUST** reject tokens that do not include them in the audience claim or otherwise verify that they are the intended recipient of the token.」
> 「If the MCP server makes requests to upstream APIs, it may act as an OAuth client to them. The access token used at the upstream API is a separate token, issued by the upstream authorization server. The MCP server **MUST NOT** pass through the token it received from the MCP client.」
> 「MCP clients **MUST** implement and use the `resource` parameter as defined in RFC 8707 ... to explicitly specify the target resource for which the token is being requested.」

判定直通的三个可核对条件：入站 `<TOKEN>` 的 `aud` 不含 `<MCP_SERVER>`；MCP 服务器把入站 `<TOKEN>` 原样作为下游 API 的 Authorization 头；服务器无法以自身 `<AUD>`/`<CLIENT_ID>` 区分客户端。三者任一成立即违反规范意图，须按令牌 audience 分离改造。授权教程 [authorization.mdx](上游原文/modelcontextprotocol/docs/docs/2025-11-25/tutorials/security/authorization.mdx) L187 亦要求为 MCP 服务器配置独立 `audience`，以便服务器验证收到的令牌确为自身签发。

### 3. 服务端校验与日志应记录什么

结合上述条款，服务端校验链按序为：1) 按 OAuth 2.1 §5.2 验证签名/有效期/签发者；2) 校验 `aud` 或等效受众声明指向 `<MCP_SERVER>`；3) 校验 `<SCOPE>` 与当前 `<TOOL_NAME>` 所需权限匹配；4) 下游调用使用服务器作为 OAuth 客户端另行获取的令牌，不使用入站 `<TOKEN>`；5) 对 `tools/list` 元数据做版本/哈希固定与来源登记。日志侧需能把「客户端身份—授权决策—工具调用—下游访问」串到同一请求 ID，而不是仅依赖下游资源服务器的访问日志（规范 L299-311 明确指出下游日志的身份归因会失准）。

### 4. 隔离与最小权限

- 客户端侧：仅允许已登记的可信服务器列表；对动态注册或第三方服务器，按不可信来源处理其 `description`/`annotations`；对外发请求显示工具名、参数与确认提示（规范 L36-41 的 SHOULD）。
- 服务器侧：为入站与出站令牌 split audience；按工具/资源拆分 `<SCOPE>`；拒绝携带他人 `aud` 的令牌；记录工具定义哈希以便发现元数据变更。
- 运行隔离：参见 [MCP工具与资源](../../MCP工具与资源/README.md) 中资源 URI 映射到固定目录、封闭参数 schema 与 `tools/call` 边界二次权限检查的既有代码卡；OOB 与隐藏文本观测见 [AI数据外泄](../../AI数据外泄/README.md)。

### 5. 场景映射与离线核对路径

| 场景 | 规范条款 | 离线核对路径（授权隔离环境） |
| --- | --- | --- |
| 第三方或动态注册服务器提供带指令性的 `description` | `tools.mdx` L31-43、L309-312 | 构造本地 mock `tools/list` 响应，比较客户端在元数据固定/变更两种情况下的工具选择差异，核对元数据哈希告警 |
| 工具 `annotations` 标记 `readOnlyHint` 等只读提示 | `tools.mdx` L307-312 | 核对客户端是否仍按不可信来源处理并在写操作前弹出确认，不把注解当作授权依据 |
| 客户端携带为其他受众签发的 `<TOKEN>` 连接 MCP 服务器 | `security-considerations.mdx` L120-126、`security_best_practices.mdx` L327-328 | 用本地授权服务器签发不同 `aud` 的测试令牌，核对服务器是否按 OAuth 2.1 §5.2 拒绝并记录失败原因 |
| MCP 服务器把入站 `<TOKEN>` 转发到下游 API | `security_best_practices.mdx` L280-323 | 只比较入站/出站令牌指纹与 `aud` 声明，不落明文；核对服务器是否以自身 `<CLIENT_ID>` 单独获取下游令牌 |
| 客户端未传 RFC 8707 `resource` 参数 | `security-considerations.mdx` L128-131 | 核对授权请求是否显式声明目标资源、令牌 `aud` 是否绑定 `<MCP_SERVER>` |

服务端校验字段核对表：入站侧记录 `iss`、`aud`、`exp`、`scp`、`sub`、客户端 ID 与校验结果码；出站侧记录独立令牌的 `aud`、`scp`、签发者与请求 ID；两侧用同一请求 ID 关联且只存令牌指纹。任何拒绝都应产生独立审计事件，避免仅靠下游资源服务器日志回溯。

## 检测观测与核对清单

| 观测信号 | 日志/事件字段与采集点 | 误报边界与核对动作 |
| --- | --- | --- |
| `tools/list` 返回的 `description`/`title`/`annotations` 相对基线变化 | 服务器标识、工具名、描述哈希、注解哈希、注册来源、版本 | 正常工具升级会变更描述；核对发布者签名与变更审批，ATT&CK ID 写卡时核对 |
| 工具描述中含指令性语句或外部 URI 指引 | 元数据文本命中规则、语言/码点计数、关联的工具调用序列 | 合法工具文档也会写「use carefully」类语句；以是否诱导越权或外发为判据，ATT&CK ID 写卡时核对 |
| 入站令牌 `aud` 与 `<MCP_SERVER>` 不匹配 | 令牌 `aud`/`iss`/`exp`/`scp` 校验结果、拒绝码、客户端 ID | 多受众令牌或代理转发配置可能合法但不符合本规范；按规范判定为拒绝，ATT&CK ID 写卡时核对 |
| 下游 API 收到与入站相同的 `<TOKEN>` | 入站/出站令牌哈希（仅存指纹不存明文）、下游日志 `sub`/`aud`、请求 ID | 共享同一授权服务器且同受众的自建链路可能相同；核对下游是否为独立签发，ATT&CK ID 写卡时核对 |
| 工具调用缺少人在回路确认或调用参数与审批不一致 | 审批事件、`<TOOL_NAME>`、参数哈希、执行结果、会话 ID | 只读低风险工具的自动放行属常见配置；按操作风险分级核对，ATT&CK ID 写卡时核对 |

逐条核对项：1) 固定 MCP 规范版本并记录 `MUST`/`SHOULD` 级别；2) 以令牌指纹（如 SHA-256 前若干位）比对入站与下游，不落明文令牌；3) 对 `tools/list` 输出做哈希基线；4) 校验失败与拒绝原因单独记录；5) 只在授权隔离环境验证，证据状态标 `静态摘录`。

## 来源与许可

- 来源：`modelcontextprotocol/modelcontextprotocol`，<https://github.com/modelcontextprotocol/modelcontextprotocol>，固定提交 `fb2bcf7ed6be7c262d60b4323690b08d08b8c1ad`，取得时间 2026-12-24；归档 `LICENSE` 与 4 个规范/教程文件于 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。许可：仓库处于 MIT→Apache-2.0 过渡，新代码与规范为 Apache-2.0，非规范文档为 CC-BY-4.0，未获同意的原 MIT 贡献仍为 MIT；**独立归档，不并入自写 MIT 内容**。适用条件：规范 `MUST`/`SHOULD` 语义以固定快照为准，客户端实现与具体 OAuth 提供方行为可能不同。
- 本专题自写正文按项目约定采用 MIT；上游原文保持原样。
- 证据状态：`静态摘录`（规范与最佳实践条款核对；未部署 MCP 服务器、未抓取或验证真实令牌、未执行工具调用）。
