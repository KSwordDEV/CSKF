# WordPress 扫描与 wpscan 检查（R-WEB-20）

- 服务：WordPress 版本、用户、插件与主题线索；wpscan 数据库状态 ｜ 端口：HTTP/HTTPS 目标端口 ｜ 动作：核对 wpscan 版本与数据库依赖、从页面生成器和 REST/插件/主题文件建立线索，并列出 wpscan 枚举命令与缺库失败分支 ｜ 工具：wpscan 4.1.0、curl、jq、grep；WordPress 数据库（`wpscan --update` 获取） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；wpscan 4.1.0 的版本检查、缺库中止分支与 WordPress 6.4.3 本地模拟站点的 REST/指纹线索已实测；完整扫描依赖可用数据库 ｜ 前提：仅在自有或明确授权站点上扫描；先确认请求速率、时间窗和枚举范围；wpscan 必须有可用的本地数据库，离线或无法访问 `data.wpscan.org` 时不能完成数据库更新；用户与插件枚举可能触发 WAF 和登录告警 ｜ 占位符：`<TARGET_URL>`、`<PLUGIN_SLUG>`、`<THEME_SLUG>`、`<TIMEOUT>`、`<API_TOKEN>`、`<OUTPUT_FILE>` ｜ 证据状态：文档核对

## 版本与数据库状态

`wpscan --version`
条件：需要在记录结果前确认 wpscan 版本，并核对参数与数据库格式差异时使用。
作用：本机输出 `WordPress Security Scanner` 和版本 `4.1.0`；不同版本的枚举项、API 选项和输出格式可能不同。
`wpscan --url <TARGET_URL> --no-update --format json`
条件：需要确认 wpscan 数据库是否可用，或排查扫描在启动阶段中止的原因时使用；`--no-update` 禁止启动时自动更新。
作用：在没有本地数据库时，本机返回 JSON 中止信息，包含 `"scan_aborted": "Update required, you can not run a scan if a database file is missing."`；该结果说明数据库缺失，不等于目标站点异常。
`wpscan --update --no-banner`
条件：已确认允许访问 WPScan 数据服务，需要更新本地数据库后再执行完整枚举时使用。
作用：本机 WSL 环境因网络不可达失败，提示无法取得 `https://data.wpscan.org/metadata.json.sha512`；数据库更新依赖网络和上游服务，更新成功后再执行带数据库的扫描，失败时应记录网络/代理条件和更新时间。

## WordPress 指纹与文件线索

`curl -sS <TARGET_URL>/ | grep -o 'name="generator" content="[^"]*"' | head -n 2`
条件：需要从 WordPress 首页 HTML 快速提取版本线索时使用。
作用：本地模拟 WordPress 6.4.3 站点输出 `name="generator" content="WordPress 6.4.3"`；模板可能移除该标签或由缓存页返回旧版本，需结合 REST 响应和静态资源版本核对。
`curl -sS <TARGET_URL>/wp-json/wp/v2/users | jq -r '.[].slug'`
条件：已确认目标运行 WordPress 且 REST API 未被禁用或鉴权拦截，需要只读核对公开用户线索时使用。
作用：本地模拟站点返回两行用户 slug；真实站点可能返回 401/403、`rest_no_route`、空数组或被 WAF 改写。公开用户枚举只说明 REST 暴露了作者信息，不应直接尝试口令爆破。
`curl -sS <TARGET_URL>/wp-content/plugins/<PLUGIN_SLUG>/readme.txt | grep -iE '^(Stable tag|Version):' | head -n 2`
条件：已获得插件目录名，需要从插件 `readme.txt` 获取稳定版本线索时使用；`<PLUGIN_SLUG>` 为插件目录名。
作用：本地模拟插件 readme 返回 `Stable tag: 5.8.1`；版本号可能滞后于实际代码、被缓存或由非 WordPress 路径返回伪响应，必须结合插件文件与官方公告。
`curl -sS <TARGET_URL>/wp-content/themes/<THEME_SLUG>/style.css | grep -iE '^(Theme Name|Version):' | head -n 2`
条件：已获得主题目录名，需要从主题 `style.css` 读取名称与版本线索时使用；`<THEME_SLUG>` 为主题目录名。
作用：本地模拟主题样式返回 `Version: 1.0`；主题目录可能被重命名或静态化，样式版本只能作为线索。

