# OIDC discovery 与配置检查（R-IDN-20）

- 服务：HTTP/OIDC 身份提供方 ｜ 端口：`<PORT>` ｜ 动作：读取 discovery 与 JWKS，核对 issuer、端点、支持的流/范围、授权跳转及错误分支 ｜ 工具：`curl`、`jq` ｜ 适用系统与版本：curl 8.x、jq 1.6+；本地靶场为 Flask 模拟 OIDC 端点 ｜ 前提：获得授权；仅测试自有 OIDC 客户端和隔离靶场，不提交真实 client secret ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<ISSUER>`、`<CLIENT_ID>`、`<REDIRECT_URI>`、`<STATE>`、`<AUTH_CODE>` ｜ 证据状态：靶场实测

## discovery 与 issuer 核对

`curl -sS "http://<TARGET_IP>:<PORT>/.well-known/openid-configuration" | jq -r '.issuer, .authorization_endpoint, .token_endpoint, .jwks_uri, .userinfo_endpoint'`
条件：需要从一个已知 OIDC 服务发现端点读取配置、确认各端点地址时使用；端点前缀按实际服务替换。
作用：输出 issuer、授权端点、令牌端点、JWKS 地址和用户信息端点；若 issuer 与预期站点不一致，应排查代理、多租户或 issuer 配置错误。
`curl -sS "http://<TARGET_IP>:<PORT>/.well-known/openid-configuration" | jq -e --arg iss "<ISSUER>" '.issuer == $iss and (.response_types_supported | index("code")) != null and (.id_token_signing_alg_values_supported | index("RS256")) != null'`
条件：需要自动核对 issuer、是否支持授权码流、是否声明 RS256 签名算法时使用；`<ISSUER>` 填 discovery 预期的完整 issuer。
作用：条件成立时返回 `true` 且退出码为 0；任一条件不满足时返回 `false` 且退出码非 0，便于脚本判读。
`curl -sS "http://<TARGET_IP>:<PORT>/.well-known/openid-configuration" | jq -r '.scopes_supported[]'`
条件：需要确认服务声明的 scope 列表、检查是否暴露 `openid`、`profile`、`email` 以外的敏感范围时使用。
作用：逐行输出支持的 scope；本地靶场返回 `openid`、`profile`、`email`。缺少 `openid` 或声明了与业务无关的宽泛范围时应记录并复核。

## JWKS 检查

`curl -sS "http://<TARGET_IP>:<PORT>/jwks.json" | jq -r '.keys[] | [.kty,.kid,.alg,.use,.e] | @tsv'`
条件：需要检查签名公钥类型、kid、算法、用途和公钥指数时使用；JWKS 路径以 discovery 返回的 `jwks_uri` 为准。
作用：每行输出一个密钥的 `kty`、`kid`、`alg`、`use`、`e`；本地靶场返回 RSA、kid、RS256、sig、`AQAB`。出现空密钥集、`alg` 为 `none` 或对称密钥需记录为配置风险。
`curl -sS "http://<TARGET_IP>:<PORT>/jwks.json" | jq -r '.keys[0].n | length'`
条件：需要粗查 RSA 模数长度、确认不是短密钥时使用。
作用：输出模数字符串长度；本地 2048 位 RSA 公钥约为 342 个字符。该值只是长度粗查，严格密钥强度应以解析后的位数和签名验证结果为准。

## 授权端点与错误分支

`curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode 'response_type=code' --data-urlencode 'client_id=<CLIENT_ID>' --data-urlencode 'redirect_uri=<REDIRECT_URI>' --data-urlencode 'scope=openid profile' --data-urlencode 'state=<STATE>'`
条件：需要使用合法测试客户端、已注册回调、授权码模式和 state 获取正常跳转基线时使用。
作用：本地返回 302 以及包含 `code` 和原样 `state` 的回调地址；确认授权端点能签发授权码且 state 未被丢弃。
`curl -sS -o /dev/null -w '%{http_code}\n' --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode 'response_type=token' --data-urlencode 'client_id=<CLIENT_ID>' --data-urlencode 'redirect_uri=<REDIRECT_URI>' --data-urlencode 'scope=openid' --data-urlencode 'state=<STATE>'`
条件：需要确认服务端是否只允许授权码流、是否拒绝隐式 token 响应时使用。
作用：本地返回 400；若服务端返回 302 并把令牌放在 fragment/URL 中，应记录为隐式流误配置并评估令牌泄露面。
`curl -sS -o /dev/null -w '%{http_code}\n' --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode 'response_type=code' --data-urlencode 'client_id=<CLIENT_ID>' --data-urlencode 'redirect_uri=<REDIRECT_URI>' --data-urlencode 'scope=openid'`
条件：需要检查 state 参数是否强制、缺失 state 是否仍签发授权码时使用。
作用：本地返回 400 与 `invalid_request`；若缺失 state 仍返回 302，需要与登录 CSRF、授权码重放风险一起评估。
`curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' --get "http://<TARGET_IP>:<PORT>/authorize" --data-urlencode 'response_type=code' --data-urlencode 'client_id=<CLIENT_ID>' --data-urlencode 'redirect_uri=<REDIRECT_URI>.evil.invalid' --data-urlencode 'scope=openid' --data-urlencode 'state=<STATE>'`
条件：需要验证 redirect_uri 是否严格匹配注册值、是否允许后缀或子域绕过时使用；仅使用自有测试客户端和受控域名。
作用：本地对未注册回调返回 400 与 `invalid_redirect_uri`；若返回 302，需确认跳转目标是否可由攻击者控制，并记录回调校验缺陷。
`curl -sS -o /dev/null -w '%{http_code}\n' -X POST "http://<TARGET_IP>:<PORT>/token" -d 'grant_type=authorization_code&code=<AUTH_CODE>'`
条件：需要在未完成授权码兑换或使用无效授权码时检查令牌端点错误响应时使用；`<AUTH_CODE>` 为无效测试值，不提交真实 code。
作用：本地返回 400 与 `invalid_grant`；真实环境应以有效授权码测试 PKCE、redirect_uri 绑定和一次性使用。

