# OAuth 与 OIDC 配置检查（R-WEB-44，含 R-KALI-061 补写）

- 服务：HTTP/OAuth 2.0 与 OIDC 身份提供方 ｜ 端口：`<PORT>` ｜ 动作：发现 OIDC 元数据、检查 JWKS 与授权端点对 redirect_uri、response_type、state 的校验 ｜ 工具：`curl`、`jq` ｜ 适用系统与版本：curl 8.x、jq 1.6+；本地靶场为 Flask OIDC 模拟端点 ｜ 前提：获得授权；拥有测试 client_id、client_secret 与允许的回调地址；仅测试自有客户端与自签发的授权码 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<CLIENT_ID>`、`<REDIRECT_URI>`、`<AUTH_CODE>`、`<TOKEN_ENDPOINT>`、`<VERIFIER>`、`<CLIENT_SECRET>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-061 补写；原 R-WEB-44 段落保留原靶场实测）

## 发现元数据与 JWKS

`curl -sS "http://<TARGET_IP>:<PORT>/.well-known/openid-configuration" | jq '{issuer,authorization_endpoint,token_endpoint,jwks_uri,response_types_supported,scopes_supported}'`
条件：需要从一个已知 OIDC 服务发现端点读取配置、确认支持的流和密钥地址时使用。
作用：本地返回 issuer、`/authorize`、`/token`、`/jwks` 以及 `["code"]`、`["openid","profile","email"]`；字段名以服务实际响应为准。
`curl -sS "http://<TARGET_IP>:<PORT>/jwks" | jq '.keys[] | {kid,use,alg,n:length(.n)}'`
条件：需要检查签名公钥数量、算法与 kid 是否暴露异常或过短密钥时使用。
作用：本地返回一个 RSA 公钥，`kid`、`use`、`alg` 存在，`n` 长度约 342；若 JWKS 为空、算法为 `none` 或公钥过短应记录为配置问题。

## 授权端点参数校验

`curl -sS -D - -o /dev/null --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode "client_id=<CLIENT_ID>" --data-urlencode "redirect_uri=<REDIRECT_URI>" --data-urlencode 'response_type=code' --data-urlencode 'scope=openid profile' --data-urlencode 'state=teststate'`
条件：需要使用合法客户端、已注册回调、授权码模式和 state 获取正常跳转基线时使用。
作用：本地返回 302 与 `Location: <REDIRECT_URI>?code=<AUTH_CODE>&state=teststate`，确认基本授权流程、state 原样返回和 code 参数。
`curl -sS -D - -o /dev/null --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode "client_id=<CLIENT_ID>" --data-urlencode "redirect_uri=<REDIRECT_URI>.evil.test" --data-urlencode 'response_type=code' --data-urlencode 'scope=openid' --data-urlencode 'state=teststate'`
条件：需要检查 redirect_uri 是否严格匹配注册值、是否会被前缀/后缀/子域绕过时使用。
作用：本地对无效回调返回 400 与 `invalid_redirect_uri`；若服务端 302 到外部不可信回调，需记录为回调校验缺陷。
`curl -sS --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode "client_id=<CLIENT_ID>" --data-urlencode "redirect_uri=<REDIRECT_URI>" --data-urlencode 'response_type=token' --data-urlencode 'scope=openid' --data-urlencode 'state=teststate' -w ' code=%{http_code}\n'`
条件：需要确认服务端是否只允许授权码流、是否拒绝隐式 token 响应时使用。
作用：本地返回 400 与 `unsupported_response_type`；若接受 token 且回调可被重放，需评估令牌在 URL/Referer 中泄露风险。
`curl -sS --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode "client_id=<CLIENT_ID>" --data-urlencode "redirect_uri=<REDIRECT_URI>" --data-urlencode 'response_type=code' --data-urlencode 'scope=openid' -w ' code=%{http_code}\n'`
条件：需要验证 state 参数是否强制、是否允许缺失 state 导致登录 CSRF 风险时使用。
作用：本地缺 state 返回 400 与 `missing_state`；若服务端继续签发 code，应记录并与授权码绑定/重放问题一起评估。

