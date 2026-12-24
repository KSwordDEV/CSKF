# 源站暴露与 WAF 绕过日志观测

适用系统与版本：Nginx 1.18+ / Apache 2.4、CDN 与 WAF 访问日志（Cloudflare、AWS CloudFront + WAF、自建 Nginx/ModSecurity 等；以现场版本与日志格式为准） ｜ 权限与前提：只读访问源站访问日志、CDN/WAF 日志与主机防火墙规则；DNS 与证书配置只读查询；不主动扫描未授权资产，不修改源站防火墙、CDN 回源或 WAF 规则 ｜ 完整命令：见下节，覆盖源站直连路径与监听核对、源站访问日志与 CDN 日志交叉比对、回源头与真实 IP 字段提取、WAF 命中/未命中基线统计 ｜ 预期输出或字段样例：源站日志 `remote_addr`/`X-Forwarded-For`/`CF-Connecting-IP`/`True-Client-IP`、状态码与请求 URI；CDN 日志 `client_ip`/`edge`/`cacheStatus`/`wafAction`；基线统计表按来源 IP 与命中动作分组 ｜ 失败或空结果判据：日志路径错误、轮转压缩未解压、字段缺失或无 CDN 日志时先核对格式与采集范围；源站零直连流量不等于源站不可达，需结合监听与边界访问控制核对；仅凭 IP 白名单不能证明绕过不可行 ｜ 对应事件与日志字段：源站访问日志 `<ORIGIN_LOG_PATH>`、CDN/WAF 日志 `<CDN_LOG_PATH>`、WAF 审计日志 `<WAF_LOG_PATH>`；字段 `remote_addr`、`http_x_forwarded_for`、`http_cf_connecting_ip`、`http_true_client_ip`、`request_uri`、`status`、`request_time`、`client_ip`、`edgeResult`/`wafAction`、`cacheStatus`、`host`、`server_name` ｜ 来源与许可：Nginx/Apache 日志与变量文档、Cloudflare/CDN 回源头与真实 IP 文档、AWS CloudFront/WAF 日志字段文档、OWASP WAF 与源站防护实践；库内自写 MIT；取得 2026-12-24；仅用于授权资产与只读审计 ｜ 证据状态：文档核对

## 适用系统与版本

- 源站暴露分两类：一是网络层源站地址直接可达（DNS 未收敛、历史解析、证书透明度记录、云安全组/主机防火墙放行范围过宽）；二是应用层请求绕过边缘链路直达源站（伪造回源 Host、直连源站 IP 携带正确 Host、边缘与源站共享同一入口时未区分回源身份）。
- 日志侧的核心差异是「同一时间窗内，源站收到的请求数是否超过 CDN 日志记录的请求数」，以及「源站日志中是否存在不属于回源 IP 段的客户端地址」。
- 回源头与真实 IP 字段随 CDN 厂商变化：Cloudflare 常见 `CF-Connecting-IP`、`X-Forwarded-For`；CloudFront 常见 `X-Forwarded-For`、`CloudFront-Viewer-Address`；自建反代多用 `X-Forwarded-For`/`X-Real-IP`。以现场配置核对字段名，不把这些客户端可控头直接当作可信身份。
- WAF 命中/未命中基线应同时统计命中动作（拦截/观察/放行）与未经过 WAF 的源站请求；边缘层 WAF 与源站本地 WAF 需分开记录，避免把两层日志混为同一计数。

## 权限与前提

- 只读访问源站访问日志、CDN/WAF 日志与压缩归档；`ss -lntp`、`iptables -S`/`nft list ruleset`、`aws cloudfront get-distribution-config` 等配置读取均为只读。
- 不主动对外部源站发起绕过探测；若需在隔离环境验证直连可达性，需单独授权并记录目标、时间窗与清理方式，且不得影响生产流量。
- 回源 IP 白名单、CDN 日志投递路径与字段映射按本组织实际配置替换；日志可能跨多节点/多账户，统计前先确认时间同步与时区一致。
- 占位符 `<ORIGIN_LOG_PATH>`、`<CDN_LOG_PATH>`、`<WAF_LOG_PATH>`、`<ORIGIN_HOST>`、`<DOMAIN>`、`<CDN_IP_LIST>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>` 按现场替换；示例 IP 仅用 RFC 5737 文档网段。

## 完整命令

