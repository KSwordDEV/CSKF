# mDNS 与 DNS-SD 服务枚举、缓存与应答冲突（R-DEEP-005）

本页面向授权发现测试、设备配网审计与检测工程，拆解 mDNS（RFC 6762 §6/§9）的应答与冲突机制、DNS-SD（RFC 6763 §9）的服务类型/实例枚举，以及 Avahi 0.8 对缓存 TTL、cache-flush、goodbye 与通告状态机的实现，给出服务实例名、TTL 与响应突发的可核对字段和误报边界。

证据状态：**静态摘录**。内容来自 RFC 原文与 Avahi 0.8 源码静态阅读，未在真实设备、生产网络或实际 VLAN 靶场发包；所有实验限定在隔离 VLAN、回环或私网地址（`127.0.0.1`、`192.168.<LAN>.0/24`、`10.0.0.0/8`，测试域名 `lab.test`），不涉及 Responder 类凭据捕获或中间人步骤。

## 1. 范围与占位符

- 覆盖：mDNS 权威应答边界、否定应答、冲突消解、cache-flush 与 goodbye；DNS-SD 元查询、服务类型枚举与实例枚举；Avahi 缓存更新与通告时序；检测字段与核对清单。
- 不在范围：跨网段 mDNS 反射/中继、DNS-SD 服务仿冒利用、凭据诱导与明文口令捕获（与 Responder 类命令卡区分）。
- 占位符：`<SERVICE_TYPE>`、`<INSTANCE_NAME>`、`<DOMAIN>`、`<VLAN_IFACE>`、`<TTL>`、`<TARGET_IP>`。示例使用 `_http._tcp.lab.test`、`_services._dns-sd._udp.lab.test`。
- 上层导航：[配网与本地发现](../README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 权威应答与响应聚合（RFC 6762 §6）

[RFC 6762 §6 Responding](上游原文/RFC/rfc6762.txt) 第 705–717 行规定，响应资源记录段只能包含响应者明确具权威的记录：

> "A Multicast DNS responder MUST NOT place records from its cache, which have been learned from other responders on the network, in the Resource Record Sections of outgoing response messages. Only an authoritative source for a given record is allowed to issue responses containing that record."

第 719–726 行给出问题匹配规则：记录名匹配问题名，rrtype 匹配 qtype（除非 qtype 为 `ANY`(255) 或 rrtype 为 `CNAME`(5)），rrclass 匹配 qclass（除非 qclass 为 `ANY`(255)）。第 870 行起定义 `6.1 Negative Responses`（对不存在服务/实例的否定应答），第 1082 行起定义 `6.4 Response Aggregation`；第 1141 行起 `6.6 Cooperating Multicast Responders` 约束多个响应者协同，避免同一记录被重复或冲突广播。检测上需区分「一个设备聚合多条权威记录」与「多个源各发同类记录」：前者属正常聚合，后者可能是名称冲突或仿冒。

### 2.2 冲突消解与 cache-flush（RFC 6762 §9、§10.2）

[RFC 6762 §9 Conflict Resolution](上游原文/RFC/rfc6762.txt) 第 1711–1728 行定义冲突条件：响应者对自己具权威的唯一记录收到同 name/rrtype/rrclass 但 rdata 不一致的响应；rdata 完全相同的记录不算冲突，允许代理或容错场景多源应答。第 1730–1745 行要求：

> "Whenever a Multicast DNS responder receives any Multicast DNS response (solicited or otherwise) containing a conflicting resource record ... the Multicast DNS responder MUST immediately reset its conflicted unique record to probing state, and go through the startup steps described above in Section 8, 'Probing and Announcing on Startup'."

第 8.2 节（第 1503–1605 行）为同时探测决胜（Simultaneous Probe Tiebreaking），以排序比较决定胜者，败者必须停止使用该名称。第 10.2 节（第 1884–1941 行）定义 cache-flush bit（RR CLASS 最高位）：带该位的唯一记录到达时，邻居应淘汰缓存中早于 1 秒的同名同类型旧记录；第 1700 行说明关闭服务时通常可省略 goodbye 公告，因为 cache-flush 已能触发淘汰。名称冲突会引发一轮探测/公告报文突发，这是真实协议行为，不能一律判为攻击。

### 2.3 DNS-SD 枚举（RFC 6763 §9 与 §4）

[RFC 6763 §9 Service Type Enumeration](上游原文/RFC/rfc6763.txt) 第 1463–1483 行定义网络管理用的元查询：

> "A DNS query for PTR records with the name `_services._dns-sd._udp.<Domain>` yields a set of PTR records, where the rdata of each PTR record is the two-label `<Service>` name, plus the same domain, e.g., `_http._tcp.<Domain>`."

第 4 节（第 287–478 行）定义服务实例枚举：查询 `<Service>.<Domain>` 的 PTR 得到实例名，再对实例名查询 SRV（端口、目标主机）与 TXT（键值对参数）；§7.1（第 1141–1187 行）定义 `_sub._<Service>._tcp` 子类型选择性枚举。因此「服务类型枚举 → 实例枚举 → SRV/TXT 解析」是三层可读的发现链，检测时可分别记录每层查询的 qname/qtype 与应答记录数。

### 2.4 Avahi 0.8 缓存与通告实现

[avahi-core/cache.c](上游原文/avahi-v0.8/avahi-core/cache.c) 第 276–325 行 `avahi_cache_update` 把 `r->ttl == 0` 视为 goodbye 请求并在 1 秒内过期对应记录（第 284–290 行）；`cache_flush` 为真时（第 302–313 行）淘汰 `t > 1000000` 微秒（即早于 1 秒）的同键旧记录；第 417–430 行 `avahi_cache_entry_half_ttl` 用 `age >= e->record->ttl/2` 判断何时进入半 TTL 刷新窗口。第 244 行用 `ttl * 10000` 换算微秒，说明 TTL 是缓存生命周期与刷新节奏的核心字段。

[avahi-core/announce.c](上游原文/avahi-v0.8/avahi-core/announce.c) 第 33 行 `AVAHI_ANNOUNCEMENT_JITTER_MSEC 250` 与第 111–145 行 `next_state` 表明探测需 4 轮（`a->n_iteration >= 4`，每轮间隔 `AVAHI_PROBE_INTERVAL_MSEC`），通告按 250 ms 抖动分散；第 184–231 行 `get_announcer`/`go_to_initial_state`/`new_announcer` 管理按接口与条目的通告器。客户端侧 [avahi-client/browser.c](上游原文/avahi-v0.8/avahi-client/browser.c) 与 [avahi-core/browse-service.c](上游原文/avahi-v0.8/avahi-core/browse-service.c) 分别实现浏览接口与服务端浏览回调，用于核对「枚举请求 → 回调实例」的本地日志形态。

## 3. 检测观测与核对清单

### 3.1 信号、日志与事件字段

| 观测面 | 关键字段 | 判读用途 |
| --- | --- | --- |
| 组播/单播报文（UDP 5353） | `qname`、`qtype`、`qclass`（含 cache-flush 位）、`SRV.port`、`SRV.target`、`TXT` 键名、`TTL`、`ANCOUNT`/`ARCOUNT`、源 IP/MAC | 区分元查询、实例枚举、SRV/TXT 解析与应答突发；核对 cache-flush 与 TTL |
| Avahi 守护进程日志 | `avahi_cache_update` 对应的缓存替换/ goodbye 事件、接口索引、记录 key、半 TTL 刷新 | 观察缓存淘汰与名称冲突后的探测重启 |
| 主机/交换机侧 | 同一 VLAN 内 mDNS 源地址数量、目的 `224.0.0.251`（IPv6 `ff02::fb`）、单位时间响应数、TTL 分布 | 识别异常高频应答、异常 TTL（如极短或超长）与单源多名称 |

隔离 VLAN 靶场核对方式：在仅主机/隔离 VLAN 中连接授权虚拟设备与抓包主机，先记录基线（`_services._dns-sd._udp.lab.test` 元查询与各 `<SERVICE_TYPE>` 实例），再用只读查询工具按「服务类型 → 实例 → SRV/TXT」顺序核对字段；不在含生产设备的网段发送探测或构造冲突应答。

### 3.2 判据与误报边界

| 可疑信号 | 判读要点 | 常见误报 |
| --- | --- | --- |
| 单源大量 `<INSTANCE_NAME>` 或异常 TTL 的 PTR/SRV/TXT 应答 | 对照 RFC 6762 §6 权威边界与 §9 冲突消解，检查是否同时出现探测报文与名称变更 | 设备开机/上线通告、IP 变更、正常 goodbye 与重公告；Avahi 250 ms 抖动聚合 |
| 同一 `<INSTANCE_NAME>` 出现多个不同 `SRV.target`/`port` | 核对 cache-flush 位与 1 秒时间窗，区分缓存旧记录与新权威记录 | 多网卡/多宿主机名的合法多播源、代理与容错重复应答（RFC 6762 §9 明确允许相同 rdata） |
| `_services._dns-sd._udp.lab.test` 元查询后紧跟多类型枚举 | 记录源主机、查询间隔与后续 SRV/TXT 请求；管理/资产盘点工具常做全量枚举 | 合法网络管理、打印机/投屏发现、系统服务浏览器 |
| 响应突发（短时间大量单播/组播应答） | 检查是否由冲突触发的 §8 探测重启或 §6.4 聚合造成，关联 TTL 与 goodbye | 网络恢复后设备集中上线、Wi-Fi 漫游后重公告 |

ATT&CK 映射：本页只描述发现协议机制与检测字段，不凭猜测填 Technique ID；**写卡时核对**具体行为与最终编号。

### 3.3 核对清单

- [ ] 只记录报文字段与头名，不落盘 TXT 中可能出现的凭据或令牌值。
- [ ] 区分「权威应答」与「缓存转发」，不以单一高应答速率判定仿冒。
- [ ] 核对 TTL、cache-flush 位与 goodbye（TTL=0）的组合，确认缓存淘汰符合 1 秒窗口。
- [ ] 服务实例名按 `<INSTANCE_NAME>.<SERVICE_TYPE>.<DOMAIN>` 记录并核对字符转义与大小写。
- [ ] 基线按 VLAN/接口分别维护，排除跨网段 mDNS 中继造成的地址误判。
- [ ] 所有枚举与冲突观测在隔离 VLAN 靶场完成，不向生产网段发包。

## 蓝队检查卡

- [mDNS与DNS-SD检查卡.md](mDNS与DNS-SD检查卡.md)：Avahi 服务枚举、隔离 VLAN 被动抓包、TTL/cache-flush/响应突发字段判据与误报基线（B-DEEP-004，文档核对）。

## 4. 来源与许可

- 上游原文：RFC 6762 *Multicast DNS*（IETF，2013-02，<https://www.rfc-editor.org/rfc/rfc6762.txt>）与 RFC 6763 *DNS-Based Service Discovery*（IETF，2013-02，<https://www.rfc-editor.org/rfc/rfc6763.txt>），版权归 IETF Trust 与文档作者，按 RFC 发布条款引用；Avahi `v0.8`（标签对象 `f060abee2807c943821d88839c013ce15db17b58`，<https://github.com/avahi/avahi>，LGPL-2.1-or-later，[LICENSE](上游原文/avahi-v0.8/LICENSE)）。均于 2026-12-24 取得并原样保存；非 MIT 上游**独立归档，不并入自写 MIT 内容**。详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于授权隔离 VLAN 的配网审计、字段核对与检测规则开发；不构成对第三方网络的探测授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