## 预期输出与失败分支

- 本地元数据返回四个端点和支持的流/范围；JWKS 返回 RSA 公钥；合法授权请求 302 带 code 与 state；非法回调、`response_type=token`、缺少 state 分别返回 400 及对应错误文本。
- 常见失败包括错误 client_id、redirect_uri 未精确匹配、回调包含 URL 编码差异、缺少 scope、scope 拼写错误、state 校验/存储问题、授权端点不返回 Location 或被 WAF 拦截。
- 本地 `/token` 是用于检查响应的简化端点，未验证真实授权码换令牌、PKCE、刷新令牌和 ID Token 签名校验；这些分支应在具体提供方实现上按文档验证。
- 返回 302 或 400 只说明当前测试值被处理；需进一步验证 redirect_uri 匹配是否严格、code 是否一次性、state 是否绑定会话和令牌是否泄露到日志/Referer。

## 对应检测观测

- 认证/授权服务日志出现 `/.well-known/openid-configuration`、`/jwks`、`/authorize` 请求，以及非法 redirect_uri、unsupported_response_type、missing_state 等错误响应。
- 反向代理/WAF 记录异常 redirect_uri、scope 枚举和重复参数；身份提供方监控可对 redirect_uri 失配、大量授权失败和异常 client 行为告警。
- 浏览器开发者工具和网络日志可观察到 302 跳转链路、code/state 是否出现在 URL、Referer 或第三方资源请求中；保留这些证据用于评估泄露面。

## 授权码兑换与 PKCE（R-KALI-061 补写）

`curl -i -sS -X POST <TOKEN_ENDPOINT> -d 'grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<REDIRECT_URI>&client_id=<CLIENT_ID>'`
条件：公共客户端刚拿到授权码、需要按 RFC 6749 授权码模式兑换令牌时使用。
作用：以表单提交 `grant_type`、`code`、`redirect_uri`、`client_id`；`redirect_uri` 必须与授权请求时完全一致，成功返回 200 与 `access_token`、`token_type`（OIDC 还会返回 `id_token`）。
`curl -i -sS -X POST <TOKEN_ENDPOINT> -d 'grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<REDIRECT_URI>&client_id=<CLIENT_ID>&code_verifier=<VERIFIER>'`
条件：授权请求已带 `code_challenge`（PKCE），需要在兑换时提交对应 verifier 时使用。
作用：RFC 7636 要求在 token 请求带 `code_verifier`；服务器按记录的 `code_challenge_method`（S256 或 plain）变换后与 `code_challenge` 比对，一致才发令牌。
`curl -i -sS -X POST <TOKEN_ENDPOINT> -d 'grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<REDIRECT_URI>&client_id=<CLIENT_ID>&code_verifier=wrong-verifier-value'`
条件：需要确认服务端是否真的校验 PKCE、而不是忽略 verifier 时使用。
作用：用错误 verifier 兑换同一授权码，正确实现返回 400 与 `invalid_grant`；若仍返回令牌，说明 PKCE 校验缺失或未绑定到该 code。
`curl -i -sS -X POST <TOKEN_ENDPOINT> -u '<CLIENT_ID>:<CLIENT_SECRET>' -d 'grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<REDIRECT_URI>'`
条件：机密客户端需要 HTTP Basic 客户端认证时使用。
作用：RFC 6749 要求机密客户端在 token 端点认证；`-u` 发送 Basic 凭据，缺失或错误返回 401 与 `invalid_client`（可能带 `WWW-Authenticate`）。
`curl -i -sS -X POST <TOKEN_ENDPOINT> -d 'grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<REDIRECT_URI>&client_id=<CLIENT_ID>'`
条件：需要验证授权码一次性、以及重放后的处置时使用；这是把上面第一条命令原样再执行一次。
作用：同一 `code` 第二次兑换应被拒绝（`invalid_grant`）；RFC 6749 还要求服务端在可能时撤销此前基于该 code 签发的令牌，若第二次仍成功则记录为重放缺陷。

