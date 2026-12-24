# 上游原文清单（IPv6 与基础服务）

取得时间：2026-12-24。本目录服务于 R-DEEP-113（IPv6 ND/RA/SLAAC、DHCPv6、RA Guard/DHCPv6-Shield/SAVI 与双栈隔离差异）、R-DEEP-114（DHCPv4、中继代理与 Option 82、Rogue DHCP 与 DHCP Snooping/DAI 前置条件）和 R-DEEP-115（BIND/nsd/Unbound 的 TSIG、动态更新、区域传送与 DNSSEC 解析边界）。开源文件均为按固定提交复制的原文，官方 RFC 为抓取的原始 HTML，未改写（`isc-bind9` 仅保留所选源码与 ARM 文档章节文件）；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## radvd-project/radvd

- 来源 URL：https://github.com/radvd-project/radvd
- 固定提交：`2834c1033a3cab18803b6fb5aca977cb01acaf2a`（`git clone --depth 1`）
- 许可：BSD 风格的 radvd 许可（含广告条款与有限再分发说明，全文见 `radvd/COPYRIGHT`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 RA 字段构造、前缀/路由/RDNSS/DNSSL 选项与默认参数上下限；示例前缀只使用 `2001:db8::/32` 等文档网段，不在真实链路广播 RA

| 文件（相对本目录） | 用途 |
| --- | --- |
| `radvd/COPYRIGHT` | radvd 许可全文 |
| `radvd/defaults.h` | `DFLT_MaxRtrAdvInterval`（600 s）、`DFLT_AdvDefaultLifetime`（3×MaxRtrAdvInterval）、RDNSS/DNSSL Lifetime 默认值与上下限（含 RFC 8316 边界注释） |
| `radvd/send.c` | `send_ra` 组包：`nd_ra_curhoplimit`、M 位（`ND_RA_FLAG_MANAGED`）、O 位（`ND_RA_FLAG_OTHER`）、前缀选项、Source Link-Layer Address、MTU、RDNSS/DNSSL 选项与生命周期 |
| `radvd/radvd.conf.5.man` | `AdvSendAdvert`、`AdvManagedFlag`、`AdvOtherConfigFlag`、`MinRtrAdvInterval`/`MaxRtrAdvInterval`、`AdvDefaultLifetime`、`prefix`、`route`、`RDNSS`、`DNSSL` 配置手册 |
| `radvd/radvd.conf.example` | 官方示例配置（含 `prefix 2001:db8:.../64`、`AdvOnLink`/`AdvAutonomous`、RDNSS/DNSSL 段；注释明确说明非真实生产配置） |

## rsmarples/dhcpcd

