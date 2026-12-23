# ConsentFix 与 OAuth 本地回调验证（R-IA-12）

- 服务：OAuth 授权码流程、本地回环回调与 ConsentFix 类链路核对 ｜ 端口：本地测试服务监听端口（占位符） ｜ 动作：模拟授权端点、捕获回调参数、交换授权码、验证授权码重放与错误回调分支、查看本地审计记录 ｜ 工具：Python 3 HTTP mock、curl、jq、浏览器/代理人工核对 ｜ 适用系统与版本：WSL2 Kali GNU/Linux Rolling；Python 3、curl、jq；本地浏览器 ｜ 前提：仅在本地 mock 或书面授权的测试租户操作；不注册真实应用、不诱导真实用户、不收集真实 token；回调只指向自有测试监听 ｜ 占位符：`<AUTH_ENDPOINT>`、`<TOKEN_ENDPOINT>`、`<AUDIT_ENDPOINT>`、`<CLIENT_ID>`、`<REDIRECT_URI>`、`<URLENCODED_REDIRECT_URI>`、`<STATE>`、`<SCOPE>`、`<AUTH_CODE>` ｜ 证据状态：靶场实测

## 授权请求与本地回调

`curl -s -D - -o /dev/null "<AUTH_ENDPOINT>?client_id=<CLIENT_ID>&response_type=code&redirect_uri=<URLENCODED_REDIRECT_URI>&state=<STATE>&scope=<SCOPE>" | grep -i '^Location:'`
条件：需要在本地 mock 或授权测试租户上观察授权端点是否把授权码和 state 放入重定向地址时使用；`<AUTH_ENDPOINT>` 为测试授权端点，`<CLIENT_ID>` 为测试客户端标识，`<URLENCODED_REDIRECT_URI>` 为已登记的本地回环回调地址，`<STATE>` 为随机测试值。
作用：本机 mock 返回 `302`，`Location` 为本地回环回调并携带 `code` 与 `state`；这说明授权码会出现在回调 URL 查询串中。证件或记录中只保存参数名和占位值，不记录真实授权码、真实用户会话或可重放的 token。
`curl -s "<REDIRECT_URI>?code=<AUTH_CODE>&state=<STATE>"`
条件：需要在本机监听本地回环回调并确认客户端收到的查询参数时使用；`<REDIRECT_URI>` 为授权请求中的回调地址，`<AUTH_CODE>` 与 `<STATE>` 为测试流程产生的占位值；只在本机回环地址上用测试值执行。
作用：本机回调端点返回收到的 `code` 与 `state` 参数；真实客户端必须在服务端或本地代码中校验 state 与当前会话绑定，并检查回调来源与协议，不能只把回调 JSON 原样转发。
`curl -s -X POST "<TOKEN_ENDPOINT>" -H 'Content-Type: application/x-www-form-urlencoded' --data "grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<URLENCODED_REDIRECT_URI>&client_id=<CLIENT_ID>" | jq -r '.token_type, .scope'`
条件：需要用授权码向本地或授权测试令牌端点换取 token 并核对响应字段时使用；`<TOKEN_ENDPOINT>` 为测试令牌端点，`<AUTH_CODE>` 为尚未使用的测试授权码。
作用：本机 mock 返回 `Bearer` 与 `openid offline_access` 等字段；真实租户还应核对 `expires_in`、`id_token` 签名、audience、nonce 与 scope，令牌只在测试内存中使用，不写入卡片、截图或提交记录。
`curl -s -o /dev/null -w '%{http_code}\n' -X POST "<TOKEN_ENDPOINT>" -H 'Content-Type: application/x-www-form-urlencoded' --data "grant_type=authorization_code&code=<AUTH_CODE>&redirect_uri=<URLENCODED_REDIRECT_URI>&client_id=<CLIENT_ID>"`
条件：需要在第一次成功换票后检查授权码重放分支时使用；重复使用同一 `<AUTH_CODE>`，不要对真实租户反复重放。
作用：本机 mock 在授权码已使用后返回 `400` 与 `invalid_grant`；真实授权服务器是否立即失效还受客户端配置、时钟与服务器实现影响，应以错误响应和审计时间线为准。
`curl -s "<AUDIT_ENDPOINT>" | jq 'map(.event)'`
条件：需要核对本地 mock 是否记录了授权、回调与换票事件时使用；`<AUDIT_ENDPOINT>` 为本地 mock 的审计只读端点，不连接真实日志租户。
作用：本机审计输出按时间顺序包含 `authorize`、`callback`、`token` 事件，并可区分成功与失败换票；真实环境的对应证据应转向身份提供商的登录日志、应用审计日志与网关日志。

