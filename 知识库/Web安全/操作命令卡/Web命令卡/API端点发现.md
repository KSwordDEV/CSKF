# API 端点发现与版本探测（R-WEB-21）

- 服务：Web API 端点、版本前缀与文档入口 ｜ 端口：HTTP/HTTPS 目标端口 ｜ 动作：使用 API 词表和版本前缀枚举候选路径，核对状态码、响应长度与 JSON 文档，区分未授权、禁止访问与不存在 ｜ 工具：ffuf 2.3.0、curl 8.x、jq、SecLists api 词表；kiterunner（文档核对） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），ffuf 2.3.0、jq、curl 8.x、SecLists（`/usr/share/seclists`） ｜ 前提：已获授权的测试 API 或本地隔离服务；只读探测和低频枚举，不提交写操作或批量业务请求 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<API_PATH>`、`<API_WORDLIST>`、`<VERSIONS_FILE>`、`<KITE_WORDLIST>` ｜ 证据状态：靶场实测

## 词表与端点枚举

`wc -l /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt && head -20 /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt`
条件：需要确认本机 API 词表的规模和内容风格，决定是否适合当前目标路径结构时使用。
作用：本地输出 269 行及 `api/ads`、`api/announcements`、`api/auth/login`、`api/config` 等样例；词表覆盖较通用，目标专用前缀和业务对象仍需从 JS/文档/接口响应补充。
`ffuf -s -u http://<TARGET_IP>:<PORT>/FUZZ -w /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt -mc 200,201,204,301,302,400,401,403,405 -fc 404 -t 20 -rate 200 -of json -o api-endpoints.json`
条件：已在授权路径下验证低频请求不会触发限速，并准备使用通用 API 词表查找路径时使用；目标有统一软 404 时应先校准过滤条件。
作用：向根路径枚举词表中的相对路径；本地靶场命中 `/api/auth/login`(401)、`/api/config`(200)、`/api-docs`(200)、`/api/api-docs`(200)、`/api/apidocs`(200)，404 项被过滤。
`jq -c '[.results[] | {input: .input.FUZZ, status: .status, length: .length}]' api-endpoints.json`
条件：需要从 ffuf JSON 结果中列出候选端点的路径、状态码与长度，并与基线比较时使用。
作用：输出命中数组；401/403 说明路径存在但需要认证或权限，不能当成“未发现”；301/302 需继续看 `Location` 和最终响应。

## 版本前缀与状态码判读

`printf 'v1\nv2\nv3\n' > <VERSIONS_FILE>`
条件：需要针对 `/api/FUZZ/users` 这类固定资源路径测试常见版本前缀时使用；版本词表应尽量短，只放目标可能使用的版本号。
作用：生成本地版本候选文件（`v1`、`v2`、`v3`）；真实目标可加入 `v1.0`、`v2.0`、`beta` 等，但应控制请求数量。
`ffuf -s -u http://<TARGET_IP>:<PORT>/api/FUZZ/users -w <VERSIONS_FILE> -mc 200,201,204,301,302,400,401,403,405 -fc 404 -of json -o api-versions.json`
条件：需要探测同一资源在不同 API 版本前缀下是否暴露不同响应时使用；不同版本可能返回不同字段、权限或错误格式。
作用：本地 `v1` 返回 200/57、`v2` 返回 200/26，`v3` 返回 404 被过滤；命中后应比较响应结构与认证要求，不能把版本差异直接当作越权。
`curl -sS -o /dev/null -w '%{http_code} %{content_type} %{size_download}\n' http://<TARGET_IP>:<PORT>/api/v1/orders`
条件：需要对单个已知端点区分 401、403、404 和成功响应，排除目录枚举工具的过滤误判时使用。
作用：本地 `/api/v1/orders` 返回 401（未授权）、`/api/v1/admin` 返回 403（禁止）、`/api/v1/items` 返回 404（不存在）；把状态码与 `Content-Type` 一起记录，便于判断是否进入 JSON 错误分支。

## JSON 文档与响应核对