- 来源 URL：https://github.com/rsmarples/dhcpcd （本地 `git remote get-url origin` 实测为该地址，上游主页 https://roy.marples.name/projects/dhcpcd ）
- 固定提交：`a790d68febebd1971c60587c3b9362c8b8677c56`（`git clone --depth 1`）
- 许可：ISC License（见 `dhcpcd/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对客户端 RA 处理（Hop Limit 255 检查、M/O 位触发 `dhcp6_start`）与 DHCPv6 选项/租约流程；不向网络发起 DHCPv6 请求

| 文件（相对本目录） | 用途 |
| --- | --- |
| `dhcpcd/LICENSE` | ISC 许可全文 |
| `dhcpcd/src/ipv6nd.c` | 接收 RA 校验：Hop Limit 必须等于 255（`hoplimit != 255` 报错）、读取 Router Lifetime 与 CurHopLimit、`ND_RA_FLAG_MANAGED` 触发 `DH6S_REQUEST`、`ND_RA_FLAG_OTHER` 触发 `DH6S_INFORM` |
| `dhcpcd/src/dhcp6.c` | DHCPv6 客户端选项映射（`D6_OPTION_DNS_SERVERS`、`D6_OPTION_RAPID_COMMIT`、`D6_OPTION_SERVERID`、`D6_OPTION_CLIENTID`、`D6_OPTION_IA_PD` 等）与 Solicit/Reply/租约处理 |
| `dhcpcd/src/dhcpcd.conf.5.in` | 客户端配置指令手册（IPv6RS/SLAAC/DHCPv6 控制、`rapid_commit`、选项白/黑名单 `allowinterfaces`/`reject` 等） |

## IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，未改写；许可见 RFC 文档版权条款（IETF Trust），**独立归档，不并入自写 MIT 内容**。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC8415.html` | https://www.rfc-editor.org/rfc/rfc8415.html | DHCPv6 现行标准：UDP 546/547、消息类型（Solicit=1 至 Relay-reply=13）、Relay-forward 封装、DUID、IA_NA/IA_TA/IA_PD、OPTION_ORO、Rapid Commit、第 20 节认证与 Reconfigure 强制认证、Reconfigure Message option |
| `文档/RFC6105.html` | https://www.rfc-editor.org/rfc/rfc6105.html | IPv6 RA-Guard（Informational）：源链路层地址/入端口/IP 源地址/前缀/Router Priority 校验、静态无状态与有状态学习模式、第 5 节失效边界（Hub、隧道）与第 6 节学习窗口风险 |
| `文档/RFC7610.html` | https://www.rfc-editor.org/rfc/rfc7610.html | DHCPv6-Shield（BCP 199）：在二层接入设备区分信任/非信任端口过滤服务器侧 DHCPv6 报文；明确不覆盖 RA 等其他 IPv6 配置面 |
| `文档/RFC7039.html` | https://www.rfc-editor.org/rfc/rfc7039.html | SAVI 框架（Source Address Validation Improvements）：IP 源地址与绑定锚点（binding anchor）绑定表概念，用于解释 ND Snooping/SAVI 与 DHCP 地址分配的关联 |
| `文档/RFC6106.html` | https://www.rfc-editor.org/rfc/rfc6106.html | 历史版本：RA 携带 RDNSS/DNSSL 选项；已被 RFC 8106 取代，保留用于解释旧设备默认生命周期差异 |
| `文档/RFC8106.html` | https://www.rfc-editor.org/rfc/rfc8106.html | 现行 RA DNS 配置标准：RDNSS 与 DNSSL 选项格式、接收与解析器排序规则、替代 RFC 6106 后的默认生命周期调整 |

## 同库复用原件（未重复复制，直接相对路径引用）

以下原件已归档在相邻目录 [分段绕过与IPv6/上游原文/README.md](../../分段绕过与IPv6/上游原文/README.md)，本页与 `IPv6_ND与RA安全机制.md` 通过相对链接直接引用：

- [文档/RFC4861.html](../../分段绕过与IPv6/上游原文/文档/RFC4861.html)（原始 URL https://www.rfc-editor.org/rfc/rfc4861.html ，Neighbor Discovery / ICMPv6 RA、NS、NA、Redirect、Hop Limit 255 与邻居状态机）
- [文档/RFC4862.html](../../分段绕过与IPv6/上游原文/文档/RFC4862.html)（原始 URL https://www.rfc-editor.org/rfc/rfc4862.html ，SLAAC 前缀处理规则、接口标识生成与重复地址检测 DAD）
- `../../分段绕过与IPv6/上游原文/thc-ipv6/` 下的 `fake_router6.c`、`fake_dhcps6.c`、`redir6.c`、`thc-ipv6.8` 与 `LICENSE`（固定提交 `477fa5b9fba07c30310e3d8bd9b059ff88e23e61`，AGPL v3，独立归档，不并入自写 MIT 内容）——仅静态核对攻击侧报文构造条件与参数语义，不编译不发送。

> 注：核对厂商 DHCPv6-Shield 文档编号时，RFC 7610 才是 DHCPv6-Shield；RFC 7353 为 BGP Path Validation 安全需求，与本主题无关，未归档。

---

以下部分为 R-DEEP-114 与 R-DEEP-115 新增归档，与上方 R-DEEP-113 文件互不覆盖。

## R-DEEP-114：isc-projects/dhcp

