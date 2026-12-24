# WAF/IDS 绕过与 ModSecurity/SecRule+CRS 规则编写（R-AUDIT-08）

本页面向授权测试、WAF 运维与规则开发，拆解 ModSecurity/Coraza 的 `SecRule` 语法与阶段、OWASP CRS 4.x 的异常评分与 Paranoia Level、排除项放置顺序、解析差异/编码/请求走私类绕过的成因，以及规则测试与误报语料设计。页面只做防御性机制说明与静态规则核对，不提供针对真实第三方站点的绕过或攻击步骤。

证据状态：**静态摘录**。内容来自 OWASP CRS `v4.32.0` 配置与规则文件的静态阅读和原文摘录；未启动 ModSecurity/Coraza、未加载 CRS 规则、未运行测试或回归套件。所有示例仅限已授权的隔离靶场与自建回环/私网端点（`127.0.0.1`、`10.0.0.0/8`、`192.168.0.0/16`、`192.0.2.0/24`、`lab.test`）。

## 1. 范围与占位符

- 覆盖：`SecRule` 语法要素与阶段、链式规则、变换与变量、异常评分模式、Paranoia Level 与阈值、排除规则放置、CRS 请求解析/协议攻击规则、解析差异与编码绕过成因、规则测试与误报语料。
- 不在范围：对真实站点或第三方 WAF 的实际绕过、未授权扫描、绕过生产日志审计、引擎二进制/构建产物分发。
- 占位符：`<TARGET_URI>`、`<ARG_NAME>`、`<LAB_UA>`、`<RULE_ID>`、`<PARANOIA_LEVEL>`、`<WAF_ENDPOINT>`、`<AUDIT_LOG>`、`<LAB_PAYLOAD>`（仅用于授权靶场规则测试的占位，不填真实攻击串）。
- 相关入口：[按规则 ID 统计标准化 WAF 告警](../../HTTP协议/按规则%20ID%20统计标准化%20WAF%20告警.md)、[WAF 识别命令卡](../../操作命令卡/Web命令卡/WAF识别.md)、[Request Smuggling 摘录](../../漏洞机制与输入边界/Web漏洞载荷与边界示例/Request%20Smuggling/README.md)。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 `SecRule` 语法与阶段

CRS 规则展示的典型结构是 `SecRule <变量> <运算符> "<动作列表>"`。以 [REQUEST-920-PROTOCOL-ENFORCEMENT.conf](上游原文/coreruleset-v4.32.0/rules/REQUEST-920-PROTOCOL-ENFORCEMENT.conf) 第 52-61 行的 `id:920100` 为例，它检查 `REQUEST_LINE` 超出合法请求行格式：

```text
SecRule REQUEST_LINE "!@rx (?i)^(?:connect ...)$" \
    "id:920100, phase:1, block, t:none, msg:'Invalid HTTP Request Line',
     logdata:'%{request_line}', tag:'...', tag:'OWASP_CRS', ver:'OWASP_CRS/4.32.0', ..."
```

要素含义：

- 变量：`REQUEST_LINE`、`REQUEST_HEADERS:*`、`REQUEST_COOKIES`、`ARGS`、`XML:/*`、`TX:...` 等；`TX` 是事务内变量，用于评分与标记。
- 运算符：`@rx` 正则、`@eq`/`@ge`/`@lt` 数值、`@beginsWith`、`@ipMatch` 等；前面的 `!` 表示取反（如 `"!@rx ^\d+$"` 表示“不匹配纯数字时命中”）。
- 动作：`id` 唯一规则号、`phase` 阶段、`block`/`deny`/`pass` 动作、`t:` 变换、`msg`/`logdata`、`tag`、`ver`、`severity`、`setvar`、`chain`、`capture`、`skipAfter` 等。
- 阶段：请求侧常见 `phase:1`（请求头）与 `phase:2`（请求体）；响应侧为 3/4，日志阶段为 5（引擎手册标准划分）。规则号与 `ver:'OWASP_CRS/4.32.0'` 是审计与告警关联主键。

