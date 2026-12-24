# GitHub 代码与仓库搜索（R-OSINT-06）

- 服务：GitHub 代码搜索与 REST API ｜ 端口：HTTPS 443 ｜ 动作：按组织/用户范围搜索代码、仓库和文件路径，提取仓库名、路径与链接 ｜ 工具：curl、jq、gh（分支） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2） ｜ 前提：只搜索公开仓库和授权组织；GitHub API 需要认证且有限速，Token 使用最小权限并避免写入历史命令 ｜ 占位符：`<ORG>`、`<REPO>`、`<QUERY>`、`<GITHUB_TOKEN>`、`<FILENAME>` ｜ 证据状态：靶场实测

## REST API 搜索

`curl -s -H 'Accept: application/vnd.github+json' -H 'Authorization: Bearer <GITHUB_TOKEN>' 'https://api.github.com/search/code?q=<QUERY>+org%3A<ORG>&per_page=20' | jq -r '.items[] | [.repository.full_name, .path, .html_url] | @tsv'`
条件：需要按代码内容或文件名搜索某个组织的公开仓库，且已有只读、最小权限的 GitHub Token 时使用；未认证代码搜索通常会被拒绝或严格限速。
作用：输出仓库全名、文件路径和网页链接；本地隔离 JSON 响应实测可提取这些字段，真实结果还包含 `total_count`、分页链接和文本匹配片段。
`curl -s -H 'Accept: application/vnd.github+json' -H 'Authorization: Bearer <GITHUB_TOKEN>' 'https://api.github.com/search/code?q=filename%3A<FILENAME>+org%3A<ORG>' | jq -r '.items[] | [.repository.full_name, .path] | @tsv'`
条件：需要定位特定文件名（如配置、CI、密钥容器或部署脚本）在组织仓库中的分布时使用；文件名搜索语法和结果字段按 GitHub Search API 文档为准。
作用：按 `filename:` 限定并输出路径；本地隔离响应可正常解析，真实 GitHub 的 `filename:` 与 `path:` 支持范围可能变化，应先小范围验证查询语法。
`curl -s -H 'Accept: application/vnd.github+json' -H 'Authorization: Bearer <GITHUB_TOKEN>' 'https://api.github.com/search/repositories?q=org%3A<ORG>+<QUERY>&per_page=20' | jq -r '.items[] | [.full_name, (.description // ""), .html_url] | @tsv'`
条件：需要先发现组织内相关仓库，再结合代码搜索或克隆审计时使用；仓库搜索和代码搜索使用不同的 API 路径与限速。
作用：输出匹配仓库的完整名称、描述和链接；本地隔离测试未实现仓库搜索路径，此命令按 GitHub REST API 文档编写，实际使用时应核对响应状态与 rate limit 头。
`gh search code '<QUERY>' --owner <ORG> --limit 20 --json repository,path,url`
条件：本机已安装 GitHub CLI 并已登录，希望用命令行获得结构化结果时使用；本机 Kali 环境未安装 `gh`，该命令属于文档核对分支。
作用：输出 JSON 格式的仓库、路径和 URL；可在脚本中用 `jq` 读取，注意 `gh` 的权限范围和 `--limit` 分页上限。

## 结果复核与克隆边界

`curl -s -H 'Accept: application/vnd.github+json' -H 'Authorization: Bearer <GITHUB_TOKEN>' 'https://api.github.com/search/code?q=<QUERY>+org%3A<ORG>' | jq -r '(.total_count|tostring) + " matches"'`
条件：需要先快速判断查询是否过宽、过窄或被限速，避免直接请求大量详情页时使用。
作用：输出匹配总数；本地隔离响应可解析，真实 API 超过 1000 条结果时分页受限，应缩小 `org:`、`filename:` 或关键字范围。
`curl -s -H 'Accept: application/vnd.github+json' 'https://api.github.com/rate_limit' | jq -r '.resources.search, .resources.core'`
条件：需要确认剩余的代码搜索/核心 API 配额，或排查 403/429 是否由限速导致时使用。
作用：输出 search 与 core 的配额对象；本地未模拟该端点，该命令按公开 API 文档列出，查询不需要 Token 但会受来源 IP 限速。
`git clone --depth 1 https://github.com/<ORG>/<REPO>.git <REPO>`
条件：需要下载已授权审计的公开仓库源码做离线检索，且不需要完整历史时使用；克隆前确认仓库许可和授权范围。
作用：浅克隆仓库到本地目录；深度 1 会丢失历史提交，排查历史删除的密钥时需另行获取完整历史，并避免把含密钥的工作副本提交到知识库。

## 预期输出与失败分支

- 本地隔离环境已验证 GitHub 风格代码搜索 JSON 的 jq 提取（仓库、路径、URL、total_count）；`gh`、仓库搜索和 rate_limit 外部 API 分支属于文档核对，未在本地安装/模拟全部功能。
- 常见失败包括：未认证访问被拒、Token 过期或权限不足、速率限制 403/429、搜索语法中的 `org:`/`filename:` 不被当前版本支持、私有仓库不可见、结果被分页截断、仓库已删除或架构迁移。
- GitHub 搜索结果只说明公开代码片段存在，不能证明密钥仍有效或目标生产环境正在使用；发现疑似凭据应通过授权渠道报告，不复制到卡片或公开材料，也不要在未授权系统上试用。
- 搜索时避免下载无关用户个人信息；对组织范围外的仓库应遵守其许可证和隐私要求，进入克隆审计前确认授权与仓库规模。

## 对应检测观测

- GitHub 组织审计日志/仓库访问日志可出现异常搜索、异常 Token、非预期 IP 和短时间大量 API 请求；公开仓库的泄露通常由外部扫描或安全研究触发，防御方无法直接看到搜索者日志。
- 防御方可在 CI/secret scanning 告警中观察仓库新增密钥、配置泄漏和历史提交残留；发现泄露后应轮换密钥、清理历史并追踪是否被外部访问。
- 若代码搜索命中内部域名、API 路径或测试凭据，应与仓库访问日志、提交作者和部署记录比对，区分测试样例与真实生产配置。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离 GitHub 风格 JSON 响应上实测 curl/jq 提取；GitHub API、`gh`、限速和仓库搜索按公开文档核对。
- GitHub API 与 `gh` 受其各自服务条款和许可约束；jq/curl 按其上游许可发布。卡片不包含真实组织、真实仓库内容、真实 Token 或搜索结果。
- 相关：[搜索语法](搜索语法.md)、[公开文件](公开文件.md)、[数字取证](../../../README.md)。