- 来源 URL：https://github.com/isc-projects/dhcp （克隆自 `https://github.com/isc-projects/dhcp.git`）
- 固定版本与提交：tag `v4_4_3`，提交 `33226f2d76b6b7a06df6b76abbb3526100f5ae2d`（`git clone --depth 1 --branch v4_4_3`）
- 许可：ISC DHCP 4.4.x 主体采用 Mozilla Public License 2.0（见 `isc-dhcp/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 DHCPv4 选项编号、中继代理 Option 82 追加/替换/丢弃策略与租约文件格式；不在真实网络运行 DHCP 服务端或伪造 DHCP 报文

| 文件（相对本目录） | 用途 |
| --- | --- |
| `isc-dhcp/LICENSE` | MPL-2.0 许可全文 |
| `isc-dhcp/includes/dhcp.h` | 选项号定义：53 `DHO_DHCP_MESSAGE_TYPE`（第 142 行）、54 `DHO_DHCP_SERVER_IDENTIFIER`（第 143 行）、82 `DHO_DHCP_AGENT_OPTIONS`（第 155 行），消息类型 `DHCPDISCOVER=1` 至 `DHCPINFORM=8`（第 168–175 行） |
| `isc-dhcp/common/dhcp-options.5` | `agent.circuit-id` 与 `agent.remote-id` 子选项语义与厂商自定义格式说明（第 1328–1366 行） |
| `isc-dhcp/relay/dhcrelay.c` | 中继计数器与 `agent_relay_mode` 默认值（第 63–96 行）、服务器应答中 `giaddr` 非法/不匹配丢弃逻辑（第 930–935、1061–1118 行）、`add_relay_agent_options` 对已有 Option 82 按 `-m` 模式分支（第 1211–1308 行）、转发时 `giaddr` 与 `hops` 处理（第 960–985 行） |
| `isc-dhcp/relay/dhcrelay.8` | `-m append\|replace\|forward\|discard` 对已有 Option 82 与 `giaddr=0` 报文的处置说明（第 266–274 行），`-U` RFC 3527 Link Selection 子选项与 `giaddr` 改写（第 276–290 行） |
| `isc-dhcp/server/dhcp.c` | L2 接入设备追加 Option 82 但不设 `giaddr` 的场景注释及 RENEW 单播（`ciaddr` 非零、`giaddr=0`）复用租约 `agent_options` 的条件（第 148–192 行），Option 54 检测与租约过期处理（第 2227–2240 行） |
| `isc-dhcp/server/dhcpd.leases.5` | 租约文件 `starts`/`ends`（第 209–218 行）与 `binding state`（`active`/`free`/`abandoned`，第 260–266 行）格式 |

### R-DEEP-114 IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，未改写；许可见 RFC 文档版权条款（IETF Trust），**独立归档，不并入自写 MIT 内容**。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC2131.html` | https://www.rfc-editor.org/rfc/rfc2131.html | DHCPv4 现行主规范：报文字段（`ciaddr`/`yiaddr`/`giaddr`/`chaddr`）、UDP 67/68、DORA 流程（§3.1 第 699–718 行）、`giaddr` 与 `ciaddr` 组合下的广播/单播应答规则（第 1270–1275 行）、客户端状态机（§4.4）与安全考虑（§7） |
| `文档/RFC2132.html` | https://www.rfc-editor.org/rfc/rfc2132.html | DHCP 选项与 BOOTP Vendor Extensions：Option 53 消息类型表（§9.6 第 1469–1484 行）、Option 54 Server Identifier（§9.7 第 1491–1502 行） |
| `文档/RFC3046.html` | https://www.rfc-editor.org/rfc/rfc3046.html | DHCP Relay Agent Information Option（Option 82，Standards Track，见该 HTML 第 222 行）：Agent Circuit ID（子选项 1）与 Agent Remote ID（子选项 2）格式；中继默认关闭且 SHOULD 配置开启（§2.1 第 281–286 行）、非信任端口 `giaddr=0` 且自带 Option 82 必须丢弃并计数（第 293–302 行）、既有非零 `giaddr` 转发规则（第 361–367 行） |
| `文档/RFC3527.html` | https://www.rfc-editor.org/rfc/rfc3527.html | Link Selection 子选项（子选项值 5，第 267–271 行）：把选子网的地址与回包给中继的 `giaddr` 解耦（§3 第 153–180 行），安全考虑指出可跨子网地址池消耗放大（§4 第 246–258 行），并再次声明 `giaddr=0` 带 Option 82 的非信任入口报文须丢弃（第 263–265 行） |

