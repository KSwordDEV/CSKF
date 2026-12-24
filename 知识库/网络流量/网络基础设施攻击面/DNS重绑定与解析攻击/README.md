# DNS Rebinding 与解析层攻击（R-AUDIT-38）

范围：梳理 DNS rebinding 的浏览器/服务端前提、TTL 与解析器差异、缓存投毒与 DoH/DoT 绕过边界，以及应用出口校验与检测观测。

安全边界：仅用于授权靶场与自有服务的安全评估；示例域名与地址使用 `<DOMAIN>`、`<TARGET_IP>`（回环、私网或 192.0.2.x 文档网段），不针对真实第三方部署执行。

## 机制与材料拆解

### 1. 浏览器与服务端前提

- [singularity/Readme.md](上游原文/singularity/Readme.md) 定义：“It includes the necessary components to rebind the IP address of the attack server DNS name to the target machine's IP address and to serve attack payloads to exploit vulnerable software on the target machine.”
- 关键前提：同源策略按 `(scheme, host, port)` 判定同源，而 DNS 解析可把同一个 `<DOMAIN>` 的 A/AAAA 记录从攻击服务器地址改为 `<TARGET_IP>`；浏览器在 TTL 过期后重新解析，却沿用原 origin，于是页面脚本获得向内网/本机服务发请求的能力。
- 服务端前提：被访问服务仅凭 `Host` 头或网络可达性授权，缺少 Host 白名单、Origin/CSRF 检查与认证。
- 上游 Readme 列出典型暴露面（仅绑 `localhost` 的管理接口、本地 API、Docker API、Ollama、etcd 等）及其样本载荷名称；本库只记录机制与核对条件，不收录或运行攻击载荷。
- 浏览器侧防护现状见 [singularity/Readme.md](上游原文/singularity/Readme.md) 更新记录：“Chrome release 142 added Local Network Access (LNA), which prevents DNS rebinding attack techniques implemented in Singularity”。
- 同文件续：“Local Network Access blocks Singularity's Fetch API and inline-frame attack methods in current Chrome and Firefox versions. We updated Singularity with the Popup Window attack method ... One click is required because browsers block popups opened without a user gesture.”
- 结论：LNA 属于浏览器侧请求目标校验，与 DNS 传输是否加密无关；弹窗方式仍需用户手势，不能视为无交互绕过。

### 2. TTL 与解析器差异（上游代码证据）

- [singularity/singularity.go](上游原文/singularity/singularity.go) 的 `DNSRebindingStrategy` 映射四种策略：`rr`（`DNSRebindFromQueryRoundRobin`）、`fs`（`DNSRebindFromQueryFirstThenSecond`）、`rd`（`DNSRebindFromQueryRandom`）、`ma`（`DNSRebindFromQueryMultiA`）。
- `MakeRebindDNSHandler()` 对 QNAME 最小化查询直接构造 `fmt.Sprintf("%s %s IN A %s", q.Name, "0", appConfig.ResponseIPAddr)`，以 `0` 秒 TTL 阻止缓存；CNAME 记录以 `"%s 10 IN CNAME %s."` 的 TTL 10 返回。
- `DNSRebindFromQueryFirstThenSecond()` 用 `elapsed < (time.Second * time.Duration(timeOut))` 控制先返回攻击地址、后续在超时窗内返回重绑定地址。
- `DNSRebindFromQueryMultiA()` 在 `s.FirewalledOnce == true` 时只返回 `ResponseReboundIPAddr`，否则同时返回两个 A 记录以对抗浏览器回退到首个 IP。
- 配合 [singularity/firewall.go](上游原文/singularity/firewall.go) 的 `IPTablesRule.makeAndRunRule()`，可见其用 `iptables -A INPUT -p tcp -j REJECT --reject-with tcp-reset` 强制连接失败后切换地址。
- 解析器差异结论：TTL=0 时递归解析器与浏览器缓存行为不同，部分解析器强制最小 TTL（如 1–30 秒），会改变重绑定时序；多 A 记录策略受浏览器 Happy Eyeballs/地址排序影响；QNAME 最小化与上游解析器缓存策略会改变回源查询次数。精确的最小 TTL 下限与解析器实现写卡时核对。

### 3. Hook and Control 与出口校验

- [singularity/commandcontrol.go](上游原文/singularity/commandcontrol.go) 中代理请求使用 `Mode: "same-origin"`、`Cache: "no-cache"`、`Credentials: "include"`。
- 会话由 `singularity-of-origin-session` cookie 维持，域由 `getTopProxyDomain(r.Host)` 推导。
- 防御侧要点：仅拦截跨域 `fetch` 不足以覆盖同源重绑定，应用出口必须校验目标 IP 与 Host 的一致性；`tcp-reset` 后的地址切换亦是可观测信号。

### 4. 缓存投毒与 DoH/DoT 边界

- [文档/RFC5452.html](上游原文/文档/RFC5452.html) 第 4.1 节指出部分解析器“use this for all outgoing questions. In quite a number of cases, the source port of outgoing questions is fixed at the traditional DNS assigned server port number of 53”。
- 同文档第 6 节 “Accepting Only In-Domain Records” 要求“only accept data if it is known that the originator is authoritative for the QNAME or a parent of the QNAME”，否则会接受不可信应答；这两点是伪造应答/缓存投毒成立的核心条件。
- DNSSEC 校验与源端口随机化属于对应加固；现场解析器配置写卡时核对。
- [singularity/Readme.md](上游原文/singularity/Readme.md) 对 DoH 的结论：“TL;DR: DoH (DNS over HTTPS) has no effect on rebinding attacks and protections advertised by providers can be bypassed”，并提到 WebRTC 本地 IP 泄露缓解与 DNS Bit 0x20 对重绑定的影响。
- 机制结论：DoH/DoT 只加密客户端到递归解析器的传输，改变的是旁路可见性与递归解析器选择（可能绕过本地解析器黑名单或固定 TTL 策略），不改变浏览器的同源—IP 重绑定判定；浏览器 LNA 才是独立的请求目标控制点。

