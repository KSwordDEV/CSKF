# 登录、密码重置与账户接管链路（R-AUDIT-10）

## 标题与范围

本文拆解账户从「登录/找回」走到「身份标识绑定、二次认证、密码重置、外部身份回调、会话签发」全链路中导致账户接管的条件，给出可观测日志字段、误报边界与核对清单。适用对象为已获书面授权的自研应用、企业自有 SSO 集成与隔离靶场；不针对未授权第三方站点做批量枚举、短信轰炸或密码重置轰炸。

证据状态：**静态摘录**。上游 OWASP WSTG 六个固定章节与 LICENSE 原样保存在 [上游原文/](上游原文/README.md)，哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本文未启动被测应用、未跑浏览器矩阵、未触发任何真实邮件/短信/验证码，所有检测规则方向均为静态推导。上游原件采用 CC BY-SA 4.0，独立归档，不并入自写 MIT 内容。

相关库内已有材料（直接复用，不重复展开）：OIDC 代理与令牌验证源码见 [OIDC代理登录与会话/机制与源码拆解.md](../OAuth与OIDC/OIDC代理登录与会话/机制与源码拆解.md) 与 [检测映射.md](../OAuth与OIDC/OIDC代理登录与会话/检测映射.md)；WebAuthn 公钥凭据注册/断言见 [WebAuthn 拆解注释 README](../多因素认证/WebAuthn注册与断言校验/拆解注释/README.md)；Cookie 属性与会话存储见 [express-session 会话 Cookie 条件](../Cookie与会话/express-session：替换默认%20MemoryStore%20并明确会话%20Cookie%20条件.md)。

## 1. 链路总览：接管的五个等价入口

把「登录成功」看成服务端把某个外部凭据映射到内部主体 `account_id` 并签发会话的过程。攻击者不需要破解密码本身，只要控制以下任一映射即可接管：

1. **账号发现与凭据猜测**：枚举有效账号后定向撞库/猜重置码，或把用户名规范化差异（大小写、不可见字符、邮箱别名）映射到同一账号。
2. **标识绑定**：未验证邮箱就被信任（域名加组织、SSO 自动合并）；改邮箱/手机号不重认证；验证令牌没绑定到「原账号 + 当时那个地址」。
3. **重置令牌生命周期与投递污染**：低熵可猜、可复用、不过期、哈希明文落库、`userid` 参数可换、重置链接域名取自 `Host` 头、URL 令牌经 `Referer` 泄露给第三方。
4. **SSO 回调与关联混淆**：`state`/`nonce`/PKCE 未绑定发起登录的浏览器会话（登录 CSRF）；多 OP mix-up；用可变的 `email` 而非 `(iss, sub)` 做主键自动并号；UserInfo `sub` 与 ID Token `sub` 未核对。
5. **会话签发与固定**：登录成功后不更换预登录会话 ID、旧会话 ID 仍可用、重置密码/改邮箱后其他已登录会话不失效，或把预验证阶段遗留的身份绑定/待确认改邮箱链接留给真正的邮箱主人。

## 2. 机制与上游材料拆解

### 2.1 登录流程与枚举：响应差分而非只看状态码

- 登录响应差分：上游列出三组基准——有效凭据（`HTTP 200` 及长度）、有效用户错误密码（如 `Authentication failed.`）与不存在用户（如 `This user is not active...` 或 `Error: The username ... is not registered`）。原文指出「Generally the application should respond with the same error message and length to the different incorrect requests」（[04-Account_Enumeration...md](上游原文/wstg/document/07-Identity_Management/04-Account_Enumeration_and_Guessable_User_Account.md) 第 31–72 行）。
- 找回密码接口同样泄露存在性：`Invalid username: email address is not valid or the specified user was not found.` 与 `Valid username: Your password has been successfully sent...` 直接区分账号（同上文件第 116–123 行）。
- **现代前端/边缘层误报陷阱**：原文专门列出 Soft 404（自定义不存在模板仍回 `200 OK`）、SPA catch-all fallback（所有路径回同一个 `index.html`）、WAF/反自动化挑战页（用 `200` 而非 `403/429` 返回 JS 验证、`meta refresh` 或 challenge Cookie），并指出「Automated tools that treat any `200 OK` response ... as a valid account produce high false-positive rates」（第 125–133 行）。
- **三对照校准**：上游要求枚举前先用三类探针校准：已知测试自有账号、高熵随机不存在标识（如 `nonexistent-9f4c2a1b`）、含非法字符的畸形标识（区分 `400/422` 输入校验与不存在账号），比较状态码、`Content-Type`、重定向目标、长度与正面字段标记（第 133–152 行）。这比直接套字典可靠得多。
- **规范化与投递一致性**：修复条款要求规范化函数幂等且统一用于注册、重置发起与完成；`send password reset and verification emails to the address stored on the account, never to the one submitted in the request`（第 249–255 行）。这是「以提交参数投递令牌」和「以库内绑定地址投递」的关键分界：后者能显著压缩 Host/参数污染导致令牌改道投递的面。