链式规则用 `chain` 把多个条件组合为一个逻辑规则：第 173-202 行的 `id:920170` 先匹配 `REQUEST_METHOD ^(?:GET|HEAD)$`，再在链内匹配 `Content-Length` 非 0，才给 `tx.inbound_anomaly_score_pl1` 加分。变换会改变匹配输入：`id:921140`（第 135-145 行）对请求头名/值做 `t:none,t:urlDecodeUni` 后检查 `[\n\r]`；`id:921110`（第 40-58 行）在 `ARGS_NAMES|ARGS|REQUEST_BODY|XML:/*` 上匹配请求走私样式的请求行并做 `t:htmlEntityDecode`。新增规则应显式声明 `t:none` 避免继承默认变换，再按需要添加最小编码解码，并写清误报条件。

### 2.2 CRS 异常评分、模式与 Paranoia Level

[crs-setup.conf.example](上游原文/coreruleset-v4.32.0/crs-setup.conf.example) 第 53-67 行对比两种模式：默认的异常评分（Anomaly Scoring）“每条命中规则增加 anomaly score，在入站/出站规则结束后由阻断评估规则统一动作，默认返回 403”；自包含模式（Self-Contained）则在首条命中时立即执行阻断动作，日志只保留首个威胁，灵活性与日志信息更少。第 128-164 行定义 Paranoia Level 1-4：PL1 默认、覆盖多数核心规则、误报较少；PL2 增加额外规则与正则检查；PL3/PL4 进一步收紧特殊字符与额外关键字，误报显著增加，需要逐项处理排除规则。

设置模板中 `id:900110`（第 323-331 行）给出 `tx.inbound_anomaly_score_threshold=5` 与 `tx.outbound_anomaly_score_threshold=4` 的阈值示例；[REQUEST-949-BLOCKING-EVALUATION.conf](上游原文/coreruleset-v4.32.0/rules/REQUEST-949-BLOCKING-EVALUATION.conf) 第 212-234 行在 phase 1/2 检查 `TX:BLOCKING_INBOUND_ANOMALY_SCORE @ge %{tx.inbound_anomaly_score_threshold}`，`id:949111` 用链式条件 `SecRule TX:EARLY_BLOCKING "@eq 1"` 控制提前阻断，`id:949110` 在 phase 2 直接 `deny`。规则命中数、各 PL 得分和总分可以在审计日志中核对，但要区分 detection 分数与 blocking 分数。

[REQUEST-901-INITIALIZATION.conf](上游原文/coreruleset-v4.32.0/rules/REQUEST-901-INITIALIZATION.conf) 第 29 行写入 `SecComponentSignature "OWASP_CRS/4.32.0"`；第 54-70 行的 `id:901001` 在 `&TX:crs_setup_version "@eq 0"` 时 `deny` 并返回 500，提示未复制/包含 `crs-setup.conf`。核对部署时应先确认设置模板已加载、版本签名与规则文件一致，否则可能误以为规则已生效。

### 2.3 排除项、规则移除与放置顺序

[REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf.example](上游原文/coreruleset-v4.32.0/rules/REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf.example) 第 36-73 行解释了两类排除机制的顺序差异：

- `ctl:ruleEngine`、`ctl:ruleRemoveById`、`ctl:ruleRemoveByTag`、`ctl:ruleRemoveTargetById` 等是事务内动作，要放在 `REQUEST-900-EXCLUSION-RULES-BEFORE-CRS`，在目标规则之前求值；
- `SecRuleRemoveById`、`SecRuleUpdateTargetById` 等引擎指令要在所有规则之后（如 `RESPONSE-999-EXCLUSION-RULES-AFTER-CRS`）才能看到完整规则集。

第 76-88 行给出关键差异表：ModSecurity v2/v3 对 `SecRuleUpdateTargetById`/`ctl:ruleRemoveTargetById` 的 ID 范围只作用于范围首个规则，Coraza 则展开范围；若需覆盖多条规则，应改用 `ruleRemoveTargetByTag`/`ByMsg` 或在规则语法允许的引擎上核对实际行为。排除示例（第 112-130 行）展示按 `REQUEST_URI` 限定某参数从 `942100` 检查中移除，而不是全局关闭规则或整个 IP 放行。生产排除项应绑定路径、方法、参数、规则号与到期复核，避免变成永久盲区。