## R-DEEP-115：isc-projects/bind9、NLnetLabs/unbound、NLnetLabs/nsd

以下三个开源项目均按 `2–6` 个相关源码/配置文档文件加许可文件归档，**独立归档，不并入自写 MIT 内容**。

### isc-projects/bind9

- 来源 URL：https://github.com/isc-projects/bind9
- 固定版本与提交：tag `v9.20.32`，提交 `1d7ea6e3cb45be4dddf07d868e39b3ee975dfb7a`（`git clone --depth 1 --branch v9.20.32`）
- 许可：Mozilla Public License 2.0（见 `isc-bind9/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 TSIG 验证顺序、动态更新 ACL/SSU 策略与 ARM 默认值说明；不运行 `named` 或执行真实区域更新

| 文件（相对本目录） | 用途 |
| --- | --- |
| `isc-bind9/LICENSE` | MPL-2.0 许可全文 |
| `isc-bind9/lib/dns/tsig.c` | TSIG 算法名（`hmac-sha256` 等，第 66–105 行）、`DNS_TSIG_FUDGE` 默认值引用（第 688 行）、响应错误签名条件（第 707–708、1239–1240 行）、`dns_tsig_verify` 密钥名/算法核对与查找（第 1015–1067 行）、MAC 摘要验证（第 1229–1238 行）与时间/fudge 窗口检查（第 1247–1265 行，先验 MAC 再判 BADTIME） |
| `isc-bind9/lib/ns/update.c` | 动态更新 ACL 判定日志（`denied`/`approved`，`client->signer` 记录，第 385–412 行）、区域冻结时 REFUSED（第 1681–1685 行）、更新段预扫描与越界 `NOTZONE`（第 1691–1714 行）及 SSU 规则检查调用（第 916–932、976–985 行） |
| `isc-bind9/doc/arm/reference.rst` | BIND 9.20 ARM 配置参考：`dnssec-validation` 默认 `auto` 与 RFC 5011 根信任锚（第 2532–2565 行）、`allow-update` 默认拒绝所有主机（第 2994–3011 行）、`allow-update-forwarding` 默认 `{ none; }` 及转发暴露风险（第 3013–3035 行）、`allow-transfer` 默认 `none` 且入站 TLS 默认不做客户端认证（第 3037–3066 行）、`update-policy` 与 `allow-update` 互斥、`update-policy local` 会话密钥说明（第 7688–7731 行） |
| `isc-bind9/doc/arm/tsig.inc.rst` | TSIG 章节：`tsig-keygen` 默认 `tsig-key`/`HMAC-SHA256`/256 bits（第 40–44 行）、密钥文件权限建议（第 79–80 行）、ACL 中 `key` 用法（第 128–140 行）、BADKEY/BADSIG 未签名错误响应与 BADTIME 签名错误响应、RCODE NOTAUTH（第 148–162 行） |
| `isc-bind9/bin/confgen/tsig-keygen.rst` | `tsig-keygen` 手册正文：默认算法 `hmac-sha256`（第 36–45 行） |
| `isc-bind9/bin/nsupdate/nsupdate.rst` | `nsupdate` 手册正文：`-k keyfile` 支持 `named.conf` 格式 `key` 文件（第 117–127 行），`-y` 把明文共享密钥放在命令行参数、会被 `ps` 和 shell history 看到而不推荐（第 227–239 行），前置条件失败则整次更新拒绝（第 247–258 行） |

### NLnetLabs/unbound

- 来源 URL：https://github.com/NLnetLabs/unbound
- 固定版本与提交：tag `release-1.26.3`，提交 `23ce5c3b5d2e28160abe81a5cb9cc2741ca4f5f6`（`git clone --depth 1 --branch release-1.26.3`）
- 许可：BSD 风格三条款许可（见 `nlnetlabs-unbound/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对递归器对 UPDATE opcode 的拒绝、RRset 缓存信任级别与防 Ghost Domain TTL 封顶、DNSSEC 相关配置默认值