### 2.2 邮箱验证与改邮箱绑定：验证令牌绑什么、绑定何时清理

来源：[05-Email_Address_Verification.md](上游原文/wstg/document/07-Identity_Management/05-Email_Address_Verification.md)。

- **信任面清单**：注册/登录/重置、SSO 关联与自动建号、邀请与按邮箱域名自动入组织、按域名映射角色或管理员（如 `@<DOMAIN>` 即管理员）、邮件审批登录或支付（第 31–41 行）。未验证地址却享有其中任一项，都是账户接管或越权入口。
- **验证令牌四个绑定维度**（第 49–55 行）：请求地址 A 的验证信后把账号地址改成 B，打开 A 的链接只能验证 A 且仅当 A 仍是当前地址（令牌须绑定地址而非只绑 `user_id`）；不能登着另一个账号把链接消费到别人身上；单次有效、过期、新令牌签发后旧令牌作废；链接域名不得取自未校验的 `Host` 头（上游原文第 55 行明确指出 Host 头污染会让受害者点击时把令牌送给攻击者主机）。
- **换邮箱三条件**（第 57–63 行、第 98–104 行）：当前密码或等效重认证（否则拿到会话/CSRF 就能把账号邮箱改成攻击者地址再走密码重置）；先验证新地址再替换旧地址，并通知旧地址且提供撤销入口；连续改到 B 再改到 C 时只有最新 pending 变更可确认，B 的旧链接必须失效；并发改地址竞态需服务端原子约束。
- **Pre-Account Hijacking（预占账号后合并接管）**（第 65–74 行）四类逐一对应测试账号对（A 模拟攻击者、B 模拟受害者）：
  1. *Classic and federated merge*：A 用 B 的未验证邮箱注册并设密码，B 用返回同邮箱的 SSO 登录后，检查系统是否合并账号且 A 的密码仍能登录。
  2. *Unexpired session*：A 保持注册后的登录会话，B 通过邮箱重置认领账号后，检查 A 的旧会话是否仍有效。
  3. *Trojan identifier*：A 预绑定自己控制的第二个 SSO 身份或手机号，B 认领后 A 的附加身份是否仍在。
  4. *Unexpired email change*：A 发起改到 A 地址的 pending 变更未确认，B 认领后 A 的旧确认链接是否仍可点。
  上游修复原则明确（第 100–103 行）：未经邮箱验证的账号被邮箱主人通过重置/SSO 认领时，必须结束其他会话，并清除验证前添加的密码、外部身份绑定与 pending 变更。这一条最常在实际业务「顺手合并同名邮箱」时漏掉。

### 2.3 邮件地址解析器差异：校验通过不等于投递到同一邮箱

[05-Email_Address_Verification.md](上游原文/wstg/document/07-Identity_Management/05-Email_Address_Verification.md) 第 76–88 行列出「应用校验为 `user@trusted.example`、实际投递到别处」的具体语法形态，第 104 行给出修复方向（用一个严格解析器，拒绝非必要语法，把解析后的地址而非原始字符串交给邮件库，域名决策只基于解析结果）：

