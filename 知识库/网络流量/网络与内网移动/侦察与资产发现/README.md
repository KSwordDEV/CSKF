# 侦察与资产发现方法（R-AUDIT-03）

## 1. 标题与范围

本目录对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-AUDIT-03` 行，补「被动/主动侦察流程、DNS/证书/ASN/云资产/子域发现、端口服务与版本识别、来源置信度与去重记录」。适用前提是对 `<DOMAIN>`、`<ASN>`、`<CIDR>`、`<TARGET_IP>` 持有书面授权，主动扫描只在授权网段与隔离靶场执行；示例仅用 `lab.test`、`192.0.2.0/24`、`10.0.0.0/8`，不写真实目标、凭据或外部 C2 地址。

证据状态：**静态摘录**。本文对照 subfinder、Amass 固定提交源码与 Nmap 官方参考文档摘录字段、默认值与流程，未安装或运行上述工具，未对任何真实域名或 IP 发起解析、证书查询或端口扫描。

## 2. 机制与材料拆解

### 2.1 被动侦察与来源去重记录

[subfinder `pkg/runner/enumerate.go`](上游原文/subfinder/pkg/runner/enumerate.go) 的 `EnumerateSingleDomainWithCtx`（第 35–160 行）给出 passive 阶段的核心结构，原文注释与逻辑：

> `// Create a unique map for filtering duplicate subdomains out` → `uniqueMap := make(map[string]resolve.HostEntry)`
> `// Create a map to track sources for each host` → `sourceMap := make(map[string]map[string]struct{})`
> `sourceMap[subdomain][result.Source] = struct{}{}`
> `skippedCounts[result.Source]++`（用于域名后缀、合法性过滤与重复计数）

据此落盘的每条资产至少记录 `host`、`first_source`、`sources[]`、`wildcard_certificate`、`skipped_by_source`，而不是只留一串去重后的主机名。[`pkg/runner/outputter.go`](上游原文/subfinder/pkg/runner/outputter.go) 的 `WriteSourceHost` / `writeSourceHostEntries`（第 191–207 行）即按 `sourceMap` 输出来源维度；[`pkg/subscraping/types.go`](上游原文/subfinder/pkg/subscraping/types.go) 的 `Source` 接口含 `Name()`、`IsDefault()`、`HasRecursiveSupport()`、`KeyRequirement()`、`Statistics()`（含 `Requests`/`Errors`/`Results`/`Skipped`），可用来解释每个被动源的覆盖范围与失败原因。

### 2.2 DNS、证书、ASN 与云资产范围

[Amass `config/config.go`](上游原文/Amass/config/config.go) 的 `Scope`（第 164–192 行）显式列出 `Domains`、`IP`、`ASNs`、`CIDRs`、`Ports`、`Blacklist`；`NewConfig`（第 195–225 行）默认 `Scope{Ports: []int{80, 443}}`、`MinimumTTL: 1440`、`DefaultTransformations: &Transformation{TTL: 1440, Confidence: 50, Priority: 5}`。`CheckSettings`（第 232–243 行）规定「brute forcing cannot be performed without DNS resolution」「active enumeration cannot be performed without DNS resolution」，即被动与主动模式必须分开记录。

[`config/transform.go`](上游原文/Amass/config/transform.go) 的 `Transformation{Priority, Confidence, Exclude, TTL}` 与 `loadTransformSettings`（第 38–60 行）在单条转换未设置信度时回退到 `DefaultTransformations.Confidence`，未设 TTL 时回退到 1440（秒）；[`config/scope.go`](上游原文/Amass/config/scope.go) 的 `IsDomainInScope`、`IsAddressInScope`、`Blacklisted` 与 [`config/datasrcs.go`](上游原文/Amass/config/datasrcs.go) 的 `DataSource{Name, TTL, Creds}` 构成范围、数据源与凭据分离的配置面。

资产发现分层建议：