### 2.4 解析差异、编码与请求走私

CRS 的协议规则正好对应常见绕过面：

- **请求行/头格式**：`id:920100` 校验请求行；`id:920160`（第 138-146 行）要求 `Content-Length` 为纯数字；`id:920170`/`920171` 拒绝 GET/HEAD 携带请求体或 `Transfer-Encoding`。
- **CL/TE 冲突**：第 266-285 行的 `id:920181` 指出 RFC 7230 3.3.2 禁止同时发送 `Content-Length` 与 `Transfer-Encoding`，链式规则在两者同时存在时给 `pl1` 加分。`id:921110` 则匹配参数/体中夹带 `GET/POST ... HTTP/1.x` 的走私样式。
- **头注入/响应拆分**：`id:921140` 在头名/值中查 `[\n\r]`，`id:921120` 在参数 Cookie XML 中查换行后接 `Content-Type`/`Content-Length`/`Set-Cookie`/`Location`。
- **Content-Type 混淆**：`id:921421`（第 325-345 行）对不在 MIME 类型声明位置的 `application/json`、XML 等内容类型做检查，避免代理/框架按不同 Content-Type 选择解析器。

绕过根因通常在 **WAF 与源站解析不一致**：谁先合并重复头、谁接受折叠头、谁把 `+` 当空格、谁对 URL 做一次或两次解码、谁截断超长头/体、谁解析 multipart 文件名与字符集、谁保留请求体检查范围。检测侧应同时记录原始请求行/头名/长度与解析后的路由、方法、内容类型；防护侧优先在代理层拒绝歧义消息（CL+TE 并存、重复 Host/CL、非法字符），不要让 WAF 与后端各自解析同一请求。HTTP/2/3 的伪头与规范化也可能让基于 HTTP/1.1 文本的规则失配，需按实际引擎版本核对协议解析覆盖面。

### 2.5 规则测试与误报语料

1. **语法/加载核对**：新增或修改 `.conf` 前先核对引擎版本与配置加载顺序（setup → 900 排除 → 901 初始化 → 规则文件 → 949 阻断评估）；在隔离环境用检测模式观察规则命中，不要把未验证规则直接切到阻断。库内未归档 CRS `tests/`，规则回归需按本地 CRS 测试工具/框架版本核对，本页不声称已运行。
2. **规则单元用例**：每条规则至少准备正例、负例、近邻变体（大小写、URL 编码、HTML 实体、Unicode 归一化、截断长度）与链式条件缺一分支；记录输入、命中 `id`、阶段、`TX` 分数、动作与状态码。
3. **误报语料（正常业务）**：CMS 富文本（含 HTML 代码示例）、JSON API 中合法含 `<script>` 字段或正则、GraphQL 查询文本、文件上传 multipart 与长文件名、带 `;` 的矩阵参数、语言/地区字符串、双编码查询、长 Cookie、合法健康检查与授权扫描器（单独用 IP/规则范围控制，不全局关闭引擎）。
4. **绕过语料（授权靶场）**：仅用占位与无害变异验证解析一致性，例如同一参数在重复键、分号/点号后缀、编码字符、异常空白、CL/TE 组合下的引擎/应用观测；比较 WAF 日志、代理日志与源站解析结果，记录是阻断、放行还是仅告警。

## 3. 检测观测与核对清单

### 3.1 日志与事件字段