- **Quoted local parts**：`"attacker@<OTHER_DOMAIN>"@<TRUSTED_DOMAIN>` 在标准语法里是合法地址，但「取第一个 `@` 后内容当域名」的自写代码会误判域名为 `<TRUSTED_DOMAIN>`。
- **注释形式**：`attacker@<OTHER_DOMAIN>(@<TRUSTED_DOMAIN>)` 能通过「包含 `@<TRUSTED_DOMAIN>`」的子串检查，而 `email.utils.parseaddr()` 等去注释解析器读出的是外部邮箱。
- **RFC 2047 encoded-word**：`=40` 是 `@` 的 Q 编码，若校验器不解码而发送库解码，域名判断与实际投递地址分离。
- **Source route / percent / bang**：`@<TRUSTED_DOMAIN>:attacker@<OTHER_DOMAIN>`、`attacker%<OTHER_DOMAIN>@<TRUSTED_DOMAIN>`、老式 `!` 路由仍可能被部分组件解释；另有 Unicode 字符规范化后变成 `@`、引号或尖括号的差异。

核对要点：对域名白名单/角色映射（例如 `@<ORG_DOMAIN>` 自动成为组织成员）测试以上变体，但目标邮箱只用自己控制的两个测试邮箱；不要在生产环境向他人邮箱投递验证信。防御侧比较「应用存储并展示的邮箱字符串」与「邮件网关实际投递 `To` 信封地址」是否一致。

### 2.4 密码重置：熵、单次性、绑定对象与回调/链接污染

来源：[08-Weak_Password_Change_or_Reset_Functionalities.md](上游原文/wstg/document/08-Authentication/08-Weak_Password_Change_or_Reset_Functionalities.md)。

- **流程不能弱于登录**：「The password reset process ... should be at least as secure as the usual authentication process」，并点名重置流程绕过 MFA 的风险（第 29–33 行；修复第 208 行再次强调）。若登录强制 MFA 而凭重置链接直接改密并直接登录，攻击者只需控制邮箱/短信即可绕过第二因素。
- **令牌生成与存储**：邮件链接令牌建议至少 **128 bit（32 hex）**、CSPRNG 生成，明确反对 `md5($email)`/`sha256($email)` 等已知值哈希与弱 GUID 随机源（第 96–100 行）；数据库应存哈希值而非明文令牌，防库拖后批量重置（第 102 行）；链接用 HTTPS、单次使用后失效、未使用也应过期（上游建议很少超过一小时，第 84–94 行）；若用 JWT 实现须做签名算法白名单与密钥强度检查（第 104 行）。
- **令牌与主体绑定**：链接或最终提交参数里带 `userid` 时（上游示例 `reset.php?userid=1&token=123456`），必须确认令牌本身绑定且服务端核对目标 `user_id`，改 `userid` 或换账号会话不能重置别人密码（第 106–108 行、第 188–190 行）。
- **Host 头污染（重置链接域名伪造）**：「If the application trusts the value of the `Host` header and uses this to generate the password reset link, it may be possible to steal tokens by injecting a modified `Host` header into the request」（第 110–112 行）。机制是攻击者用受害者邮箱发起重置但把 `Host`（或前端可注入的 `X-Forwarded-Host`）写成自己控制的地址；受害者点击邮件链接后请求落到攻击者主机，URL 中令牌随之交给攻击者。核对时应同时验证：应用是否只用配置固定外部域名（如 `https://<固定域>`）生成链接、反向代理是否重写并覆盖外部 `X-Forwarded-Host`、发信队列是否缓存了发起请求时的 Host。
- **Referer 第三方泄露**：重置 URL 带 `?token=...` 时若页面加载第三方统计、图片或 JS，完整 URL 可能进入 `Referer` 外发（第 114–128 行）；上游要求检查 `Referrer-Policy` 并避免重置页加载第三方资源（第 209–210 行）。进一步核对：令牌消费后是否立即用无令牌的干净 URL 跳转（`history.replaceState` 或服务端 302 到无 token 地址）以及落地页是否仍携带 query token。
- **改邮箱绕过改密重认证**：上游示例说明「登录态改密码要求当前密码，但改邮箱不要求重认证」会让临时拿到会话的攻击者先换邮箱再走重置流程（第 178–182 行）。核对必须覆盖「改密码、改邮箱、改手机号、改 MFA、改备用恢复方式」统一要求重认证。
- **CSRF 与限流**：改密表单无重认证且无 CSRF 防护时可被跨站提交（第 192–198 行）；重置触发邮件/短信及提交令牌接口都需限流，同时注意账号级硬锁定可能反过来被用来拒绝服务（上游第 35–39 行指出锁定虽防爆破却可能让合法用户无法重置，故应优先采用 IP+账号维度渐进延迟与验证码而非永久锁死）。