| 层 | 输入 | 主要来源/字段 | 输出与置信度口径 |
| --- | --- | --- | --- |
| 被动 DNS/证书 | `<DOMAIN>` | 证书透明日志、被动 DNS 源名（`sourceMap`）、wildcard 标记 | 多源一致且解析存活 → 高；仅单源历史记录 → 中/低 |
| ASN/CIDR/云段 | `<ASN>`、`<CIDR>` | `Scope.ASNs`/`CIDRs`、WHOIS/RIR 与云前缀公告 | 与授权清单一致才纳入主动范围，未核实标「待核实」 |
| 主动解析与子域验证 | 去重后候选集 | `resolvers.go` 解析器与 QPS 约束、TTL | 记录首次/末次解析时间与应答 IP |
| 端口/服务/版本 | 授权 `<TARGET_IP>` | Nmap 主机发现、端口扫描技术、服务与版本探测 | 端口状态 + 服务名 + 版本 + 探测依据，版本未确认写「待核实」 |

### 2.3 端口服务与版本识别

[Nmap 官方参考《Host Discovery》](上游原文/文档/nmap-host-discovery.html) 原文：「One of the very first steps in any network reconnaissance mission is to reduce a (sometimes huge) set of IP ranges into a list of active or interesting hosts.」[《Port Scanning Techniques》](上游原文/文档/nmap-port-scanning-techniques.html) 指出不同扫描技术适用于不同网络条件，默认值并不等于最优。[《Service and Version Detection》](上游原文/文档/nmap-version-detection.html) 原文：「Using its `nmap-services` database of about 2,200 well-known services, Nmap would report that those ports probably correspond to a mail server (SMTP), web server (HTTP), and name server (DNS) respectively. ... However, you should not bet your security on this! People can and do run services on strange ports.」因此端口→服务名只是先验映射，必须叠加指纹/横幅探测并记录 `method`/`conf`；未拿到可靠 fingerprint 时只写「端口开放，服务待核实」。

### 2.4 来源置信度与去重记录模板

| 资产键 | 来源集合 | 采集时间（UTC） | 存活/解析 | 置信度 | 去重与排除理由 |
| --- | --- | --- | --- | --- | --- |
| `<HOST>` | `<SOURCE_A>;<SOURCE_B>` | `<UTC_TIME>` | `pass`/`fail`/`unknown` | 高（≥2 源且解析一致）/中（1 源新鲜）/低（历史或 wildcard） | 按 `uniqueMap` 合并，重复源计入 `skippedCounts`；`Blacklist` 命中写排除 |

禁止把「被动源报告过」等同于「当前存活」，也禁止把 wildcard 证书命中的猜测主机名当作已验证资产。

### 2.5 被动到主动的衔接与记录核对

1. **范围闸门**：先把被动结果按 `IsDomainInScope` / `IsAddressInScope` / `Blacklisted`（[`config/scope.go`](上游原文/Amass/config/scope.go) 第 239、276、311 行）过滤，再与授权书中的 `<DOMAIN>`、`<ASN>`、`<CIDR>` 逐项比对；任何不在授权清单内的候选只保留为被动记录，不进入主动端口与版本识别。
2. **解析器与速率**：[`config/resolvers.go`](上游原文/Amass/config/resolvers.go) 的 `ResolversQPS`/`TrustedQPS` 约束主动解析速率；记录实际使用的解析器组、QPS 上限与失败重试次数，避免把限流造成的 `NXDOMAIN`/无应答误记为资产不存在。
3. **去重键统一**：以规范化主机名 + 解析 IP + 端口 + 服务指纹作为资产唯一键；同一 IP 的多个 `<HOST>` 在映射中并列保留，不合并掉来源差异。
4. **失败留痕**：`Statistics{Requests, Errors, Results, Skipped}`（[`types.go`](上游原文/subfinder/pkg/subscraping/types.go) 第 33–39 行）按源记录，便于区分「源无数据」与「源查询失败」，支撑后续覆盖缺口说明。
   - 同类失败在多个源同时出现时，先核对解析器、网络出口与凭据有效期，再判定资产缺失。
   - `KeyRequirement`（[`types.go`](上游原文/subfinder/pkg/subscraping/types.go) 第 41–48 行）区分 `NoKey`/`OptionalKey`/`RequiredKey`，未配置密钥的源应记为「未覆盖」而非「无结果」。