### 5. 防御校验矩阵

| 防御层 | 核对动作 | 可覆盖的前提 | 局限 |
| --- | --- | --- | --- |
| 浏览器 | 确认 LNA 策略启用，关注 `Sec-Fetch-Site` 与跨网段请求 | Fetch/iframe 类同源重绑定 | 用户手势触发的弹窗方式需单独评估 |
| 递归解析器 | 私网/回环应答过滤（RPZ）、最小 TTL、DNSSEC 校验 | 常见短 TTL 重绑定与伪造应答 | 终端直连 DoH/DoT 时旁路 |
| 网络出口 | 限制 TCP 853 与未登记 DoH 端点，核查协议 41/47 隧道 | 解析器绕过与过渡隧道 | 与合法加密 DNS 业务需分流 |
| 应用入口 | `Host` 白名单、`Origin`/CSRF 检查、认证 | 内网服务被同源脚本读取或写入 | 仅校验 CORS 不足以覆盖同源请求 |
| 应用出口 | 解析一次后固定连接 IP，校验 TLS SNI/证书与 `Host` | 服务端请求伪造与出口重绑定 | 需处理合法重定向与证书校验 |

### 6. 复核边界

- 本页只静态核对 Singularity 的 DNS 策略、代理请求与防火墙拒绝方式，未启动其 DNS/HTTP 服务，未复制 `html/payloads/`。
- 上游 Readme 对 DoH、LNA、WebRTC 与 DNS Bit 0x20 的结论对应其记录时的浏览器与解析器版本；现场版本行为写卡时核对。
- RFC 5452 描述的是抗伪造应答的解析器加固，不等同于 DNS rebinding 的完整防御；两者需分别核对。

### 7. 与相邻解析攻击的区分

- 缓存投毒针对解析器缓存中的记录完整性，检测重点是应答来源、源端口与域内记录；rebinding 针对浏览器同源判定，检测重点是同一名称短时地址切换。
- DNS 隧道关注异常长 QNAME、高熵标签与高频 TXT/NULL 查询；rebinding 的 QNAME 含会话与策略段，但目的在地址切换而非数据外传。
- DoH/DoT 绕过关注的是“解析器与出口策略被旁路”，不是加密本身造成重绑定；两类信号需分开建规则。
- 文档中所有域名以 `<DOMAIN>` 占位，所有目标地址以 `<TARGET_IP>` 占位。

## 检测观测与核对清单

- DNS 侧信号：同一 QNAME 在秒级窗口内解析到公网地址与私网/回环地址（`<TARGET_IP>`）、TTL 为 0 或异常低、短时连续 A/AAAA 查询、多 A 记录同时包含公网与内网地址。
- 命名线索：上游格式为 `s-<hex>.<hex>-<session>-<method>.<DOMAIN>`，仅作特征线索，不硬编码为唯一规则。
- 应用与代理侧信号：HTTP `Host` 为外部域名但目标为私网/回环服务；同源请求中短时 `tcp-reset` 后目的地址切换；无认证本地管理接口出现外部来源 Host 的写操作。
- 解析器核对：是否启用 DNSSEC 校验、源端口随机化、in-domain/bailiwick 检查、最小 TTL 策略；字段与规则名称写卡时核对。
- 出口核对：是否允许终端直连外部 DoH/DoT（TCP 853 与 HTTPS 443 上的 DoH 端点），以及本地解析器是否对私网应答做过滤（RPZ/响应策略）。
- 应用出口校验：服务端对出站请求做 DNS 解析后固定连接 IP，并校验 TLS SNI/证书主机名与 `Host` 一致。
- 本地服务校验：校验 `Host` 白名单、`Origin`/`Sec-Fetch-Site`、CSRF 令牌与认证，不把 `0.0.0.0` 或 `127.0.0.1` 可达当作安全边界。
- 误报边界：CDN/GSLB 动态 DNS、合法 `.localhost` 与开发解析、split-horizon DNS、容器内网 DNS 都会产生短 TTL 或公私网地址切换；需结合浏览器 LNA 状态、目标端口与业务资产台账排除。
- ATT&CK ID：写卡时核对（本批未逐条映射 technique ID）。

## 来源与许可

- 来源：nccgroup/singularity（https://github.com/nccgroup/singularity），固定提交 `00a04fbaf541d96755662ccfed70a19b7ae782a9`，许可 MIT（[上游原文/singularity/LICENSE](上游原文/singularity/LICENSE)）。
- 来源：IETF RFC 5452（https://www.rfc-editor.org/rfc/rfc5452.html），许可见 RFC 文档版权条款。
- 取得时间：2026-12-24。
- 适用条件：仅静态摘录用于机制核对与检测设计；归档不含 `html/payloads/` 利用载荷，不在非授权网络启动 DNS/HTTP 服务，不复制上游示例域名用于真实请求。
- 证据状态：静态摘录。