### 2.5 手机号、SMS 与 OTP 绑定：6 位数字熵与运营商信任边界

来源：[10-Multi-Factor_Authentication.md](上游原文/wstg/document/08-Authentication/10-Multi-Factor_Authentication.md) 与上述重置章 SMS 节（第 140–170 行）。

- **6 位数字仅约 20 bit**：重置章第 146 行指出六位数字码「only provides ~20 bits of security」，因此必须依赖短有效期、单次使用、提交次数锁定/限流和发送频率限制；允许新旧多个 OTP 同时有效会直接放大命中面（MFA 章第 121–124 行问「Are multiple OTPs valid at once? ... tied to the correct user account」）。OTP 必须绑定具体用户与具体登录/重置事务，不能拿账号 A 申请的验证码通过账号 B 的校验。
- **窗口宽度与爆破率**：MFA 章第 134–141 行给出模拟每秒 10 次请求下不同有效窗口码数（当前 ± 偏移）的命中概率表：仅接受 1 个有效码时 1 小时成功率 `4%`、24 小时 `58%`；接受 3 个窗口码时 24 小时达 `92%`；接受 7 个窗口码时 12 小时达 `95%`、24 小时 `99%`。这说明「为了兼容时钟偏移把有效窗口开得很宽」配合宽松限流会迅速削弱 TOTP；服务端必须限制单次事务尝试次数而不是只靠码本身过期。
- **多步登录跳步与多入口绕过**：MFA 章第 40–63 行要求覆盖主登录页、安全敏感操作、联邦登录、移动/API 接口、非 HTTP 协议和调试入口；第一步密码通过后直接强浏览到后台或直接调业务 API 若就能访问，说明服务端把「已通过第一因素」写进了过早升级的会话状态而没有服务端强制第二因素门槛。另核对按 `X-Forwarded-For` 来源 IP 豁免 MFA（第 57 行，若直接信任客户端伪造头则失效）、非标准头（如 `X-Debug`）豁免、breakglass 硬编码账号、以及本地登录与联邦登录合并时联邦侧无 MFA 导致绕过（第 55–61 行）。
- **手机号变更视同绑定新认证器**：上游第 157–160 行引用 NIST SP 800-63B-4 将公共电话网 SMS/语音码列为 **restricted authenticator**（受限认证器，因 SIM swapping、号码携转/porting 风险），要求组织接受风险并提供非电话网替代因子（认证器 App、安全密钥）；「changing the registered phone number ... counts as binding a new authenticator」——所以换手机号必须采用与新增 MFA 方法同级的认证强度，并通过另一通道（如邮箱或站内通知）告知用户变更。若换手机号只要求已登录会话而不要求当前密码/强认证，攻击者偷到会话即可把手机号改到自己的卡上再重置密码。
- **短信重发轰炸与成本**：上游重置章第 158–162 行与 MFA 章第 151–155 行强调国际/溢价号码费用与骚扰风险。测试时只向自己控制的测试手机号发极少量消息，绝不写批量发送循环。

### 2.6 SSO/OIDC 回调、邮箱关联与回调污染

来源：[13-OpenID_Connect_Relying_Party.md](上游原文/wstg/document/08-Authentication/13-OpenID_Connect_Relying_Party.md)；更深代理实现可交叉阅读库内 [OIDC代理登录与会话/机制与源码拆解.md](../OAuth与OIDC/OIDC代理登录与会话/机制与源码拆解.md)。