```bash
# 1) 源站监听与边界放行核对（只读；确认监听范围与允许回源的来源）
ss -lntp | grep -E ':(80|443|8080)\b' || true
iptables -S 2>/dev/null | grep -E 'dport (80|443)' || true
nft list ruleset 2>/dev/null | grep -E 'tcp dport (80|443)' || true

# 2) 源站日志：提取客户端地址、回源头与真实 IP 字段（以 Nginx combined + 扩展字段为例）
# 使用 awk 只做字段抽取，不打印请求体或 Cookie 等敏感内容
awk '{print $1, $7, $9}' <ORIGIN_LOG_PATH> | head -30
# Nginx 若配置了 $http_x_forwarded_for / $http_cf_connecting_ip，直接从日志字段核对
grep -oE 'X-Forwarded-For: [^"]+|CF-Connecting-IP: [^"]+' <LOG_PATH> | head -30

# 3) 源站直连候选统计：按 remote_addr 聚合，与已批准的回源 IP 段 <CDN_IP_LIST> 对照
# 输出示例列：计数 来源IP；计数异常高且非回源段的地址需优先核查
awk '{print $1}' <ORIGIN_LOG_PATH> | sort | uniq -c | sort -rn | head -30

# 4) 源站与 CDN 日志按时间桶比对请求量差异（两份日志均为每行一请求的文本格式时）
# 取分钟级时间桶，比较源站日志条数与 CDN 日志条数
awk '{print substr($4,1,16)}' <ORIGIN_LOG_PATH> | sort | uniq -c > /tmp/origin_counts.txt
awk '{print substr($1,1,16)}' <CDN_LOG_PATH> | sort | uniq -c > /tmp/cdn_counts.txt
join -j 2 -o 0,1.1,2.1 /tmp/origin_counts.txt /tmp/cdn_counts.txt | head -30

# 5) WAF 命中/未命中基线（ModSecurity 审计日志或 CDN WAF 日志，按动作分组）
grep -oE '"action":"[A-Za-z_-]+"' <WAF_LOG_PATH> | sort | uniq -c | sort -rn | head -20
jq -r '[.timestamp, .client_ip, .host, .action, .ruleId // "-"] | @tsv' <WAF_LOG_PATH> 2>/dev/null | head -30

# 6) CDN 分发与回源配置只读核对（以 AWS CloudFront 为例，替换 <DISTRIBUTION_ID>）
aws cloudfront get-distribution-config --id <DISTRIBUTION_ID> --query 'DistributionConfig.{Aliases:Aliases.Items,Origins:Origins.Items,DefaultCacheBehavior:DefaultCacheBehavior}' --output json 2>/dev/null
```

```powershell
# Windows 源站（IIS W3C 日志）：按 c-ip 与 cs-host 聚合，查找非回源地址与异常 Host
$log = '<ORIGIN_LOG_PATH>'
Import-Csv -Path $log -Delimiter ' ' -Header 'date','time','s-ip','cs-method','cs-uri-stem','cs-uri-query','s-port','cs-username','c-ip','cs(User-Agent)','cs(Host)','sc-status' |
  Where-Object { $_.'c-ip' -notmatch '^#' -and $_.'cs-uri-stem' } |
  Group-Object 'c-ip' | Sort-Object Count -Descending | Select-Object -First 30 Count, Name
```

参数就地说明：`ss -lntp` 列出 TCP 监听与进程、`iptables -S`/`nft list ruleset` 只读打印规则；`awk '{print $1, $7, $9}'` 打印 Nginx 常见组合日志中的来源 IP、URI、状态码（字段位置随 `log_format` 变化，须按现场格式调整）；`sort | uniq -c | sort -rn` 统计高频来源；`join -j 2` 按共同时间桶连接两份计数；`jq` 解析 JSON 行日志；`aws cloudfront get-distribution-config` 只读获取分发配置。

## 预期输出或字段样例

- 源站直连候选聚合（合成值）：

```text
   3412 203.0.113.10
     88 192.0.2.10
      7 198.51.100.77
```

判读：若 `203.0.113.10` 属于批准的 CDN 回源段，属正常回源；`198.51.100.77` 非回源段且携带目标 `<DOMAIN>` 的 Host，应进入源站暴露核查。

- 源站/CDN 时间桶对比（合成值，`时间桶 源站条数 CDN条数`）：

```text
2026-12-24T08:00 3412 3405
2026-12-24T08:01 3480 112
```

判读：08:01 源站请求远多于 CDN 记录，说明存在未经过边缘的直连请求或日志采集缺口，需先排除日志延迟/丢采再定性。

- WAF 动作基线（合成值）：`ALLOW` 占绝大多数、`BLOCK` 与 `DETECT` 少量且集中在已知扫描源；若出现大量 `BYPASS`/`NOT_APPLIED` 或源站存在 WAF 未覆盖路径，需核对路由旁路。
- 字段样例（CDN JSON 行，合成值）：

```json
{"timestamp":"2026-12-24T08:01:05Z","client_ip":"198.51.100.77","host":"<DOMAIN>","action":"ALLOW","cacheStatus":"MISS","ruleId":"-"}
```

## 失败或空结果判据

- `awk`/`Import-Csv` 输出错列或空：`log_format` 与 IIS 字段顺序不一致；先查看日志首行与配置中的 `log_format`，再调整字段位置或改用 JSON 日志解析。
- 源站日志中找不到 `CF-Connecting-IP`/`X-Forwarded-For`：对应头未记录到访问日志，或请求未经过该 CDN；不能据此判定“无绕过”，需结合网络层放行与 CDN 日志核对。
- 源站与 CDN 计数差异集中在个别分钟且随后补齐：多为日志投递延迟或轮转，扩大时间窗重算并检查采集链路。
- CDN 日志为空：`aws cloudfront get-distribution-config` 中未启用标准日志/实时日志，或归档在 S3 其他前缀；空日志不等于无边缘流量。
- 源站直连 IP 全为回源段：仅说明该日志时间窗内未观察到直连请求；历史 DNS 解析、证书透明度记录、云安全组放行范围仍需单独核对。
- 权限不足（读取日志被拒、`AccessDenied`）：记录错误与命令，按授权申请只读权限，不以空输出作为结论。