`curl -sS -D - http://<TARGET_IP>:<PORT>/api/swagger.json -o swagger.json | grep -Ei '^(HTTP/|Content-Type:)'`
条件：需要确认常见 API 文档入口是否存在、返回 JSON 还是 HTML 错误页时使用；先用只读 GET，不提交文档中的变更操作。
作用：本地 `/api/swagger.json` 返回 200 和 JSON 类型；真实目标可尝试 `/openapi.json`、`/swagger/v1/swagger.json`、`/api-docs` 等入口，但应避免被 WAF 误判为扫描时控制频率。
`jq -e 'type == "object" or type == "array"' swagger.json >/dev/null && echo json-ok || echo not-json`
条件：需要区分真正的 JSON 文档与 200 但返回登录页/错误页的 HTML 响应时使用。
作用：本地输出 `json-ok`；如果输出 `not-json`，应检查原始响应开头和 `Content-Type`，不能仅凭 200 状态就认定拿到了 API 文档。
`jq -r '.paths | keys[]' swagger.json`
条件：已确认获取到 OpenAPI/Swagger JSON 文档，需要列出文档声明的路径作为后续只读核对范围时使用。
作用：本地输出 `/api/v1/admin`、`/api/v1/orders`、`/api/v1/users`；文档路径可能包含未启用或已废弃接口，仍需逐个以低频率确认。
`curl -sS http://<TARGET_IP>:<PORT>/api/v1/users | jq -c '{type: type, count: (.data | length)}'`
条件：需要确认候选端点返回的 JSON 结构与预期一致，检查是否暴露数据或错误时使用；仅使用授权测试账号。
作用：本地输出 `{"type":"object","count":2}`；若响应是数组、错误对象或 HTML，应按实际结构调整 `jq` 表达式并检查认证上下文。
`kr scan http://<TARGET_IP>:<PORT> -w <KITE_WORDLIST> -o api-kite.json`
条件：本机未安装 kiterunner，此命令为文档核对分支、未在本地执行；安装后仅在授权环境使用，并先以 `kr --help` 核对当前版本参数和词表格式。
作用：按 kiterunner 的 API 路径/词表扫描候选端点并写出结果；文档中的 kiterunner 词表为 `.kite` 格式，与 ffuf 的文本字典不同，不能直接把普通 txt 词表当作 `.kite` 使用。

## 预期输出与失败分支

- 本地已验证 SecLists API 词表规模与样例、ffuf JSON 端点枚举、版本前缀枚举（`v1`/`v2` 命中，`v3` 过滤）、401/403/404 状态区分、Swagger JSON 类型检查与路径提取，以及用户列表 JSON 结构读取。
- 常见失败包括目标没有统一 API 前缀、词表路径不在根用户下、软 404 导致大量同长度命中、WAF 返回 200 但正文为挑战页、认证失败返回 HTML 登录页、版本前缀不在 `v1`/`v2`，以及 ffuf 的 `-mc` 过滤掉实际存在的 401/403；应保存原始响应头和基线。
- kiterunner 与外部 API 文档爬取未在本地实测，卡片只按文档核对记录命令入口；实际使用前应确认工具来源、字典许可和目标授权，避免把未验证的 `.kite` 结果当作事实。
- 发现端点后的参数测试、越权验证和变更操作应另行授权并使用测试账号；本卡不执行写请求、不做大规模枚举，也不将状态码差异单独作为漏洞结论。
- 相关背景：[ffuf目录枚举](../ffuf目录枚举.md)、[扫描与结果判读](../../扫描与结果判读/README.md)、[HTTP协议](../../HTTP协议/README.md)、[GraphQL](../../GraphQL/README.md)。

## 对应检测观测

- Web/API 访问日志中的 `/api/v1`、`/api/v2` 等版本前缀探测、`swagger`/`openapi`/`api-docs` 文档路径访问、连续 404 后出现 200/401/403、以及同一资源在不同版本间的请求序列，可作为枚举观测点。
- 网关日志中的 401/403 比例变化、同一来源短时间访问多个 API 路径、异常 `Accept`/`Content-Type`、请求速率和 429 限速；应用审计日志应记录 API 认证失败、越权拒绝和敏感对象访问。
- 如果发现文档入口或未授权端点，应保留请求 URL、状态码、响应摘要、认证上下文和时间线，便于与正常 API 调用区分。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离 Flask API 靶场使用 SecLists api 词表、ffuf 2.3.0、curl 与 jq 实测端点枚举、版本前缀、状态码和 JSON 文档读取。
- SecLists、ffuf、curl、jq 按各自上游许可发布；kiterunner 本地未安装，命令入口按项目文档核对。卡片不包含真实 API 资产、令牌或生产数据。