## 参数核对与勘误（R-KALI-061）

- `grant_type` 固定为 `authorization_code`；`code` 必填；`redirect_uri` 在授权请求中出现过时必填且必须逐字符一致；公共客户端必填 `client_id`，机密客户端必须做客户端认证（RFC 6749 §4.1.3）。
- 授权码本身有一次性与短时效要求：建议最长 10 分钟，绑定 client_id 与 redirect_uri；重复使用必须拒绝并 SHOULD 撤销已发令牌（RFC 6749 §4.1.2）。
- 错误语义按 RFC 6749 §5.2：`invalid_request`（缺参/重复参数/格式错误）、`invalid_client`（客户端认证失败，可返回 401）、`invalid_grant`（code 无效/过期/已撤销、redirect_uri 不匹配、签发给其他客户端）、`unsupported_grant_type`、`invalid_scope`。除特别说明外都是 HTTP 400。
- PKCE：verifier 为 43–128 个 unreserved 字符；S256 为 `BASE64URL(SHA256(ASCII(verifier)))`，服务器必须支持 S256，plain 仅为兼容；verifier 不匹配必须返回 `invalid_grant`（RFC 7636 §4.5/§4.6）。
- 原卡把 `/token` 当作简化检查端点、未验证真实兑换；本节命令要求实际实现支持授权码与可选 PKCE，若提供方是隐式流或客户端凭据流，token 请求参数不同，不能照搬。
- `curl -i` 保留响应头与状态码；令牌与 code 都是敏感材料，不要贴进共享文档，测试完按授权记录清理。

## 补写失败分支与检测观测（R-KALI-061）

- `redirect_uri` 少一个字符、协议或端口不同：返回 `invalid_grant`；先与授权请求里的原值逐字比对。
- 授权请求带过 `redirect_uri`、兑换时省略：按实现返回 `invalid_request` 或 `invalid_grant`，都不算成功；保持成对出现。
- 机密客户端未带 Basic 认证或 secret 错误：401 与 `invalid_client`；先确认 client 类型与注册的认证方式。
- 同一 code 第二次兑换成功：授权码一次性未落实，属于缺陷；结合是否撤销旧令牌评估影响，并保留两次请求与响应。
- PKCE 错误 verifier 仍换到令牌：服务端未校验或未绑定 code_challenge；若授权请求本身也没带 challenge，则 PKCE 实际未启用。
- 检测观测：token 端点出现同一 client/code 的重复兑换、`invalid_grant`/`invalid_client` 峰值、verifier 失配与 redirect_uri 不一致；身份提供方日志可按 client_id、code 前缀与来源 IP 关联，授权码与令牌值不应出现在日志正文。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 curl 与 jq 实测 OIDC 元数据、JWKS、合法授权跳转以及非法 redirect_uri、unsupported_response_type、missing_state 错误分支；真实 token 兑换、PKCE 与 ID Token 验签按 OAuth/OIDC 文档核对；相关机制见 [OAuth与OIDC](../../OAuth与OIDC/README.md)。
- 补写来源（R-KALI-061）：IETF RFC 6749《The OAuth 2.0 Authorization Framework》§4.1.2、§4.1.3、§5.2 与 RFC 7636《Proof Key for Code Exchange by OAuth Public Clients》§4.1、§4.5、§4.6，<https://www.rfc-editor.org/rfc/rfc6749.txt>、<https://www.rfc-editor.org/rfc/rfc7636.txt>；取得 2026-12-31 UTC；仅静态核对，未运行 curl、未连接任何授权端点；RFC 文本按 IETF Trust 许可，项目补写部分采用 MIT。