5. **结论分级**：只把「授权范围内 + 至少一次存活解析 + 明确服务指纹」的条目写为已确认资产；其余标「待核实」并附缺哪一项证据。

本目录交付物只保留方法、字段口径与核对清单，不存放资产清单、扫描输出或抓取结果；实战产出的 `<HOST>`、`<TARGET_IP>` 与解析记录须按授权书单独脱敏归档，不进入正式知识库正文。后续若拆具体工具命令卡，按 [数据契约](../../../../项目文档/数据契约.md) 的「命令卡」一节写单行命令、条件与作用，并把发现结果回填到本文的来源置信度模板。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 主动端口扫描 | 防火墙/Zeek `conn.log`：`id.orig_h`、`id.resp_p`、`conn_state`、`history`、`orig_pkts`、`resp_pkts`、`duration`； Suricata `eve.json` 的 `flow`/`alert` | 资产巡检、监控探针、 vulnerability scanner 同样产生扇出；需按授权时间窗与源资产清单过滤 |
| 服务/版本探测 | HTTP `user_agent`/`host`、TLS `server_name`/`ja3`、DNS `query`、Banner 文本 | 探测会带非标准请求头或畸形握手，合法客户端库也会产生类似形态；不能单字段定性 |
| 被动 DNS/证书查询 | 递归解析器 `qname`/`qtype`、证书透明日志检索无本地被动日志 | 被动查询通常不产生目标侧日志，覆盖范围须在结论中标明「无目标侧可见性」 |
| 来源与去重误差 | `sourceMap`、`skippedCounts`、`Confidence`、`TTL`、`Blacklist` | 同一 IP 多域名、CDN 共享证书、wildcard DNS 会造成高误判；按解析结果和授权清单二次去噪 |
| 主动动作边界 | 任务单：授权范围 `<DOMAIN>`/`<ASN>`/`<CIDR>`、允许时间窗、QPS 上限、停止条件 | 超出授权清单的 IP 不进入主动阶段；先被动、后主动，且主动探测须单独授权 |

**ATT&CK ID（已按 `mitre-attack/attack-stix-data` v20.2 核对）**：`T1590`（Gather Victim Network Information）及 `T1590.001`（Domain Properties）、`T1590.002`（DNS）、`T1590.005`（IP Addresses）；`T1596`（Search Open Technical Databases）及 `T1596.001`（DNS/Passive DNS）、`T1596.002`（WHOIS）；`T1595`（Active Scanning）及 `T1595.001`（Scanning IP Blocks）、`T1595.002`（Vulnerability Scanning）。具体工具参数对应的其它 ID **写卡时核对**。

## 4. 来源与许可

- **证据状态**：`静态摘录`。只摘录源码字段、默认值与官方文档关键段落，未执行 subfinder/Amass/Nmap，未采集任何资产或流量。
- **代码上游**：subfinder，<https://github.com/projectdiscovery/subfinder>，提交 `2b99ab6f610332cf14606396a3518fe529c24346`，许可 MIT（[`subfinder/LICENSE.md`](上游原文/subfinder/LICENSE.md)）；Amass，<https://github.com/OWASP/Amass>，标签 `v5.1.3`、提交 `a284d25a890cbb561a53410080a3fd96bbaa7312`，许可 Apache License 2.0（[`Amass/LICENSE`](上游原文/Amass/LICENSE)）。**Amass 与 Nmap 文档独立归档，不并入自写 MIT 内容。**
- **官方公开文档**：Nmap Project《Nmap Network Scanning》第 15 章 Host Discovery / Port Scanning Techniques / Service and Version Detection，<https://nmap.org/book/>，取得时间 2026-12-24，原文存 [上游原文/文档/](上游原文/文档/)。归档说明见 [上游原文/README.md](上游原文/README.md)，哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **本项目补写**：流程分层、置信度与去重记录模板、检测观测与核对清单为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于授权范围内的资产发现与防御观测核对；上游字段对应上述提交/标签，Nmap 端口服务先验数量随版本变化；本节不提供针对真实第三方部署的主动探测步骤。

上游原文归档与校验见 [上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
