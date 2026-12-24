# IP、ASN 与网络归属查询（R-OSINT-15）

- 服务：RDAP/WHOIS IP、ASN 与地理/网络归属查询 ｜ 端口：HTTPS 443、WHOIS 43、UDP/TCP 53 ｜ 动作：从 IP 或 ASN 查询注册归属、地址段、路由机构、PTR 和可选地理信息，用于资产归属与报告证据 ｜ 工具：whois 5.6.6、dig 9.20.31、curl 8.22.0、jq ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2） ｜ 前提：仅查询公开注册信息；GeoIP/主机名结果有误差，不能单独作为个人定位依据 ｜ 占位符：`<IP>`、`<ASN>`、`<DOMAIN>`、`<RDAP_BASE>`、`<IPINFO_BASE>`、`<IPINFO_TOKEN>`、`<WHOIS_SERVER>` ｜ 证据状态：靶场实测

## IP/ASN 注册信息与反查

`whois <IP> | grep -Ei '^(NetRange|CIDR|NetName|OriginAS|OrgName|Organization|Country|RegDate|Updated):' | head -n 20`
条件：需要快速查看 IP WHOIS 的注册地址段、组织、国家和更新时间时使用；不同 RIR 的字段名可能不同。
作用：本地 whois 客户端实测可过滤输出；真实查询会访问对应 RIR 服务，若被限速或字段缺失可改用 RDAP 端点，注意 `NetRange` 等字段可能为空。
`curl -sS <RDAP_BASE>/ip/<IP> | jq -r '[.handle, .name, .startAddress, .endAddress, .country] | @tsv'`
条件：需要使用 RFC 9083 风格 JSON 查询 IP 注册信息，或 WHOIS 文本难以解析时使用；`<RDAP_BASE>` 填实际 RIR RDAP 服务根路径。
作用：本地 RDAP 测试服务实测可提取 handle/name/地址范围/country；真实环境需按 RIR 选择端点，字段可为 null，遇到 404 说明该 IP 不在此 RDAP 服务的注册范围内。
`curl -sS <RDAP_BASE>/autnum/<ASN> | jq -r '[.handle, .name, .startAutnum, .endAutnum, .country] | @tsv'`
条件：已知 ASN，需要查询该自治系统的名称、号码范围、注册国家和机构标识时使用；`<ASN>` 使用数字或工具要求的 AS 前缀形式。
作用：本地 RDAP 测试服务实测可输出 ASN 对象字段；真实结果应记录 isp/org 的完整机构名，不能把 ASN 名称当作当前实际网络运营者的唯一证据。
`dig +short -x <IP>`
条件：需要查看 IP 对应的 PTR 反向域名，辅助识别云主机、邮件出口或 CDN 归属时使用。
作用：本地测试 DNS 实测返回 PTR 名称；PTR 可由 IP 所有者任意设置，缺失或伪造不能证明主机身份，应与 A 记录和证书、服务横幅交叉验证。
`whois -h <WHOIS_SERVER> <ASN> | grep -Ei '^(aut-num|as-name|org-name|country|member-of|notify):' | head -n 20`
条件：需要从 ASN 对象获取机构名、注册国家和通知联系人时使用；`<WHOIS_SERVER>` 使用对应 RIR 的 whois 地址，不能随意伪造。
作用：输出 ASN WHOIS 关键字段；本地只核对 whois 参数和过滤命令，真实 ASN 查询属于文档核对分支，RIR 可能要求查询速率限制或返回不同字段。

## 地理/网络归属补充与判读

`curl -sS -H "Authorization: Bearer <IPINFO_TOKEN>" <IPINFO_BASE>/<IP> | jq -r '[.ip, .city, .region, .country, .org] | @tsv'`
条件：已确认使用某个公开 IP 情报 API 且具备有效令牌，需要获取城市/地区/组织名作为补充线索时使用；无令牌时按其公开接口格式去掉认证头。
作用：本地 IP 情报测试服务实测可解析 ip/city/region/country/org；真实城市级定位误差可能很大，移动网络、代理和 CDN 会使结果失真，报告应标注来源与查询时间。
`curl -sS <IPINFO_BASE>/<IP> | jq -r '.org // .isp // .asn // empty'`
条件：只关心组织/运营商字段、没有令牌或只需公开响应时使用；响应结构与服务版本有关。
作用：本地测试服务实测可提取 org 字段；如果真实 API 返回错误信息，响应可能无 `org`，应同时保留 HTTP 状态与响应摘要，不能把空值当成无归属。
`printf '%s\n' <IP> | while read -r ip; do printf '%s\t' "$ip"; curl -sS <RDAP_BASE>/ip/"$ip" | jq -r '[.name,.startAddress,.endAddress] | @tsv'; done`
条件：需要批量核对少量授权范围内 IP 的 RDAP 归属时使用；应控制请求频率并处理单条失败。
作用：本地 RDAP 测试服务实测循环可以输出 IP 与归属字段；批量时建议加超时/重试并保留每条响应，避免一条 404 让整个脚本误判为归属一致。

## 预期输出与失败分支

- 本地环境已验证 whois 查询/过滤、dig PTR、RDAP IP/autnum 测试服务和 IP 情报 JSON 解析；真实公共 RIR/情报 API 查询和速率限制属于文档核对/未执行分支。
- 常见失败包括：字段名随 RIR/语言变化、RDAP 返回 404/429/空对象、WHOIS 连接被限速、PTR 缺失、IP 属于 CDN/云/移动网络导致的共享归属、GeoIP 城市不准确、缺少 API Key。
- IP 和 ASN 是基础设施归属线索，不等于使用该 IP 的个人身份；云主机、NAT、代理和轮换 IP 会使同一地址在短时间内对应多个用户，必须结合时间窗口、日志和声明范围。
- 报告中引用地址段和组织时应写明数据源、查询时间、原始 URL/端点与不确定性；不要发布无关个人或内部网络信息。

## 对应检测观测

- 防御方可对内部资产做外部归属盘点，发现不属于本组织的 IP/ASN 或过期注册信息；SOC 可把外部 IP 的 ASN/PTR/GeoIP 与访问日志关联做告警降噪。
- RDAP/WHOIS 查询本身属于正常 OSINT 行为，但与目标相关的大量分布式查询可被注册局限速；目标站点侧通常看不到 RIR 查询。
- 对自管网络，应保持 WHOIS/RDAP 联系人和 abuse 邮箱有效，监控 IP 被错误归属或过期记录；邮件服务器还应配置正确 PTR 和 SPF/DKIM/DMARC 以降低误判。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地 RDAP/IP 情报测试服务与 DNS/Whois 测试环境上实测解析与过滤流程；真实 RIR/API 端点按公开 RDAP/服务文档核对。
- whois、dig、curl、jq 按各自开源许可使用；RDAP 规范为 IETF RFC 9083，IP 情报服务条款受各提供方约束。卡片不含真实 IP、ASN 或组织数据。
- 相关：[域名注册](域名注册.md)、[DNS全景](DNS全景.md)、[网络空间测绘](网络空间测绘.md)、[数字取证](../../../README.md)。
