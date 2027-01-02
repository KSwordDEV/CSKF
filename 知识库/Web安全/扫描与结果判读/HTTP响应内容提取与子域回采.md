# httpx 响应提取与子域回采（R-KALI-678）

- 服务：HTTP 响应字符串提取、正文/头域名回采与 CSP/TLS 域探测 ｜ 端口：80/443（列表 URL 指定的自定义端口同） ｜ 动作：按预设/正则提取响应内容、提取域名与子域、核对回采域授权边界并按需主动探测 ｜ 工具：`httpx-toolkit`（ProjectDiscovery httpx v1.13.1） ｜ 适用系统与版本：Linux x86-64；httpx v1.13.1（tag `v1.13.1`，提交 `ac49362e`） ｜ 前提：仅对书面授权目标及其全部回采域操作；`-tls-probe`/`-csp-probe` 会主动请求提取出的第三方域；`-allow/-deny` 是按 IP/CIDR 作用于 fastdialer 的拨号策略，对所有 HTTP 请求生效，但不是域名/URL 白名单，回采域仍须逐个核对授权 ｜ 占位符：`<URL_LIST>`、`<OUT_JSONL>`、`<REGEX>` ｜ 证据状态：文档核对

## 响应内容提取

`httpx-toolkit -l <URL_LIST> -ep url,ipv4,mail -efqdn -json -silent -o <OUT_JSONL>`
条件：只做被动提取、先盘点响应中的 URL/IP/邮箱与正文/头域名时使用；不会对新发现的域名发起探测。
作用：`-ep` 用 `url`/`ipv4`/`mail` 预设在原始响应上匹配，结果写入 JSON 的 `extracts`；`-efqdn` 把正文与响应头中的域名/子域写入 `body_fqdn`/`body_domains`（仅 jsonl/csv 输出）；`-json` 保留结构化字段，`-silent` 只输出结果。

`httpx-toolkit -l <URL_LIST> -er '<REGEX>' -json -silent -o <OUT_JSONL>`
条件：需要按自定义正则提取令牌名、路径、内部主机名等特定字符串时使用；正则只匹配原始响应，命中内容可能含敏感值。
作用：`-er` 编译并匹配原始响应，命中去重后写入 `extracts[<REGEX>]` 与 `extract_regex`，CLI 结果行追加 `[匹配值]`；正则编译失败会启动失败，输出按敏感材料处理。

## CSP/TLS 域回采

`httpx-toolkit -l <URL_LIST> -tls-probe -csp-probe -json -silent -o <OUT_JSONL>`
条件：只有在已确认证书 SAN/CN 与 CSP 域全部属于授权范围时使用；这两个开关会主动向回采域发 HTTP 请求，且 `-allow/-deny` 只按解析后的 IP/CIDR 过滤，不能代替域名授权清单。
作用：`-tls-probe` 自动开启 TLS 抓取，从证书 `SubjectAN`/`SubjectCN` 取域名后逐个探测，并可能沿新证书 SAN 继续扩展；`-csp-probe` 自动提取 CSP 域并探测，探测副本会关闭 `CSPProbe` 以避免自身递归；两者结果作为额外结果行写入 JSON。

## 预期输出与失败分支

- `-ep` 的 JSON 字段是 `extracts` 映射，键为预设名；CLI 模式在结果行后追加 `[匹配值]`。未知预设只打印 `Could not find preset: '...'` 警告并列出可用值（`url`、`ipv4`、`mail`），该预设不会生效，容易被误读为“无匹配”。
- `-efqdn` 只在 jsonl/csv 输出中写入 `body_fqdn`/`body_domains`；普通文本输出不展示。它解析响应正文与头，不执行 JavaScript，JS 动态拼接的域名、外链脚本和部分文件扩展名会被漏掉或按默认 denylist 过滤。
- `-er` 的匹配对象是原始响应，命中值可能包含令牌、邮箱、内网主机与路径；`extracts`/`extract_regex` 会随 JSON 落盘，交付前需脱敏。正则必须用单引号包住，避免 shell 展开 `$`、`*` 等字符。
- `-tls-probe` 只对拿到 TLS 数据的目标生效；HTTP-only 目标没有证书可采。探测使用原协议与扫描选项，且 TLS 侧未关闭自身递归，可能从被探测证书继续扩展到更多域名，范围会层层放大。
- `-csp-probe` 会直接读取响应头中的 CSP 并探测其中域名；只想查看 CSP 而不探测时，用 `-json` 读取响应头里的 `content-security-policy`，不要开该开关。
- `-allow`/`-deny` 在 v1.13.1 会进入 fastdialer 的 NetworkPolicy，对所有 HTTP 请求（含回采探测）按 IP/CIDR 生效，但它是地址级过滤而不是域名/URL 白名单：域名解析到允许 IP 仍会通过，无法证明域名在授权范围内。`-e` 与它们走同一策略（`cdn` 另走 CDN 检查）；回采域（含证书 SAN/CN、CSP、正文/头域名）仍必须逐个对照授权清单。
- `-json` 默认可能携带响应正文/头；需要减小落盘敏感面时加 `-ob`（`-omit-body`），但 `extracts`/`body_fqdn` 仍可能含敏感字符串，不能只靠 `-ob` 脱敏。
- 内网 IP、私网域名、云元数据地址可能被 `-ep ipv4`/`-efqdn` 提取；未经授权不要用 `-tls-probe`/`-csp-probe` 对其探测，避免越界和触发内网告警。

## 对应检测观测

- `-ep`/`-er`/`-efqdn` 只对输入列表发原始 GET，提取在本地完成；流量上表现为普通 httpx 批量探测，没有额外新主机请求。
- `-tls-probe`/`-csp-probe` 会从同一源向证书 SAN/CN、CSP 域发起新请求，目标可能是第三方或未在初始清单中的主机；DNS/HTTP 日志会出现“原目标 → 新域名”的扇出，TLS 侧还可能出现二次证书扩展。
- 若回采域解析到内网/保留地址，后续探测可能触发私网访问告警；`-allow/-deny/-e` 会在拨号层拦截被拒 IP/CIDR（表现为连接失败而不是 HTTP 403），检测侧应按完整请求链与解析地址判读。
- 本机：`<OUT_JSONL>` 中的 `extracts`、`body_fqdn`、`csp`、`tls` 与响应正文/头都可能含凭据、邮箱、内网拓扑；按敏感材料限制访问、脱敏并清理。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 httpx，未对真实目标或回采域发起探测。
- httpx v1.13.1（tag `v1.13.1`，提交 `ac49362e697d1fee1da9f800d5506ff9b4ce159b`，MIT）：`README.md` 参数说明；`runner/options.go` 的 `-ep/-er/-efqdn/-tls-probe/-csp-probe/-allow/-deny` 定义；`runner/runner.go` 的预编译、原始响应匹配、`extracts` 输出、TLS/CSP 探测扇出与 `-allow/-deny/-e` 构建 NetworkPolicy 并挂到 fastdialer 的路径；`common/customextract/customextract.go` 的三个预设；`common/httpx/csp.go` 与 `common/httpx/domains.go` 的域名提取；`runner/csp_test.go` 的 CSP 探测行为。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的目标与回采域。
