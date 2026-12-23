# urlscan.io 查询与页面扫描（R-OSINT-08）

- 服务：urlscan.io 公共扫描与搜索 API ｜ 端口：HTTPS 443 ｜ 动作：按域名查询已有扫描、读取扫描结果中的域名/URL 列表、按需提交公开或私有扫描 ｜ 工具：curl、jq ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2） ｜ 前提：只查询公开结果或已获授权的目标；提交扫描会访问目标并被第三方记录，需确认授权与可见性，API Key 使用最小权限 ｜ 占位符：`<DOMAIN>`、`<URLSCAN_API_KEY>`、`<SCAN_UUID>`、`<SCAN_URL>` ｜ 证据状态：靶场实测

## 搜索与结果读取

`curl -s -H 'API-Key: <URLSCAN_API_KEY>' 'https://urlscan.io/api/v1/search/?q=domain%3A<DOMAIN>&size=20' | jq -r '.results[] | [.page.domain, .page.ip, .task.uuid] | @tsv'`
条件：需要查看某域名在 urlscan.io 上已有的公开扫描记录，并定位可复核的扫描 UUID 时使用；搜索接口公开可读，但带 API Key 可减少限速。
作用：输出页面域名、IP 和扫描 UUID；本地隔离 urlscan 风格 JSON 实测可提取这些字段，真实结果还包含时间、页面 URL 与结果链接。
`curl -s 'https://urlscan.io/api/v1/result/<SCAN_UUID>/' | jq -r '.lists.domains[]?'`
条件：已取得扫描 UUID，需要查看该次扫描页面加载涉及的域名列表或第三方资源时使用；结果接口通常不需要 API Key。
作用：输出去重前的域名列表；本地隔离结果 JSON 实测可输出 domain 数组，真实响应包含更复杂的页面、请求、证书和 DOM 信息。
`curl -s 'https://urlscan.io/api/v1/result/<SCAN_UUID>/' | jq -r '[.page.url, .page.domain, .page.ip, (.lists.urls[]?)] | @tsv'`
条件：需要同时查看页面主 URL、主机画像和请求 URL 线索时使用；`lists.urls` 可能不存在或为空，jq 使用 `?` 容错。
作用：输出主页面信息与 URL 列表；本地隔离结果可正常解析，真实扫描结果中 URL 数量可能很大，应先限制输出或先用 `jq 'keys'` 查看结构。
`curl -s -H 'API-Key: <URLSCAN_API_KEY>' 'https://urlscan.io/api/v1/search/?q=domain%3A<DOMAIN>&size=20' | jq -r '.results[]? | [.page.domain, .task.uuid] | @tsv'`
条件：搜索结果为空或需要同时检查 `results` 字段缺失/被限速时使用；用于把正常结果和错误响应区分开。
作用：有空结果时不报错，有结果时输出域名与 UUID；本地隔离服务可验证空/非空分支，真实 API 429 时应查看响应体中的 `message`。

## 提交扫描与边界

`curl -s -X POST 'https://urlscan.io/api/v1/scan/' -H 'API-Key: <URLSCAN_API_KEY>' -H 'Content-Type: application/json' -d '{"url":"<SCAN_URL>","visibility":"unlisted"}' | jq -r '.result'`
条件：已获得目标所有者授权、确认需要第三方扫描服务，并选择合适的可见性时才使用；`public` 扫描会让结果对所有人可见，可能暴露内部 URL 或敏感信息。
作用：提交一次扫描并尝试返回结果 URL；本机未向真实 urlscan.io 提交扫描，此命令按公开 API 文档编写，提交前应确认 `visibility`、回调/标签和额度。
`curl -s -I 'https://urlscan.io/' | head -n 12`
条件：需要先确认本机能够访问 urlscan.io、代理/TLS 是否正常，以及 API 是否返回重定向时使用。
作用：查看首页 HTTP 状态和响应头；本地隔离测试不覆盖外部服务连通性，真实环境若被拦截应先解决网络/代理和授权问题。
`command -v urlscan >/dev/null && urlscan --version`
条件：本机可能安装了名为 `urlscan` 的命令，需要确认它到底是不是 urlscan.io 官方客户端时使用；Kali 中的同名工具可能是文本 URL 解析器。
作用：如果存在则输出本地命令版本；本地 Kali 的 `urlscan` 1.1.2 是解析文本/消息中 URL 的工具，不是 urlscan.io API 客户端，不能把两者混用。

## 预期输出与失败分支

- 本地隔离环境已验证 urlscan 风格搜索 JSON 的结果提取、结果 JSON 的域名/URL 列表解析以及同名 CLI 的识别；提交扫描和外部连通性属于文档核对/未执行分支。
- 常见失败包括：搜索无结果、API Key 无效或权限不足、429 限速、扫描 UUID 过期或不存在、目标网站拒绝扫描/需要登录、扫描超时、结果中的第三方资源与目标无关，以及 `visibility` 配置导致结果公开。
- urlscan 结果是第三方服务在特定时间和网络位置的视角，不能证明目标当前状态或归属；页面可能加载广告/第三方跟踪器，应过滤与目标无关的域名并保留扫描时间。
- 不要对未授权系统提交公开扫描，也不要在提交内容中放入内部 URL、令牌或个人信息；如目标禁止第三方扫描，应停止并改用授权范围内的本地验证。

## 对应检测观测

- 目标 Web/WAF 日志会出现 urlscan.io 扫描节点的 User-Agent、集中请求静态资源/重定向链、带 HEAD/GET 的页面抓取以及可能的截图/渲染请求。
- 防御方可监测来自已知扫描服务的 IP 段、异常的页面请求顺序、自动化浏览器特征和短时间大量子资源请求；单次扫描可能模拟正常用户，需结合频率和目标画像。
- 若发现公开扫描泄露内部地址，应检查页面源码、跳转链和第三方资源，记录首次扫描时间并评估是否需要清理公开结果或限制访问。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离 urlscan 风格 JSON 服务上实测 curl/jq 解析，未向真实 urlscan.io 提交扫描。
- urlscan.io API 使用受其服务条款、可见性规则和速率限制约束；curl/jq 按其上游许可发布。卡片不包含真实 API Key、真实目标 URL、真实扫描结果或截图。
- 相关：[网络空间测绘](网络空间测绘.md)、[网页存档](网页存档.md)、[数字取证](../../../README.md)。