| 日志源 | 关键字段 | 用途 |
| --- | --- | --- |
| WAF 审计日志 | 事务唯一 ID、时间、客户端 IP、Host、方法、URI、协议版本、状态码、规则 ID、规则消息、阶段、严重级别、标签（`paranoia-level/*`）、阻断/检测异常分数、匹配变量名 | 告警定位、规则回归、区分仅记录与真阻断；不打印完整敏感请求体/凭据 |
| WAF 错误/调试日志 | 规则加载错误、`SecRuleEngine` 模式、配置文件路径与版本、规则文件校验、`SecComponentSignature` | 发现规则未加载、设置缺失（如 901001）、引擎模式误设 |
| 代理/源站访问日志 | 原始请求行摘要、头名集合、`Content-Length`/`Transfer-Encoding` 是否存在、状态码、上游地址、请求体大小 | 与 WAF 日志对齐，定位解析差异、头冲突、体超限绕过 |
| 应用安全日志 | 解析后的方法/路由/参数名、鉴权结果、异常堆栈摘要 | 判断 WAF 放行后是否到达危险 sink；不记录未脱敏攻击串与令牌 |

### 3.2 判据、盲区与误报边界

- **可疑信号**：同一事务命中多条 `OWASP_CRS/PROTOCOL-*` 规则并累加异常分数；`id:949110` 触发 deny；同一 URI 上规则 ID 集合突增；WAF 日志出现请求头冲突/非法请求行但源站返回 2xx；WAF 与源站看到的 Content-Type/路径/参数名不一致。
- **误报边界**：富文本编辑器、代码托管/注释含 HTML 标签、JSON 中合法尖括号、公式/语言字符串触发正则规则；高 Paranoia Level 下特殊字符规则误报明显；文件上传文件名编码、CMS 路径带分号/点号也可能被协议规则命中；授权扫描器应使用限定范围排除而非关闭引擎。
- **盲区**：WAF 请求体检查上限之外的内容、未解析的 multipart/JSON 层级、TLS 终止前后解析差异、HTTP/2/3 伪头、超长头截断、仅命中告警未阻断、规则排除范围过宽、Paranoia Level 与实际业务不匹配。
- ATT&CK 映射：不凭 WAF 规则名或单一告警填 Technique ID，**写卡时核对**。

### 3.3 核对清单

- [ ] 先核对 CRS 版本签名、`crs-setup.conf` 是否加载、`SecRuleEngine` 模式（检测/阻断）与规则加载顺序（900/901/规则/949）。
- [ ] 新增规则写清 `id`、`phase`、算子、`t:none` 与必要变换、链式条件、标签、版本、严重级别、误报条件与测试用例；ID 不与现有规则冲突。
- [ ] 异常评分模式下核对阈值与 Paranoia Level；记录每条规则的 `paranoia-level/*` 标签与 expected score。
- [ ] 排除项按路径/参数/规则 ID 最小化，放在正确文件（before 用 `ctl`，after 用 `SecRuleRemove*`）；注意引擎对规则 ID 范围的差异，不遗留无期限全局放行。
- [ ] 对 CL/TE 并存、重复头、非法请求行、编码/Content-Type 差异在代理层直接拒绝或统一解析；确认 WAF 与源站解析一致。
- [ ] 准备并回归正常业务误报语料与无害变异用例；在隔离靶场比对审计日志、代理日志与应用日志，记录失败分支（规则未加载、只记录未阻断、体超限、排除过宽）。
- [ ] 日志脱敏：只保留规则 ID、匹配变量名、分数、状态与必要元数据，不落盘完整凭据、Cookie、令牌或敏感请求体。

## 4. 来源与许可

- 上游原文：OWASP Core Rule Set（<https://github.com/coreruleset/coreruleset>，标签 `v4.32.0`，标签对象 `4d4b4a7a2d28c0157c3d4bd23d050d4d7440e95c`，提交 `8721d76b6a308862871bf9ce7f00f4886a49da10`，提交日期 2026-12-22，取得日期 2026-12-24，许可 Apache License 2.0，见 [LICENSE](上游原文/coreruleset-v4.32.0/LICENSE)）。上游为非 MIT 许可，**独立归档，不并入自写 MIT 内容**；详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，MIT 许可；证据状态为**静态摘录**，未加载引擎或执行测试。适用条件：仅用于授权隔离靶场、规则开发与防御性检测核对。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