## 对应事件与日志字段

- 源站 `<ORIGIN_LOG_PATH>`（Nginx/Apache/IIS）：`remote_addr`/`c-ip`、`host`/`cs(Host)`、`request_uri`/`cs-uri-stem`、`status`/`sc-status`、`http_x_forwarded_for`、`http_cf_connecting_ip`、`http_true_client_ip`、`request_time`、`upstream_addr`。
- CDN `<CDN_LOG_PATH>`：CloudFront 标准日志字段 `date`、`time`、`c-ip`、`cs-host`、`cs-uri-stem`、`sc-status`、`x-forwarded-for`、`x-edge-result-type`、`sc-content-type`；Cloudflare/其他 CDN 以厂商字段为准，常见 `client_ip`、真实 IP 头、`edgeResult`、`cacheStatus`、`wafAction`/`ruleId`。
- WAF `<WAF_LOG_PATH>`：ModSecurity 审计日志或云 WAF 日志中的 `action`、`ruleId`、`message`、`client_ip`、`host`、`uri`、`request_id`；Windows 侧可核对 IIS 日志与 WAF 产品审计文件。
- 关联键：同一请求可用时间窗（±采集延迟）、`<DOMAIN>`、`request_uri`、`status`、`request_id`/`x-request-id` 与客户端 IP 组合对齐；跨源时区与延迟处理见 [跨源对齐](../../检测响应/检测工程与证据/字段与事件/跨源对齐.md)。

## 检测规则方向与误报对照

- 规则方向：
  - 源站日志出现非批准回源 IP 段且 `Host` 命中受保护 `<DOMAIN>`，并与 CDN 日志同时间窗请求量出现缺口 → 源站直连暴露或绕过候选。
  - 源站请求量显著高于 CDN 日志（按分钟/小时桶基线偏离），且无法由日志延迟解释 → 观测链路旁路。
  - WAF 命中率低但源站异常状态码（如 403/404/500 扫描特征）集中在非回源地址 → 边缘规则未覆盖或源站直连。
  - 回源头与真实 IP 字段在源站与 CDN 之间不一致、出现多跳不可信 `X-Forwarded-For` → 代理链配置或头伪造线索。
- 误报来源：健康检查、监控探针、内部运维与备份任务直连源站；多 CDN/多区域回源 IP 段未及时更新；日志跨时区或投递延迟；同一域名存在未接入 CDN 的子域或灰度入口；云负载均衡器与源站之间的内网地址。
- 调优：维护批准的回源 IP 段与合法直连主体清单（健康检查签名、运维网段）；按主机角色与时间桶建立源站/CDN 请求量基线，只对明显偏离告警；把 WAF 动作统计与源站直连候选做联合判定，避免单一条目定性；所有字段与事件号在写自动规则前于目标环境抽样核对。

## 来源与许可

- 来源：Nginx 官方文档 `log_format` 与 `$http_*`/`$remote_addr` 变量说明（<https://nginx.org/en/docs/http/ngx_http_log_module.html>）；Apache `mod_log_config`（<https://httpd.apache.org/docs/2.4/mod/mod_log_config.html>）；Microsoft IIS W3C 日志字段文档（<https://learn.microsoft.com/en-us/iis/configuration/system.applicationhost/sites/sitedefaults/logfile>）；AWS CloudFront 标准日志与分发配置参考（<https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/AccessLogs.html>）；Cloudflare 真实 IP 与回源头文档（<https://developers.cloudflare.com/network/>）；ModSecurity 审计日志文档（<https://github.com/owasp-modsecurity/ModSecurity>）；OWASP WAF 相关实践（<https://owasp.org/www-project-web-security-testing-guide/>）。
- 版本：按 2024–2026 年公开文档整理，命令与字段随 Nginx/Apache/IIS、CDN 厂商与日志格式变化；取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读命令，MIT 许可；上游文档按各自发布者许可使用，未复制原文；MITRE/厂商商标归各自权利人。
- 适用条件：仅用于本人管理或已获书面授权的 Web 资产与日志；不主动探测未授权源站，不修改防火墙、CDN 回源、WAF 策略；输出中不含真实客户端 IP、Cookie、Authorization 头或请求体。

## 证据状态

文档核对。命令、字段与判据依据官方文档与常见日志格式整理，未在真实源站、CDN 或靶场执行，未采集实际访问日志；示例数值与字段均为合成值。写自动检测规则前需在目标环境核对日志格式、回源 IP 段、真实 IP 头与采集延迟。
