# DNS 记录全景查询（R-OSINT-02）

- 服务：DNS 解析与邮件身份记录 ｜ 端口：UDP/TCP 53（可指定非标准 DNS 端口） ｜ 动作：批量查询 A、AAAA、MX、TXT、NS、SOA、CNAME、SPF/DMARC/DKIM 与 PTR 记录，形成域名基础设施视图 ｜ 工具：dig 9.20.31 ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2） ｜ 前提：只查询授权域名和公开 DNS；遵循递归服务器限速，避免高频 AXFR/大规模枚举 ｜ 占位符：`<DOMAIN>`、`<SUBDOMAIN>`、`<IP>`、`<DNS_SERVER>`、`<DNS_PORT>`、`<SELECTOR>` ｜ 证据状态：靶场实测

## 基础与邮件记录

`for t in A AAAA MX TXT NS SOA; do printf '%s: ' "$t"; dig @<DNS_SERVER> -p <DNS_PORT> <DOMAIN> "$t" +short; done`
条件：需要一次查看域名主要资源记录类型，且使用指定的隔离 DNS 服务或自定义端口时使用；系统递归查询可省略 `@<DNS_SERVER> -p <DNS_PORT>`。
作用：按类型顺序输出 A、AAAA、MX、TXT、NS、SOA；本地隔离 DNS 实测可见地址、邮件主机、SPF TXT、权威 NS 和 SOA 序列号，同一域名可能返回多条记录或为空。
`dig @<DNS_SERVER> -p <DNS_PORT> <SUBDOMAIN> CNAME +short`
条件：需要确认子域名是否通过 CNAME 指向其他主机，或判断是否存在接管/第三方托管线索时使用。
作用：输出 CNAME 目标；本地实测子域名返回 CNAME 目标主机名，应继续解析目标 A/AAAA 并检查目标是否仍存在，不能把 CNAME 本身当作最终地址。
`dig @<DNS_SERVER> -p <DNS_PORT> <DOMAIN> TXT +short`
条件：需要查看 SPF、站点验证或其他 TXT 声明时使用；SPF 较长时可能被分成多个字符串片段。
作用：输出 TXT 引号字符串；本地输出以 `v=spf1` 开头的记录，应将同一名称的多段 TXT 合并后再判断 SPF 语法，避免只看第一段。
`dig @<DNS_SERVER> -p <DNS_PORT> _dmarc.<DOMAIN> TXT +short`
条件：需要核对邮件域 DMARC 策略（p=none/quarantine/reject）和报告地址时使用。
作用：输出 `_dmarc` 的 TXT；本地隔离环境返回以 `v=DMARC1` 开头的策略串，可结合 `p=` 与 `rua=` 字段解读，未配置时应记录为无记录而不是空字符串。
`dig @<DNS_SERVER> -p <DNS_PORT> mail._domainkey.<DOMAIN> TXT +short`
条件：需要核对 DKIM 选择器对应的公钥 TXT 时使用；选择器名称需从邮件头或资产清单获得，不能猜 `<SELECTOR>`。
作用：输出 DKIM 公钥 TXT；本地隔离环境返回 `v=DKIM1; k=rsa; p=...`，缺少公钥或选择器错误会得到 NXDOMAIN/NODATA。
`dig @<DNS_SERVER> -p <DNS_PORT> -x <IP> +short`
条件：需要做反向解析并核对 PTR 与正向记录是否一致时使用。
作用：输出 PTR 主机名；本地隔离环境返回配置的反向名，真实环境应再用正向 A/AAAA 查询验证双向一致，防止伪造 PTR。

## 辅助记录与解析行为

`dig @<DNS_SERVER> -p <DNS_PORT> <DOMAIN> SOA +short`
条件：需要在 WHOIS/NS 变更、缓存时间评估或排查区域迁移时使用。
作用：输出主 NS、管理员邮箱、序列号、刷新/重试/过期/最小 TTL；本地输出包含主 NS 与 5 个时间字段，序列号可用于比较不同递归缓存是否过期。
`dig @<DNS_SERVER> -p <DNS_PORT> <DOMAIN> NS +short`
条件：需要与注册信息中的权威 NS 对照或判断是否需要进一步检查域名托管时使用。
作用：输出 NS 主机名列表；应逐个解析 NS 的 A/AAAA 并核对是否位于同一组织或第三方 DNS 服务商。
`dig @<DNS_SERVER> -p <DNS_PORT> <SUBDOMAIN> SRV +short`
条件：需要确认 SIP、LDAP 等服务的 SRV 记录或邮件/统一通信基础设施时使用。
作用：输出 `priority weight port target`；本地隔离环境对 `_sip._tcp` 返回 `10 20 5060 sip...`，解析时按字段位置拆分并核对目标主机。

## 预期输出与失败分支

- 本地隔离环境已验证 A、AAAA、MX、TXT、NS、SOA、CNAME、SRV、PTR、SPF、DKIM 与 DMARC 查询命令及 `+short` 输出格式。
- 常见失败包括：域名不存在（NXDOMAIN）、记录类型存在但值为空（NODATA）、CNAME 与同名的其他记录冲突、TXT 分段/引号转义、MX 优先级排序、TTL 缓存导致新旧值并存，以及 DNS 服务不可达或超时；应检查 dig 的 `status:`、`ANSWER:` 区和查询时间。
- CNAME 目标、MX 主机和 NS 主机需要继续解析；PTR 需与正向解析互相验证；SPF 的 `include` 链需要逐级展开并记录查询次数，避免超过 10 次 DNS 查询限制。
- 不要对未授权域名做 AXFR 或大规模子域名枚举；本卡片验证的是单域名公开记录查询，不构成对目标 DNS 服务的安全评估。
- WHOIS/RDAP 中的 NS 与当前 DNS NS 可能不一致，应保留两个时间点的快照以便区分迁移和伪造。

## 对应检测观测

- 防御方可在递归/权威 DNS 日志中观察同一来源对同一域名的多记录类型连续查询、短时间大量不存在名称、PTR/SRV 探测和不同子域名的规律性访问。
- 邮件网关可结合 SPF/DKIM/DMARC 查询日志与 `Authentication-Results` 结果，检查 `_dmarc`/`_domainkey` 记录变更和验证失败突增。
- 若发现 CNAME 指向已释放的第三方主机或不存在的 NS，应记录首次观测时间、解析链和证书信息，并与 DNS 变更审计记录关联；单次查询结果只是观测快照。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离 DNS 服务上实测 dig 9.20.31 对各类记录和 `+short` 输出的查询。
- dig 来自 BIND 工具集，按 ISC 许可发布；DNS 记录为授权目标的公开信息。卡片不包含真实目标域名、真实 IP、真实邮件密钥或生产查询日志。
- 相关：[域名注册](域名注册.md)、[证书透明度](证书透明度.md)、[数字取证](../../../README.md)。