## wpscan 枚举命令（文档核对）

`wpscan --url <TARGET_URL> --enumerate u --plugins-detection mixed --request-timeout <TIMEOUT> --format json --output <OUTPUT_FILE>`
条件：已有可用数据库并确认授权，需要枚举用户、按混合模式识别插件并保存 JSON 结果时使用；`<TIMEOUT>` 为单请求超时，`<OUTPUT_FILE>` 为保存文件。
作用：`--enumerate u` 枚举用户，`--plugins-detection mixed` 按混合策略识别插件，`--format json --output` 保存机器可读结果；本机未完成带数据库的完整扫描，参数按 `wpscan --help` 核对。
`wpscan --url <TARGET_URL> --enumerate vp,vt --plugins-detection mixed --api-token <API_TOKEN> --no-update --format json`
条件：已有可用数据库并获授权，需要同时按插件/主题枚举并结合 WPScan API 漏洞数据时使用；`<API_TOKEN>` 为可选的 WPScan API 令牌。
作用：`--enumerate vp,vt` 分别对应易受影响插件和主题枚举，`--api-token` 用于查询 WPScan API；没有令牌时部分漏洞数据不可用，`--no-update` 避免扫描中自动更新数据库。
`wpscan --url <TARGET_URL> --enumerate vp,ap,p,vt,at,t,tt,cb,dbe,bf,u,m --plugins-detection aggressive --plugins-version-detection mixed --random-user-agent --disable-tls-checks --no-update`
条件：仅在有额外授权的完整枚举或实验室环境使用；`aggressive` 插件检测会发出更多探测请求，可能明显触发 WAF、限流或告警。
作用：参数来自本机 `wpscan --help` 所列枚举项和检测选项；实际使用时应只选择需要的枚举类别，先小范围验证，不把错误页/重定向页面当成插件或漏洞命中。

## 预期输出与失败分支

- 本机实测覆盖 `wpscan --version`、无数据库时的 `scan_aborted` 分支、`wpscan --update` 无法连接 `data.wpscan.org` 的分支，以及 WordPress 本地模拟站点的生成器、REST 用户、插件 readme 与主题样式线索；带数据库的完整枚举命令按帮助文档核对。
- 常见失败包括本地数据库缺失、上游 `data.wpscan.org` 不可达、代理/TLS 失败、REST API 被禁用、目标返回 401/403/404、Cloudflare/WAF 拦截、超时与结果截断；应保留原始 JSON 的 `scan_aborted`、HTTP 状态与错误信息。
- 生成器版本、REST 用户、插件/主题版本都可能过期、被伪造或因缓存不一致；WPScan API 结果依赖令牌和上游数据，不能替代对目标页面、插件文件和官方公告的核对。
- `--plugins-detection aggressive`、大枚举列表和高并发会产生大量请求；若未确认授权和速率限制，可能影响可用性或触发账户/管理路径告警。

## 对应检测观测

- 访问日志中出现 `wpscan` 特征 User-Agent（可用 `--random-user-agent` 规避）、集中访问 `/wp-json/wp/v2/users`、`/wp-content/plugins/`、`/wp-content/themes/`、`/wp-login.php`、`/readme.txt` 与大量 404，可作为扫描线索。
- WAF 命中、403/429 比例、单 IP 请求速率、User-Agent 与 TLS 指纹变化；若尝试登录或口令爆破，登录失败与锁定日志应与授权范围内的只读枚举区分。
- 目标侧若出现异常文件读取、插件路径穿越尝试或后续利用行为，应结合 Web 访问日志、应用错误日志和主机侧进程/网络观测排查。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离环境使用 wpscan 4.1.0、curl 与模拟 WordPress 6.4.3 站点实测版本检查、缺库中止分支和 REST/插件/主题线索。
- wpscan 的完整扫描参数按本机 `wpscan --help` 与上游项目文档核对，完整枚举需先具备本地数据库；wpscan 按 WPScan 自身许可发布，WordPress 为其权利人商标。
- 卡片不包含真实目标、真实凭据或生产扫描结果。