| 文件（相对本目录） | 用途 |
| --- | --- |
| `nlnetlabs-unbound/LICENSE` | Unbound BSD 风格许可全文 |
| `nlnetlabs-unbound/daemon/worker.c` | 请求 opcode 检查：非 `QUERY` 且非 `NOTIFY` 一律回 `LDNS_RCODE_NOTIMPL`（第 375–380 行），因此 Unbound 递归器不接受 RFC 2136 动态更新 |
| `nlnetlabs-unbound/services/cache/rrset.c` | `need_to_update_rrset` 缓存替换规则：`sec_status_secure` 优先、非 `bogus` 优先于 `bogus`（第 135–146 行）、NS/glue TTL 不得超过被替换条目寿命的 ghost-domain 防御（第 154–167 行）、同信任级 NS 更新沿用旧 TTL（第 173–185 行）；`rrset_check_sec_status` 对缓存 `bogus` 状态沿用其剩余 TTL（第 500–517 行） |
| `nlnetlabs-unbound/doc/unbound.conf.5.in` | 配置手册：`harden-glue` 默认 `yes`（第 2088–2091 行）、`harden-dnssec-stripped` 默认 `yes`（缺失 DNSSEC 数据判 bogus，关闭则降级为 insecure，第 2104–2117 行）、`domain-insecure`（第 2525 行起）、`val-bogus-ttl` 默认 60 秒（第 2597–2606 行） |

### NLnetLabs/nsd