- **先区分三种业务语义**：上游第 29–34 行要求区分外部 OP 登录（Login with an external OP）、把外部身份绑定到已登录本地账号（Linking）和信任 OP 邮箱声明做账号找回（Account recovery）。同一条「拿 OP 返回 email 查本地用户」的代码被这三处共用，是 SSO 接管的常见根因：登录可以按稳定主体查库，账号找回和关联绝不能无条件只看 email。
- **Discovery / `issuer` 绑定与 mix-up**：第 36–41 行要求 discovery 返回的 `issuer` 与预期值做精确字符串匹配（不同路径、末尾斜杠、scheme 或大小写、攻击者主机差异都不能放行），并与抓取 metadata 所用 issuer URL 一致；确认 RP 不跟随不可信 metadata 中的 `authorization_endpoint`/`token_endpoint`；多 OP 场景测试「向 OP A 发起登录、把 OP B 的回调当结果提交」，RP 须能识别，并参考 RFC 9207 与 RFC 9700 §4.4。若 RP 支持用户传入 `issuer`/标识符动态 discovery，应只允许白名单 HTTPS 元数据地址，避免攻击者指定自家 OP 签发身份。
- **ID Token 声明矩阵**：第 47–55 行给出逐项变异预期：错 `iss` 拒、错或缺失 `aud`/意外 `azp` 拒、过期 `exp` 拒、重放 `nonce` 或 RP 发过 `nonce` 但缺失时拒、拿另一个测试账号的合法令牌替换时绝不能把受害者本地账号会话签给替换主体（不要伪造生产 OP 签名，用隔离实验 OP 或自有测试租户）。第 57 行还要求：用 access token 调 UserInfo 时，若返回的是主体 B 而 ID Token 主体是 A，必须拒绝或正确对齐——核对 `UserInfo.sub` 与 ID Token `sub` 相等。
- **邮箱不作为主键**：第 61–67 行核心原则 `OIDC email claims are not a stable account primary key`，修复第 91 行明确 `Key local accounts on (iss, sub)`，email 只是需要验证的联系属性；`email_verified=false` 或缺失时不得仅据此建号/并号（第 63 行）；两个不同 OP 断言相同 email 也不得自动合并（第 67 行）。第 66 行还要求本地邮箱从 X 改到 Y 后，旧为 X 签发的验证/重置/关联令牌立即失效。
- **登录 CSRF 与混淆代理关联（回调污染到受害者会话）**：第 65 行描述了极具体的过程——在浏览器 1 以受害者账号 V 登录 RP；在浏览器 2（隐私窗口）以攻击者 A 登录 OP 并发起「连接外部身份」或 OP 登录，得到属于 A 会话的 `code` 和 `state`；把回调 URL 交给 V 的浏览器打开。安全行为是在**回调入口就拒绝**，因为 `state`（以及对应 `nonce` 或 PKCE `code_verifier`）属于另一个浏览器/会话发起的事务，而不是「先登录成 V 再把 A 的身份悄悄挂到 V 名下」。上游特别强调「The linking or login transaction must be bound to the same user agent and RP session that started it, not only to a bearer `state` value an attacker can move between browsers」。
  - 拆解其攻防含义：如果应用只校验「`state` 在数据库里存在且未过期」而不校验它绑定的会话 Cookie/浏览器上下文与发起时一致，攻击者把自己发起流程得到的合法 `state`+`code` 作为可搬运凭据送给受害者浏览器，就能把攻击者的外部身份绑进受害者账号（之后攻击者用自己的 SSO 登录受害者账号）。反过来，若 `code` 一次性且 `redirect_uri` 精确匹配固定注册地址，可进一步压缩回调被改道转发的空间。
  - `redirect_uri` 与回调污染核对点（机制推导，本文补写）：检查 RP 发授权请求与换 token 时使用的 `redirect_uri` 是否写死为配置值，而非从请求 `Host`/`X-Forwarded-Host`/`Referer` 或 `next`/`return_to` 参数动态拼接；`redirect_uri` 不匹配会导致换 token 失败或授权码发往非预期回调路径，而 `next` 参数若允许外部绝对 URL 还可能造成开放重定向与附带 code/token 泄露。这两项在 WSTG 本章未单列条款，落地时应在授权服务器配置与客户端回调代码中一并核对。

### 2.7 会话固定与接管后持久化条件

来源：[03-Session_Fixation.md](上游原文/wstg/document/10-Session_Management/03-Session_Fixation.md)。