## 授权边界与判读

- 本机只验证了本地 HTTP mock 的授权码回调、单次换票、错误 redirect_uri 与授权码重放分支；没有连接真实身份提供商、没有注册真实应用，也没有对真实租户修改 consent 或 redirect URI。
- ConsentFix/非法同意链路的核对重点是应用注册、redirect URI、scope、客户端类型、state/nonce、PKCE 与用户同意记录；测试租户中的管理员同意、用户同意限制与条件访问策略属于授权侧文档核对项，不能由本地 mock 推断。
- 本地回环回调（`http://localhost` 或回环地址）可能被同一终端上的其他进程观察；在授权测试中应使用独立测试账号、最短有效期和隔离浏览器配置，结束后吊销测试 token 与删除测试应用。
- 相关阅读：[HTML-smuggling.md](HTML-smuggling.md) 的页面下载链、[ClickFix类交互诱导.md](ClickFix类交互诱导.md) 的交互诱导，以及 [邮件认证绕过分析.md](邮件认证绕过分析.md) 的邮件侧核验。

## 预期输出与失败分支

- 本机实测覆盖：授权端点返回 `302` 且 `Location` 携带 `code`/`state`；本地回调收到这两个参数；令牌端点首次返回 `Bearer` 与 `openid offline_access`；同一授权码再次换票返回 `400 invalid_grant`；错误 redirect_uri 换票返回 `400 invalid_grant`；审计端点能看到 `authorize`/`callback`/`token` 事件。
- 常见失败包括：`redirect_uri` 必须与登记值完全匹配，尾斜杠、主机名、端口或 URL 编码差异都会触发 `invalid_request`/`invalid_grant`；授权码过期、被重复使用或客户端类型不匹配会被拒绝；state 不匹配应终止流程并记录；本地端口被占用或回调监听未启动会使浏览器显示连接失败。
- 演示 ConsentFix 类流程时只在授权测试环境进行，不向真实用户展示伪造同意页，不收集真实授权码或 token；若测试中出现真实账号登录或真实租户告警，立即停止并清理测试应用、会话与日志副本。

## 对应检测观测

- 身份提供商侧关注授权请求中的 `client_id`、`redirect_uri`、`scope`、`response_type`、`state` 与同意结果；审计日志可关注应用注册变更、redirect URI 变更、管理员同意与授权码兑换事件。
- 终端/代理侧关注回环回调端口监听、浏览器历史与下载记录、异常的 `Location` 跳转和短时间重复换票；不要把本地 mock 输出当作真实租户的审计证据。
- 邮件与聊天投递侧关注指向 OAuth 授权页面的链接、诱导同意文案与短链接；真实租户的登录日志、应用审计与邮件网关日志应按时间线对齐。

## 来源与许可

- 项目自行补写，MIT 许可；在 WSL2 Kali GNU/Linux Rolling 隔离环境使用 Python 3 HTTP mock、curl、jq 验证授权码回调、单次换票、重放与错误回调分支。
- 协议字段参考 OAuth 2.0 授权码流程与 OpenID Connect 公开规范；本地 mock 不模拟真实身份提供商的全部策略和审计实现。
- 卡片不包含真实租户、真实客户端、真实回调域名、真实凭据或 token；示例地址、客户端标识与授权码均以占位符表示，实际测试只替换为授权环境中的测试值。