## 预期输出与失败分支

- 本地 discovery 返回 issuer、授权/令牌/JWKS/userinfo 端点，条件校验返回 `true`；JWKS 返回一个 RSA 公钥且 `n` 长度约 342；合法授权请求 302 并携带 code 与 state；`response_type=token`、缺少 state、未注册 redirect_uri 均为 400；无效 code 换取令牌返回 400 `invalid_grant`。
- 常见失败包括路径或 issuer 尾部斜杠不一致、代理改写了 Host/前缀、scope 拼写错误、client_id 不属于当前 issuer、回调值包含额外路径或 URL 编码差异，以及授权端点返回 HTML 登录页导致 `jq` 解析失败。
- 返回 302 或 400 只代表当前测试参数的处理结果；还需核对授权码是否一次性、是否绑定 redirect_uri 与 PKCE、state 是否绑定用户会话，以及授权码/令牌是否出现在日志、Referer 或浏览器历史中。
- 本卡的 `/token` 分支只验证未授权错误响应，不替代完整授权码兑换、刷新令牌、ID Token 验签和密码重置等流程验证；完整协议检查可参考 [OAuth与OIDC检查](../../../../Web安全/操作命令卡/Web命令卡/OAuth与OIDC检查.md) 与 [OAuth与OIDC](../../../../Web安全/OAuth与OIDC/README.md)。

## 对应检测观测

- 身份提供方或反向代理日志出现 `/.well-known/openid-configuration`、JWKS、`/authorize`、`/token` 请求，以及 `invalid_request`、`unsupported_response_type`、`invalid_redirect_uri`、`invalid_grant` 等错误响应。
- 短时间重复探测 discovery/JWKS、枚举 response_type 或 scope、替换 redirect_uri 后缀/子域，以及来自同一来源的多次 400 响应，可作为授权参数枚举的观测线索。
- 浏览器开发者工具与网络日志可观察到 302 回调链路、state 是否原样返回，以及授权码是否进入日志或第三方资源；保留原始请求/响应用于核对。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 curl 8.x、jq 实测 discovery、JWKS、合法授权跳转以及未注册回调、`response_type=token`、缺少 state、无效 code 的错误分支。
- 工具来源与许可：curl 按 curl 项目许可证、jq 按 MIT；协议细节按 OpenID Connect Discovery 1.0 与 OAuth 2.0 文档核对。卡片只保留占位符和命令，不含真实主机、客户端凭据或测试输出记录。
