# OAuth 与 OIDC 配置检查（R-WEB-44）

- 服务：HTTP/OAuth 2.0 与 OIDC 身份提供方 ｜ 端口：`<PORT>` ｜ 动作：发现 OIDC 元数据、检查 JWKS 与授权端点对 redirect_uri、response_type、state 的校验 ｜ 工具：`curl`、`jq` ｜ 适用系统与版本：curl 8.x、jq 1.6+；本地靶场为 Flask OIDC 模拟端点 ｜ 前提：获得授权；拥有测试 client_id 与允许的回调地址；仅测试自有客户端 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<CLIENT_ID>`、`<REDIRECT_URI>`、`<AUTH_CODE>` ｜ 证据状态：靶场实测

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

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 curl 与 jq 实测 OIDC 元数据、JWKS、合法授权跳转以及非法 redirect_uri、unsupported_response_type、missing_state 错误分支；真实 token 兑换、PKCE 与 ID Token 验签按 OAuth/OIDC 文档核对；相关机制见 [OAuth与OIDC](../../OAuth与OIDC/README.md)。