- **判定标准**：第 26–67 行对比了未登录时下发 `JSESSIONID`、登录 POST 响应若**没有**新的 `Set-Cookie`，则预登录会话 ID 继续携带登录后权限（「As no new cookie has been issued upon a successful authentication, the tester knows that it is possible to perform session hijacking unless the integrity of the session cookie is ensured」）。安全响应在登录成功时换发全新 `Set-Cookie`（第 73–79 行），且必须确认旧 ID 在服务端已失效——把旧 `JSESSIONID` 重放到认证页面应被拒绝（第 81 行）。只在前端改个 cookie 名或只签发新 cookie 但旧会话记录仍在服务端有效，同样可被接管。
- **强制 Cookie 测试法**（第 83–101 行）：记录未登录 cookie jar 快照（排除 `__Host-`/`__Secure-` 前缀 Cookie），以测试受害者账号登录并调用敏感功能后恢复快照；再到攻击者会话逐个回填快照里的非完整性保护 Cookie 触发同一功能，最后用双浏览器/双机排除基于设备指纹误判（第 101 行）。该测试针对「网络位置攻击者写入非 HSTS Cookie」场景，并强调全站 HSTS 才是阻断此类写入的基础。
- **接管后持久化横向核对**（综合 2.2/2.4/2.6 与补写）：账户被短暂接管后攻击者留下的持久化钩子通常有四处——预占阶段添加的外部身份/手机号、pending 改邮箱确认链接、改邮箱前未吊销的会话、MFA 恢复码/备用因子。修复与检测都应在「重置密码成功、邮箱变更完成、账号认领完成」时统一触发：撤销既有会话（或至少非当前会话）、清理未完成的变更与未验证前建立的附加身份，并向旧邮箱/通知渠道发送可撤销告警。`__Host-` Cookie 前缀（无 `Domain`、仅 Secure、Path=/）可限制子域写入会话 Cookie 的空间，但不能替代登录后会话轮换。

## 3. 隔离靶场验证样例（仅回环/文档网段）

以下命令模板只用于自有靶场或本地代理观察，占位符须先替换；主动请求频率保持人工逐条触发。

```bash
# 1) 三组校准探针（仅在授权靶场执行；<BASE_URL> 例如 https://127.0.0.1:<PORT> 或 https://<测试子域>）
curl -sS -o /tmp/r1.body -D /tmp/r1.hdr "https://<DOMAIN>/api/users/<VALID_TEST_USER>"
curl -sS -o /tmp/r2.body -D /tmp/r2.hdr "https://<DOMAIN>/api/users/nonexistent-9f4c2a1b"
curl -sS -o /tmp/r3.body -D /tmp/r3.hdr "https://<DOMAIN>/api/users/bad%21user"
wc -c /tmp/r1.body /tmp/r2.body /tmp/r3.body

# 2) Host 头污染检查：确认邮件链接域名是否来自请求头而非固定配置
#    仅在靶场邮件捕获器（如本地 SMTP 捕获服务，收件箱为测试信箱 <TEST_INBOX>）中查看邮件正文链接域名
curl -sS -X POST "https://127.0.0.1:<PORT>/forgot-password" \
  -H "Host: <DOMAIN>" -H "X-Forwarded-Host: <TEST_ONLY_DOMAIN>" \
  -H "Content-Type: application/json" -d '{"email":"<TEST_EMAIL>"}'

# 3) 会话固定核对：登录前保存 Cookie，登录后对比新会话标识并单独重放旧标识
curl -sS -c /tmp/pre.cookies "https://127.0.0.1:<PORT>/login" -o /dev/null
# 执行登录（省略具体凭据），再用旧 Cookie 请求受保护资源，预期应返回 401/403 或跳转登录
curl -sS -b /tmp/pre.cookies -o /dev/null -w "%{http_code}\n" "https://127.0.0.1:<PORT>/account"
```

预期与安全判据：Host/X-Forwarded-Host 测试的邮件链接域名若变成 `<TEST_ONLY_DOMAIN>`（非固定配置域名）即判污染候选；登录后旧 Cookie 仍能访问 `/account` 且返回私有数据才构成会话固定证据。注意 `Host` 头若被前置代理强制覆盖，后端拿到的仍是正确 Host，此时直接对应用源站直连端口测试与对公网入口测试结论可能不同，两者都要记录拓扑位置。

## 4. 检测观测与核对清单

### 4.1 信号与日志字段

日志采集前提：反向代理与应用审计时钟统一（NTP 偏差记录），应用审计日志写入不可被应用管理员随意删除的位置；**默认不记录明文密码、重置令牌、OTP 码、完整 `Authorization` 头或完整 Session Cookie**，URL 查询串中的 `token` 参数在代理日志中脱敏或只保留参数名。