- 来源 URL：https://github.com/NLnetLabs/nsd
- 固定版本与提交：tag `NSD_4_11_1_REL`，提交 `2f628779b86b4555b8699692ef3b2e47a4effded`（`git clone --depth 1 --branch NSD_4_11_1_REL`）
- 许可：BSD 风格三条款许可（见 `nlnetlabs-nsd/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对权威服务器对 UPDATE 的处理、区域传送 ACL、XFR-over-TLS 和 `verifier` 边界；不向网络发送 AXFR/IXFR/NOTIFY/UPDATE 请求

| 文件（相对本目录） | 用途 |
| --- | --- |
| `nlnetlabs-nsd/LICENSE` | NSD BSD 风格许可全文 |
| `nlnetlabs-nsd/query.c` | 包 opcode 早期检查：仅允许 `QUERY` 与 `NOTIFY`；`drop-updates: yes` 且 opcode 为 UPDATE 时直接 `QUERY_DISCARDED` 静默丢弃，否则回 `NSD_RC_IMPL`（NOTIMP，第 1587–1596 行） |
| `nlnetlabs-nsd/xfrd.c` | 辅服务器传输调度：IXFR 失败禁用缓存 `XFRD_NO_IXFR_CACHE` 172800 秒（第 44、1257–1264 行），`allow_axfr_fallback` 控制 IXFR 失败后是否回退 AXFR（第 1270–1300 行） |
| `nlnetlabs-nsd/nsd.conf.5.in` | 配置手册：`drop-updates` 默认 `no`（第 383–384 行）、`request-xfr` 的 `UDP` 选项无 TSIG 时易受 Kaminsky 类攻击警告（第 869–873 行）、`allow-axfr-fallback` 默认 `yes`（第 880–882 行）、`provide-xfr` 的 `BLOCKED` 优先规则与 `tls-auth` 组合陷阱（第 900–932 行：`tls-port` 上不强制认证、需配 `tls-auth-xfr-only` 才拒绝未认证传输）、`tls-auth` 的 `auth-domain-name` 校验（第 1115–1132 行）、`verifier` 与 `verifier-timeout` 默认 0 不限时（第 686、735–738 行） |

### R-DEEP-115 IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，未改写；遵循 IETF Trust 版权与使用条款，**独立归档，不并入自写 MIT 内容**。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC2845.html` | https://www.rfc-editor.org/rfc/rfc2845.html | TSIG 原始规范（HMAC-MD5 示例，算法框架与摘要算法无关）：Fudge 默认 300 秒（第 243 行）、TSIG 必须位于附加段最后且唯一（第 267–271 行）、`NOTAUTH`/`BADSIG=16`/`BADKEY=17`/`BADTIME=18`（第 128–130、485、493 行）、§4.5 条文列出 KEY→TIME→MAC 检查顺序（第 476–479 行）与 §4.5.1/§4.5.2 错误响应签名规则（第 481–496 行，对照 BIND 实现）、TCP 多信封首末必签与至少每 100 信封一签、验签失败必须关闭连接（§4.4 第 449–472 行）、第 6.3 节说明 TSIG 只认证传输方不认证原始数据来源（第 633–638 行） |
| `文档/RFC2136.html` | https://www.rfc-editor.org/rfc/rfc2136.html | DNS UPDATE 主规范：`Opcode = UPDATE (5)`、`CLASS = NONE (254)`、`YXRRSET (7)`/`NXRRSET (8)`（第 126–132 行）、UDP 或 TCP 传输（§2.1 第 177–182 行）、Zone/Prerequisite/Update 三段结构（§2 第 141–150 行）、Zone 段 SOA 与权威区检查（§3.1 第 521–528 行）、Prerequisite 检查原子性（§3.2 第 543–549 行）、权限不足可 REFUSED 或忽略（§3.3 第 653–659 行，与实现 ACL 配合阅读）、§8.1 无认证风险与 §8.2 TCP 转发洪泛 DoS（第 1299–1317 行） |
| `文档/RFC5936.html` | https://www.rfc-editor.org/rfc/rfc5936.html | AXFR 规范：限 TCP 传输（第 309 行）、客户端多路复用与空闲连接管理（§4.1.1 第 1134–1145 行）、授权建议限制到特定客户端、建议支持 TSIG/SIG(0)、默认策略不应为开放给所有请求者（§5 第 1238–1259 行）、区数据原子加载与失败删除（§6 第 1263–1275 行） |
| `文档/RFC1995.html` | https://www.rfc-editor.org/rfc/rfc1995.html | IXFR 规范：类型值 251（第 93 行）、查询权威段携带客户端旧 SOA serial（§3 第 97–99 行）、不支持增量或差异缺失时服务端回退完整传输（§2 第 57–62 行、§4 第 113–127 行）、UDP 响应截断改走 TCP IXFR（第 74–86 行） |
| `文档/RFC4033.html` | https://www.rfc-editor.org/rfc/rfc4033.html | DNSSEC 概念与需求：认证链定义 `DNSKEY -> DS -> DNSKEY` 交替链（第 125–142 行）、验证者四种状态 Secure/Insecure/Bogus/Indeterminate（第 493–521 行）、通过 `RCODE=2`（SERVFAIL）向非验证 stub 报告 bogus、AD 位报告 secure（第 523–529 行） |
| `文档/RFC4034.html` | https://www.rfc-editor.org/rfc/rfc4034.html | DNSSEC 资源记录定义：DNSKEY、RRSIG、NSEC、DS 格式与签名覆盖范围 |
| `文档/RFC4035.html` | https://www.rfc-editor.org/rfc/rfc4035.html | DNSSEC 协议修改：响应中 DNSKEY/RRSIG/NSEC/DS 携带规则、NSEC 认证否定存在需完整 NSEC 集且缺失时须重查但受工作量上限约束（第 1793–1799 行）、RRSIG 全部验证失败时视为 BAD 且递归查询必须回 `RCODE 2`（除非原查询置 CD 位才返回完整响应，§5.5 第 1805–1812 行） |

## 同库复用原件（R-DEEP-115 未重复复制）

- Zeek `dhcp.log` 官方说明原件：[Zeek地址分配/原文.md](../../../Zeek日志/Zeek地址分配/原文.md)（库内已归档的 Zeek `dhcp.log` 文档，供 R-DEEP-114 交叉核对 `mac`、`host_name`、`msg_types`、`server_addr` 等字段）。
