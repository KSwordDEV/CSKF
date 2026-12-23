# feroxbuster 递归扫描与状态码过滤（R-WEB-10）

- 服务：HTTP 服务 ｜ 端口：`<PORT>` ｜ 动作：按深度递归目录扫描、限制速率并过滤状态码 ｜ 工具：`feroxbuster`、`jq` ｜ 适用系统与版本：feroxbuster 2.13.1、jq 1.6+（Linux） ｜ 前提：获得授权；准备目录字典与起始 URL ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<WORDLIST>`、`<OUTPUT_FILE>`、`<DEPTH>` ｜ 证据状态：靶场实测

## 递归扫描与结果提取

`feroxbuster -u http://<TARGET_IP>:<PORT>/<PATH>/ -w <WORDLIST> -d <DEPTH> -t 5 --rate-limit 20 --status-codes 200 -o <OUTPUT_FILE> --json --silent`
条件：需要在授权范围内按深度递归目录、只保留 200 响应并限制请求速率时使用。
作用：`-d` 控制递归深度，`-t 5` 线程数，`--rate-limit 20` 每秒请求上限，`--status-codes 200` 仅把 200 加入白名单，`--json` 逐行输出 JSON，`--silent` 仅保留 URL/JSON 与静默日志。
`jq -c 'select(.type=="response") | {url,status,content_length}' <OUTPUT_FILE>`
条件：需要从 ferox JSON 输出中只挑出响应命中行时使用。
作用：跳过 `configuration` 与 `statistics` 行，输出命中 URL、状态码和内容长度。

## 状态码黑名单写法

`feroxbuster -u http://<TARGET_IP>:<PORT>/<PATH>/ -w <WORDLIST> -d 1 -t 5 --rate-limit 20 -C 404 --silent`
条件：需要排除 404 等无关状态码、快速查看可访问 URL 时使用。
作用：`-C`（`--filter-status`）过滤指定状态码；2.13.1 不再提供旧版 `--status-codes-blacklist` 参数。

## 预期输出与失败分支

- 输出是 JSON Lines：首行为 `{"type":"configuration",...}`，命中行为 `{"type":"response","url":...,"status":200,"content_length":...}`，末行为 `{"type":"statistics","requests":...,"total_scans":...,"links_extracted":...}`；一次 3 层本地扫描实测发现深层文件（`status: 200`、`content_length: 15`），统计为 `requests: 46`、`total_scans: 3`、`links_extracted: 11`。
- `--json --silent` 仍会输出配置与统计行，因此用 `jq` 过滤 `type=="response"`；不加 `--json` 时输出普通 URL 列表和统计摘要。
- 旧版参数 `--status-codes-blacklist` 在 2.13.1 会报 `error: unexpected argument '--status-codes-blacklist' found`，改用 `--status-codes`（白名单）或 `-C`/`--filter-status`（排除）。
- 目标存在通配 200 或错误页长度一致时，命中会大量增加；应加 `--filter-size`/`--filter-status` 过滤基线，并检查 `wildcard` 字段是否为 `true`。
- 字典不存在、目标不可达或递归深度过大时可能无结果或产生大量请求；用 `--rate-limit` 和 `-d` 控制范围。

## 对应检测观测

- 访问日志中 `User-Agent: feroxbuster/2.13.1`、短时间内 404/200 混合请求、同一路径下连续出现的目录探测和递归访问。
- 提取页内链接（`links_extracted`）会导致额外请求，容易在链接密度高的页面上形成连续访问；与 [ffuf目录枚举](../ffuf目录枚举.md) 一样属于目录发现行为。
- 若命中深层文件或敏感路径，需结合响应内容与业务含义判断，不把 200 或 `content_length` 单独当作漏洞证据。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 feroxbuster 2.13.1（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `feroxbuster --help` 核对；feroxbuster 为 MIT 许可，jq 为 MIT 许可（以仓库为准）。