| 观测面 | 关键日志/事件字段 | 可疑信号（需组合判断） | 误报边界 |
| --- | --- | --- | --- |
| 代理/接入层访问日志 | `timestamp`、`src_ip`（注明是否来自可信代理覆写的 `X-Forwarded-For`）、`method`、`uri_path`（去 query）、`status`、`bytes_out`、`referer`（脱敏）、`host`、`x_forwarded_host`（是否外部传入）、响应时延 | 同一来源对 `/forgot-password`/`/reset`/`/login` 短窗口高频提交且伴随多个不同目标标识；外部请求携带 `X-Forwarded-Host` 且与 `Host` 不同 | 企业 NAT 出口/移动网络下大量用户共享 IP；WAF/反爬挑战页同样返回 200 与高变体长度，不能按状态码直接判撞库成功 |
| 登录审计事件 | `event_type`（如 `login_failed`/`login_success`/`mfa_challenge_passed`）、`account_id`（内部 ID）、`identifier_hash`（规范化后账号哈希）、`auth_method`（local/oidc/passkey）、`mfa_status`、`session_id_hash_prefix`、`user_agent_hash` | 同一 `identifier_hash` 前多次失败后成功且 `src_ip`/`user_agent` 突变；新设备首次登录后立即改邮箱/加 SSO 绑定/改手机号 | 用户换手机、忘记密码后重试、密码管理器自动填充旧密码；IP/UA 变化本身不构成入侵证据 |
| 密码重置事件 | `reset_requested`/`reset_completed`、`account_id`、令牌 ID（或哈希）而非明文令牌、触发来源 IP、投递目标邮箱/手机号的后四位掩码、`used_at`、`expires_at`、完成时 `revoked_sessions_count` | 重置发起与完成来自不同 IP/ASN 并非直接恶意（常为用户转发邮件/换网）；更可信异常是同一令牌哈希出现第二次消费、或重置完成后极短时间内在另一设备改绑邮箱/MFA | 邮件安全网关沙箱预取链接（link scanner）可能造成链接「被访问但未完成改密」，不能仅凭 GET 请求判 token 已用 |
| 邮箱/手机号绑定事件 | `email_change_requested`/`email_change_confirmed`、`old_email_masked`、`new_email_domain`、是否完成重认证标志 `reauth_performed`、旧地址撤销链接点击事件、验证令牌绑定的地址哈希 | `reauth_performed=false` 且随后发生 `password_reset_completed`；未验证邮箱账号被授予组织/角色；地址变更 pending 期间旧确认链接仍被消费 | 部分产品设计上允许已登录会话直接换绑未验证邮箱但限制权限——核对权限授予点，不把「可填新邮箱」误判为「已信任新邮箱」 |
| OIDC / SSO 事件 | `issuer`、`client_id`、`sub`、`state_hash`（不记明文）、`nonce_present`、`pkce_used`、`code_exchange_status`、`email_verified`、关联目标 `account_id`、浏览器会话 ID 哈希前缀 | 同一 `sub` 在短时间内关联到多个不同本地 `account_id`；回调到达时携带的 `state` 不属于当前浏览器会话上下文；`iss` 尾斜杠/大小写差异仍被接受（配置审计发现） | 用户在正常 SSO 登出重登产生新 `code`；合法的 IdP 侧 `sub` 不变而 email 改号属常见场景，不能因 email 变化本身告警合并失败 |
| 会话生命周期 | 登录成功前后 `session_id_hash_prefix` 是否变化、旧会话 ID 被使用时的拒绝日志、`session_revoked` 原因码（`password_reset`、`email_change`、`logout_all`） | 登录成功后旧 `session_id_hash_prefix` 继续访问高权限接口；密码重置后其他长期会话未失效 | 无状态 JWT 在未过期前无服务端会话表可查，「旧会话仍在访问」可能源于 JWT 未做撤销列表/短 TTL 设计，需先区分会话模型 |

ATT&CK 对照（仅作防御分类参考，命中不等于攻击成立）：使用已接管的有效凭据登录对应 `T1078`（Valid Accounts）；针对登录/OTP 的猜测尝试方向对应 `T1110`（Brute Force）。密码重置 Host 污染与 SSO 状态绑定类缺陷在 ATT&CK 中不宜硬套单编号，写规则时按具体行为核对，未核实处标「写卡时核对」。

### 4.2 逐项核对清单（授权环境）

- [ ] 登录、找回、用户名/邮箱查询接口在「存在用户密码错 / 不存在用户 / 畸形输入」三组对照下，错误文案、HTTP 状态、`Content-Type`、响应长度分布是否一致；SPA fallback/WAF 200 页面是否已做基线排除。
- [ ] 注册和邮箱规范化是否幂等（前后空格、大小写、Unicode NFC/NFKC、不可见控制字符策略明确），存储层是否有规范化值唯一约束，重置/验证邮件是否一律发往库内已存地址而非请求参数地址。
- [ ] 未验证邮箱是否完全拿不到域名映射角色、组织邀请接受、SSO 自动并号与找回能力；邮箱验证令牌是否绑定 `account_id + 当时地址`、单次、限时、改地址或重发即失效。
- [ ] Pre-Account Hijacking 四项（合并后密码残留、认领后旧会话未清、认领后 A 的附加 SSO/手机号残留、认领后旧 pending 改邮箱链接仍有效）是否全部阻断。
- [ ] 邮件地址解析是否统一用严格解析器，`"` 包裹本地段、`(...)` 注释、encoded-word、`%`/`!`/source route 被明确拒绝或解析后归一，域名判断与实际 SMTP 信封投递域名一致。
- [ ] 改邮箱、改手机号、关/改 MFA 是否都要求当前密码或强认证重认证；新邮箱先验证再生效，旧邮箱收到通知与撤销通道；并发多次改绑只有最后一笔生效。
- [ ] 重置令牌是否 >=128 bit CSPRNG、库内哈希存储、单次消费、短有效期、与 `user_id` 服务端绑定；提交参数中的 `user_id` 改动是否被拒绝。
- [ ] 重置/验证链接域名是否来自服务端固定配置而非 `Host`/`X-Forwarded-Host`；前置代理是否剥离外部传入的 `X-Forwarded-Host` 并覆写 `X-Forwarded-Proto`；重置落地页是否无第三方资源、`Referrer-Policy` 为 `no-referrer`/`strict-origin` 且消费后跳干净 URL。
- [ ] 密码重置是否不绕过 MFA（或重置后首次登录仍强制 MFA）；改密/重置成功后是否撤销其他活动会话（或按明确文档策略缩短 JWT 撤销窗口并通知用户）。
- [ ] SMS/语音 OTP 是否约 20 bit 下配置了严格尝试次数上限、短有效期、新码作废旧码、OTP 绑定当前用户/事务、发送频率与费用上限；手机号换绑是否按新增 MFA 强度认证并经第二通道通知；是否提供非 PSTN 第二因素。
- [ ] OIDC 是否以 `(iss, sub)` 为本地账号键，`iss` 精确匹配，`aud`/`azp`/`exp`/`nonce` 逐项校验，UserInfo `sub` 与 ID Token `sub` 一致；登录/关联的 `state`+PKCE verifier/`nonce` 是否绑定发起时的 RP 会话与浏览器，而非可跨浏览器搬运的 `state` 字符串。
- [ ] 登录成功、权限提升、MFA 通过时是否先作废旧会话再签发新会话 ID，旧 ID 重放已验证返回拒绝。

## 5. 来源与许可

- **上游来源与固定版本**：OWASP Web Security Testing Guide，仓库 `https://github.com/OWASP/wstg`，固定 commit `9416755578669d3ba84bfcd95b88f32581debaa3`（提交时间 `2026-12-23T17:51:44-05:00`），取得时间 **2026-12-24**。库内归档：`上游原文/wstg/document/` 下 6 个文件及 `上游原文/wstg/LICENSE`，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，清单说明见 [上游原文/README.md](上游原文/README.md)。
- **许可**：上游 WSTG 文本为 Creative Commons Attribution-ShareAlike 4.0 International（CC BY-SA 4.0），**独立归档，不并入自写 MIT 内容**；上游片段以短句引用方式使用并注明文件与行号。本文自写中文拆解、检测观测与核对清单由本项目补写，采用 MIT 许可；示例命令与日志字段名为本文补写示例，不含真实凭据或真实目标。
- **适用条件与证据状态**：证据状态为 **`静态摘录`**。结论基于固定版本 WSTG 章节文本核对与机制推导，未在本机运行应用、未执行枚举或邮件/短信触发、未实测浏览器/框架行为。应用到具体框架（如 Django、Rails、Spring Security、Express、NextAuth/Auth.js 等）时，须先确认其默认配置与本库所列通用模式的差异；对第三方系统开展任何验证前须取得明确书面授权。
