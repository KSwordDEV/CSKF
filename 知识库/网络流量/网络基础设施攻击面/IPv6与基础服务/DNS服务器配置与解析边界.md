# DNS 服务器配置与解析边界（B-DEEP-086）

范围：面向权威服务器 BIND 9.20、NSD 与递归解析器 Unbound，拆解 TSIG 动态更新（RFC 2845 / RFC 2136）、AXFR/IXFR 区域传送 ACL、缓存投毒抵抗与 DNSSEC 验证链的配置语义、安全边界与运维误配点。附只读配置核对与解析验证命令、检测观测字段与规则/基线方向。本文为基于 ISC BIND 9.20 Administrator Reference Manual（ARM）、NLnet Labs NSD/Unbound 官方手册的转述与自写配置样例，不整篇复制上游 ARM 原文；未在本机或靶场启动 named、nsd 或 unbound 守护进程。

安全边界：只读核对使用 `named-checkconf`、`nsd-checkconf`、`unbound-checkconf` 和只读状态/查询命令；不在生产服务器执行 `rndc reload`/`nsd-control reload` 或修改区域文件；AXFR 与动态更新测试命令（`dig ... axfr`、`nsupdate`）只允许在已授权隔离 DNS 实验服务器与示例测试区域 `<ZONE>` 上按授权窗口运行，不得对第三方域名发起区域传送或动态更新。

## 1. 角色与解析边界先行判断

核对 DNS 配置前先分清服务器角色，三套软件的边界不同：

| 维度 | BIND 9.20（`named`） | NSD（`nsd`） | Unbound（`unbound`） |
| --- | --- | --- | --- |
| 主要角色 | 可兼任权威（primary/master 与 secondary/slave 区域）与递归缓存解析器；现代基线建议**权威与递归分离**（不同实例或不同服务器） | **纯权威服务器**，不对外提供递归解析服务（收到非本区域 RD=1 查询的递归服务关闭） | **纯递归解析与缓存服务器**（带 DNSSEC 验证能力），不是权威主从区域服务器，不负责对外提供 AXFR/IXFR 区域导出服务 |
| 动态更新接收 | 支持（`update-policy` 或 `allow-update`，接收 RFC 2136 UPDATE） | NSD 的区域更新传统上以 zonefile 替换与 IXFR/AXFR 同步为主；特定 NSD 4.x 版本是否启用 RFC 2136 动态更新及对应 zone 级授权指令**写卡时按目标版本 `nsd.conf(5)` 核对**，本卡不写未逐字核对的 NSD UPDATE 指令 | 不接收 RFC 2136 权威区域动态更新（递归缓存只根据上游响应刷新 TTL 缓存） |
| AXFR / IXFR | 作为主控向 secondary 提供（`provide-ixfr`、`allow-transfer`），作为从控向上游请求（`request-ixfr`、`also-notify`/`notify`） | 主从区域传送：`provide-xfr`（允许谁拉取）与 `request-xfr`（从哪里拉取）+ `notify`/`allow-notify` | 不对外提供区域传送；递归回源通过普通迭代查询（`stub-zone`/`forward-zone` 走 `stub-addr`/`forward-addr` 等上游地址） |
| 缓存投毒防线 | 查询源端口随机化、名称/地址 bailiwick（glue 相关域内范围）约束、RD/RA 控制、`allow-query`/`allow-recursion` 限制、`dnssec-validation` 验证链 | 无递归缓存（攻击面主要是 AXFR 泄露、非授权 UPDATE 与权威伪造流量反射/DoS），源校验重点是 TSIG 与传送/通知 ACL | 源端口随机化、`qname-minimisation`、bailiwick/`harden-glue`、`private-address`/`private-domain` 防 DNS rebinding、`auto-trust-anchor-file` 信任锚与 DNSSEC 严格验证 |

**典型架构风险**：在公网边界服务器上把 BIND 同时配成开放递归（`allow-recursion { any; };`）且允许区域传送（`allow-transfer` 未限制）或允许非授权更新，会同时暴露 DDoS 反射放大、缓存投毒（若验证与 ACL 薄弱）与整区内部主机名泄露三类风险。Open/closed 状态确认应从外部网络视角与本地 ACL 配置双向核对（外部扫描仅限授权范围）。

## 2. TSIG 与动态更新（RFC 2845 / RFC 2136）

协议依据（官方 URL 供离线后核对原文；本文按协议语义转述）：

- **TSIG（RFC 2845，`https://www.rfc-editor.org/rfc/rfc2845.html`）**：在 DNS 报文附加区（Additional Section）添加 `TSIG` RR，用共享密钥对整条 DNS 报文做 HMAC 消息认证码计算，覆盖消息 ID（服务器响应校验要求关联请求的 MAC 与时间）、时间签名（Time Signed）与签名时效（Fudge 窗口）。Time Signed/Fudge 机制要求通信双方时钟同步——时钟偏差超出 Fudge 会直接报 `BADTIME`（TSIG 错误码），这也是 TSIG 排障首查 NTP 的原因（见 [NTP 与 PTP 时间基线检测](../../防守检查命令卡/NTP与PTP时间基线检测.md)）。HMAC-MD5 等老旧算法不应在新部署使用，推荐 `hmac-sha256`（或更强的 `hmac-sha384`/`hmac-sha512` 若两端都支持）。TSIG 密钥与 RRL（Response Rate Limiting）共享密钥均不应写进可被未授权用户读取的配置文件：`named.conf` 常放在独立 `keys.conf` 并由权限 `0640`（root 与 named 组可读）限制，密钥值本身用 `<TSIG_SECRET_BASE64>` 占位。
- **RFC 2136 UPDATE（`https://www.rfc-editor.org/rfc/rfc2136.html`）**：更新报文 opcode 为 `UPDATE`（opcode 值 5），四个区段分别是：
  - Zone Section：指定更新的区域名与类型（`SOA`），一条更新消息只能操作一个 Zone Section。
  - Prerequisite Section（前提条件区）：四类的语义判断——`RRset exists (value independent)`（某名字+类型已存在，不看记录值）、`RRset exists (value dependent)`（前提指定的一组 RR 值与当前集合完全一致）、`RRset does not exist`（某名字+类型不存在）、`Name is in use`（名字存在任意类型 RR）、`Name is not in use`（名字不存在——共 5 类前提表达方式，前四类规则细分即 RFC 2136 §3.2 的五种条件组合）；前提不满足返回 RCODE `YXDOMAIN`/`NXDOMAIN`/`YXRRSET`/`NXRRSET` 等（YX = 应为“否”却存在，NX = 应为“是”却不存在）。
  - Update Section：执行增删 RR（增加 RR、删除指定 RR、删除指定 RRset、删除指定名字下所有 RR 四类操作）。
  - TSIG 认证（附加区）：用服务器认可的 `update-policy` 规则或 `allow-update` ACL 判定允许后，才执行更新并递增 SOA Serial（serial 更新触发 notify 与从控 IXFR/AXFR 同步）。
- **`allow-update` 与 `update-policy` 互斥且安全强度不同**：`allow-update { <IP_ACL>; };` 按源 IP 网段授权（UDP 源 IP 可被伪造，且不按名字粒度限制——只要能命中 ACL 就能改区域内大量记录）；`update-policy { ... };` 按 TSIG key 身份、操作主体（owner name）、记录类型细粒度授权（推荐生产使用）。BIND 同一 zone 同时配置两者会被 `named-checkconf` 拒绝。`update-policy local;` 用于本机自动 DDNS（使用本机 session key），仅适合受控单主机的本机地址注册场景，不适合跨主机开放写入。

### 2.1 BIND 9.20 动态更新与密钥配置拆解

```conf
# BIND 9.20 配置结构示意（依据 ISC BIND 9.20 ARM 语句语义编写；非逐字上游文件）
include "/etc/named/keys/tsig-ddns.key";   # 独立文件存放密钥，权限 0640 root:named，内容形如下面 key 块
key "ddns-test-key" {
    algorithm hmac-sha256;                 # 禁用 hmac-md5；生产优先 hmac-sha256 及以上
    secret "<TSIG_SECRET_BASE64>";         # base64 编码共享密钥；轮换后各端同时更新
};

zone "example-lab.internal" IN {
    type primary;                          # BIND 9.18+ 主用 primary/secondary 关键字（旧名 master/slave 仍兼容）
    file "/var/named/example-lab.internal.db";
    journal "/var/named/example-lab.internal.db.jnl";  # 动态更新先写日志文件（journal）再周期合并主区域文件

    # 按 key 身份 + 允许的名字 + 记录类型做最小化授权（禁止直接给 zone 全权更新）
    update-policy {
        grant ddns-test-key name host-a.example-lab.internal. A AAAA;
        # 通配范围子域写入示例（仅限按 FQDN 模板映射 DHCP 主机名场景，且需核对 wildcard 越权边界）：
        # grant ddns-test-key subdomain clients.example-lab.internal. A;
    };
    # allow-update { 192.0.2.0/24; };      # 与 update-policy 互斥；此处故意注释仅作反面对照说明

    allow-query { internal-nets; };        # 权威区域查询范围按 ACL 限定；公网权威服务器才放开 external any
    allow-transfer { key "xfr-secondary-key"; };  # 只允许持有指定 TSIG 密钥的 secondary 发起 AXFR/IXFR（见第 3 节）
    notify explicit;                       # 只向 also-notify 列表通知，避免向 zone NS 中非预期地址发送通知
    also-notify { 198.51.100.53; };
};
```

条件：示例仅用于隔离实验区域 `example-lab.internal`；`internal-nets` 是自定义 ACL 名，需在配置上方用 `acl internal-nets { <CLIENT_SUBNET>; };` 定义，否则 `named-checkconf` 报 ACL 未定义；`ddns-test-key` 若在 `update-policy` 中不带引号与 `key` 语句名字完全一致。
检测/噪声：动态更新开启后每次 `nsupdate` 都会在 `update` 日志类别留下记录并修改 `.jnl` 文件与 SOA Serial；若监控把 SOA Serial 变化视为文件篡改，应把合法 DDNS 周期更新与异常带外更新区分开（对比 TSIG 调用方 key name 与白名单名字）。

### 2.2 客户端动态更新工具（仅限授权测试区域）

`nsupdate -k <KEY_FILE> -v` 通过密钥文件签名发送 UPDATE（`-v` 强制走 TCP 而非 UDP，避免大更新 UDP 截断或源伪造面）；密钥文件格式为 `key "<NAME>" { algorithm hmac-sha256; secret "<BASE64>"; };`，与服务器同名 key 一致。

```bash
# 静态演示输入文件结构（不要对非授权域名执行；服务器地址仅限授权靶场 <DNS_SERVER_IP>）
cat > /tmp/update_<TEST_ID>.nsu <<'EOF'
server <DNS_SERVER_IP>
zone example-lab.internal
update add host-a.example-lab.internal. 300 A 192.0.2.50
show
send
EOF
# 只读核对配置（不执行更新）：
# named-checkconf -z /etc/named.conf
```

## 3. AXFR / IXFR 与区域传送 ACL

- **协议差异**：
  - AXFR（RFC 5936，`https://www.rfc-editor.org/rfc/rfc5936.html`）：全量区域传送，使用 TCP/53（目的端口 53，客户端源端口临时端口），响应可跨多条 DNS 消息分片；客户端按首条/末条 SOA 一致性（SOA 在首消息出现并在所有数据传输完成后再次出现同 serial SOA 收尾）判定传送完整，连接中途断开不能拿半截区域文件直接生效。AXFR 匿名开放会把整个内网区域的主机名、IP、服务器命名规范、内部网段一次性暴露给外部查询者。
  - IXFR（RFC 1995，`https://www.rfc-editor.org/rfc/rfc1995.html`）：增量区域传送，请求方在 `SOA` 的附加字段或请求中给出自己当前的旧 SOA Serial，服务器若保存了旧 serial 到最新 serial 之间的差异增量（`ixfr-from-differences` 或 .jnl 历史），只回传 `SOA(旧) -> 删除旧记录/添加新记录序列 -> ... -> SOA(新)` 差异序列；差异序列不可用、超出历史范围或序列回退时，服务器回退为单 SOA 起头的 AXFR 全量响应（IXFR 请求被以 AXFR 应答是正常协议行为，不是故障）。
  - SOA Serial 32 位序号比较遵循 RFC 1982 序列号算术（半区间模运算规则），不能按普通有符号整数比较跨 `2^31` 翻转的值；管理员手动改区域文件漏改 SOA serial 或把 serial 改小，会导致 secondary 一直不更新（`Serial unchanged` / 序号落后）。
- **默认 ACL 与版本差异**：
  - BIND 自 **9.18** 起 `allow-transfer` 的默认值从旧版的允许任意改为 `none`（BIND 9.20 继承此默认）；因此 BIND 9.20 默认不放任匿名 AXFR，但**旧版本升级继承的旧配置文件常显式写着 `allow-transfer { any; };` 或 `allow-transfer { none; };` 被误删改成 IP 白名单过宽**。显式配置 `allow-transfer { key <TSIG_XFR_KEY>; };`（TSIG 验证）比裸 IP ACL 更强，因为未加密 UDP/TCP 连接路由欺骗或同网段伪造源 IP 在 IP-only ACL 下防线更弱（AXFR 走 TCP 三次握手提高了源伪造门槛，但仍非身份认证）。
  - NSD 在 `zone:` 子句使用 `provide-xfr: <IP>[@port] <KEY_NAME>`（允许哪个 secondary IP 用哪把 TSIG 拉取；无密钥时写 `NOKEY`）与 `request-xfr: <IP>[@port] <KEY_NAME>`（本机作为 secondary 向哪个上游拉取、用什么密钥认证响应）配合；`allow-notify: <IP> <KEY_NAME>` 限定本从控只接受指定上游发来的 NOTIFY，`notify: <IP> <KEY_NAME>` 指定主控向哪个从控发通知。NSD 未配置 `provide-xfr` 的 zone 默认不允许外部传送（以 `nsd-checkconf` 和 `nsd.conf(5)` 核对）。
  - 主从同步传输本身**默认不加密**（TSIG 提供完整性与源/目的身份认证，不提供区域数据保密性）；跨区域公网传内网敏感 zone 时应通过 VPN/IPsec/SSH 隧道或专线保护传输机密性，并关注传输中的 AXFR 包泄露。Unbound 作为递归器不应配置对外 `allow-query` 任意访问，也不需要 `provide-xfr`（无此配置）。

```conf
# BIND 9.20 主从传送配置示意（仅字段核对，不直接应用到生产）
# 主控侧：
# acl secondaries { 198.51.100.53; };         # secondary 的固定出向源 IP（注意主控看到的目标连接源 IP 是否经过 NAT）
# zone "example-lab.internal" IN {
#     type primary;
#     file "example-lab.internal.db";
#     allow-transfer { key xfr-secondary-key; };   # 优先 TSIG 身份认证；也可叠加 IP ACL 做双因子限制
#     provide-ixfr yes;                          # 本机作为服务器提供 IXFR 增量响应（默认通常为 yes，按版本手册核对）
# };

# 从控侧 zone 块（request-ixfr 指定请求 IXFR；allow-update 不允许客户端直接改从控）：
zone "example-lab.internal" IN {
    type secondary;
    file "slaves/example-lab.internal.db";    # 由 named 写盘的从区域文件；检查文件目录属主是否为运行账号 named
    masters { 192.0.2.53 port 53 key xfr-secondary-key; };  # 指向主控 IP + 从控发起连接使用的 TSIG key（9.18+ 支持 masters 中带 key 写法；老语法 list of addresses 按 ARM 核对）
    request-ixfr yes;                          # 优先请求 IXFR，差异不可用时回退 AXFR
    allow-transfer { none; };                  # 本从控不再向下游转发 AXFR（除审批的级联从控外）
    allow-query { internal-nets; };
};
```

条件：配置示意中的语句名称与嵌套 key 写法按目标 BIND 9.20.x ARM 手册与 `named-checkconf` 校验确认（特别是 `masters`/`primaries` 列表内联 `key` 语法的版本支持）；`<MASTER_IP>` 用文档地址替换前先在实验环境验证配置语法通过。
检测/噪声：每次从控刷新（`refresh` 定时器到期）会向主控发 SOA 查询并可能发起 IXFR/AXFR TCP/53 连接；`allow-transfer` 只放行 TSIG 认证从控后，任何非持有密钥的 AXFR 尝试都会在服务器 `security` 日志留下 `zone transfer` 拒绝记录。

### 3.1 NSD 与 Unbound 边界配置拆解

```conf
# NSD nsd.conf 结构示意（按 NLnet Labs NSD 4.x nsd.conf(5) 手册核对；仅作字段讲解）
server:
    hide-version: yes                    # 隐藏 SOA/TXT version.bind 版本回显细节，降低版本指纹直接匹配（安全靠补丁而非隐藏）
    logfile: "<NSD_LOG_PATH>"
    # zonesdir、database、pidfile、control-enable 等按部署默认核对；远程 control 必须限制管理网与证书权限

key:
    name: "<NSD_TSIG_NAME>"
    algorithm: hmac-sha256
    secret: "<TSIG_SECRET_BASE64>"

zone:
    name: "example-lab.internal"
    zonefile: "<ZONE_FILE_PATH>"
    provide-xfr: <SECONDARY_IP> <NSD_TSIG_NAME>    # 允许指定 secondary 使用该 TSIG 拉取 AXFR/IXFR
    notify: <SECONDARY_IP> <NSD_TSIG_NAME>
    allow-notify: <PRIMARY_IP> <NSD_TSIG_NAME>     # 若本机作为 secondary，仅接受来自主控 IP+密钥的通知
```

```yaml
# Unbound unbound.conf（文本键值配置，非 JSON/YAML，扩展名为 .conf）结构示意
server:
    interface: <RESOLVER_LISTEN_IP>       # 仅绑定内网监听地址，不对公网任意地址开放递归
    port: 53
    access-control: <INTERNAL_SUBNET> allow   # 显式允许内网客户端；未列网段默认拒绝（Unbound 对非公网/未列访问默认 refuse）
    access-control: 0.0.0.0/0 refuse      # 显式兜底拒绝其余来源（与默认拒绝策略叠加，便于审计阅读）
    hide-identity: yes
    hide-version: yes
    qname-minimisation: yes               # 迭代查询只发送定位权威服务器所需的最小 QNAME 前缀（RFC 9156），减少向根/顶级域名泄露完整查询名
    harden-glue: yes                      # 仅信任与权威服务器委派同域（bailiwick 内）的 glue 地址记录，跨域非相关 glue 视为非法
    harden-dnssec-stripped: yes           # 若已签名区域响应中 DNSSEC RRSIG 被剥离/篡改导致验证失败则拒绝返回（防降级，不要与 DNS 运营商过滤冲突误配）
    val-permissive-mode: no               # 严禁 yes：yes 会在 DNSSEC 验证失败时仍然放行返回（相当于关闭 DNSSEC 拦截保护）
    auto-trust-anchor-file: "<UNBOUND_ROOT_KEY_PATH>"  # 根信任锚自动更新（RFC 5011）；需确保目录可写且与文件权限匹配
    private-address: 10.0.0.0/8           # 防 DNS rebinding：公网域名解析结果若落入私网地址段则剥离剔除
    private-address: 192.168.0.0/16
    private-domain: "<ALLOWED_INTRANET_DOMAIN>"  # 例外白名单：允许返回私网地址的内部域名后缀；未列名公网域不得返回私网 IP

forward-zone:
    name: "."                             # 通过受控内网/上游递归转发所有未缓存查询（适合无直接公网出口的网络）
    forward-addr: <UPSTREAM_DNS_IP>       # 上游可信解析器地址；如启用 TLS 上游加 forward-tls-upstream 与 #auth-name 认证名
    forward-first: no                     # 上游失败时不去公网根直接迭代，避免绕过统一出口策略（分场景取舍，内网隔离要求时设 no）
```

Unbound 语法说明：Unbound 配置文件采用 YAML 风格的冒号后空格键值缩进（`server:`、`forward-zone:` 顶层块，值含空格时用双引号），但它是专用键值格式而非通用 YAML 数据流，校验用 `unbound-checkconf <CONF_PATH>`（返回 0 表示语法/权限检查通过）。`val-permissive-mode: no` 和 `harden-dnssec-stripped: yes` 是防守侧 DNSSEC 拦截有效性的核心基线开关；`val-permissive-mode: yes` 常用于“兼容老旧 DNS 故障域”的临时逃生模式，审计上属于降级配置项。

## 4. 缓存投毒抵抗与 DNSSEC 验证链

- **缓存投毒的基本面**：递归解析器发出查询时等待匹配响应。攻击者若能在真实权威响应到达前猜中并伪造匹配应答，需要匹配五要素：目的 IP（递归器 IP）、源 IP（被查询的权威 IP）、目的 UDP 端口（递归器源端口）、16 位 `ID`（Query ID）以及问题区 QNAME（查询名）。源端口随机化（RFC 5452，`https://www.rfc-editor.org/rfc/rfc5452.html`）将原本 16 位 ID 的熵扩展到源端口（UDP 源端口 16 位，有效随机范围受 OS 临时端口范围限制，典型约 3 万多个端口）+ ID 联合空间，使单次盲注猜中概率大幅下降；0x20 大小写编码随机化（在查询域名大小写中编码随机位并要求回显一致）进一步增加熵。同时 bailiwick 规则要求解析器只把响应中属于当前查询相关权威域范围（zone of authority）内的 additional/glue 记录加入缓存，拒绝夹带的无关第三方域名的 `NS`/`A` 记录（如查询 `example-a.test` 的 NS 响应里夹带 `example-b.test` 的 IP）。
- **出站源端口基线检查**：若递归器配置了 `query-source address <IP> port 53` 固定源端口（或防火墙/NAT 把临时源端口全部固定映射成同一个 53 端口），源端口随机化失效，盲注猜中空间退化回 16 位 `ID`（约 6.5 万次猜测量级），显著放大 Kaminsky 类缓存投毒风险。防火墙 NAT 对 UDP 出站连接的源端口保留行为需用只读连接跟踪/会话日志核对，或在出口 NAT 侧配置保留随机源端口映射策略。
- **DNSSEC 验证链（从根信任锚逐层向下）**：
  1. 信任锚（Trust Anchor）：递归验证器本地配置根区 DNSKEY 公钥（或 DS 公钥哈希）作为最高信任起点（如 BIND `trust-anchors` 语句、Unbound `auto-trust-anchor-file`）。若根锚被替换为攻击者生成的根密钥（本地配置被篡改），整条链的信任根就被换掉，因此根锚文件哈希/指纹监控本身是最高优先级基线。
  2. DNSKEY 与分离密钥签名：区密钥分 KSK（Key Signing Key，用于签署 DNSKEY RRset 或 rollover 顶层密钥）与 ZSK（Zone Signing Key，日常签署区域内普通 RRset）；`DNSKEY` RRset 本身由 ZSK/KSK 签名（`RRSIG` 覆盖 `DNSKEY` 类型记录）。RRSIG 记录含被签 RRset 类型、签名算法号、标签数（labels）、原始 TTL、签名过期时间（Expiration）、签名 inception 时间、签名者 key tag（Key Tag）与 Signer's Name（签名者域名）——检查 RRSIG 过期时间字段可发现时钟错位或签名续期故障。
  3. DS 委派链接：父区通过 `DS`（Delegation Signer）记录绑定子区 KSK 的哈希摘要（DS digest type 如 SHA-256 = 2），父区 ZSK 对 `DS` RRset 签名生成 RRSIG；验证器从根 DS（或根直接 DNSKEY 信任锚）→ `.top` DS → 子域 DS/DNSKEY 逐级验证签名链。
  4. 否认存在证明（NSEC / NSEC3）：查询不存在的记录时，权威返回覆盖该名字的 NSEC/NSEC3 记录及其 RRSIG，证明“区间内不存在该名/类型”而非简单返回 NXDOMAIN 无签名。
  5. AD 与 CD 位（最容易误判的字段）：
     - `CD`（Checking Disabled，查询头标志位）：客户端设为 `1` 表示“我不让递归器替我做拦截判断（把未验证/验证失败的数据也返回给我）”；设为 `0` 表示要求解析器在验证失败（BOGUS）时返回 `SERVFAIL`。
     - `AD`（Authentic Data，响应头标志位）：递归器在**验证通过且查询未设 CD=1（或按配置）**时才置 `AD=1`；注意客户端未设 `CD` 且拿到 `AD=1` 只代表**递归器声称已验证**，客户端信任的是递归器本身——对直接收到未加密 DNS 响应就盲信 `AD` 位的应用层客户端存在中间人篡改风险（RFC 6840 对 AD 位使用有专门澄清，`https://www.rfc-editor.org/rfc/rfc6840.html`）；高安全要求客户端应自行验证（如 `delv`）或通过加密通道连接可信解析器（DoT/DoH）且启用安全传输。
  6. 验证器排障对照：`dig +dnssec` 不加 `+cd` 返回 `SERVFAIL`（状态 status: SERVFAIL），加 `+cd` 后返回 `NOERROR`/`NXDOMAIN` 正常记录，强烈指向 DNSSEC 验证失败（签名过期、DS/DNSKEY 不匹配、父区 DS 未同步轮换、或上游链路剥离 RRSIG 触发 `harden-dnssec-stripped`）；两次查询都返回 `NXDOMAIN` 才是正常域名不存在。

## 5. 只读配置与解析核对命令

以下命令只读本地配置、守护进程状态或向已授权 `<RESOLVER_IP>` 发标准 DNS 查询，不修改区域文件、不清缓存（不执行 `rndc flush`/`unbound-control flush*`）、不 reload 服务。其中 `dig @<NS_IP> <ZONE> AXFR` 仅在授权实验主控或测试窗口向指定授权服务器测试区域传送 ACL 时使用（它属于验证 ACL 是否生效的必要只读读取动作，但会读取整区数据，生产公网非授权测试禁用）。

```bash
# 1. BIND 配置静态检查（-z 同时检查 zone 文件加载与语法；不启动 named、不写区域文件）
sudo named-checkconf -z /etc/named.conf 2>&1 | tail -60
sudo named-checkconf -p /etc/named.conf 2>/dev/null | grep -E 'allow-recursion|allow-query|allow-transfer|allow-update|update-policy|dnssec-validation|trust-anchors|managed-keys|listen-on|query-source' | head -60

# 2. 本机 BIND 运行与区域同步状态（只读 rndc 查询）
sudo rndc status 2>&1 | head -40
sudo rndc zonestatus <ZONE> 2>&1 | head -40      # 查 serial、next notify/refresh 时间、最近 incoming serial 更新情况

# 3. NSD / Unbound 配置语法检查（只读校验文件，不启动进程）
sudo nsd-checkconf <NSD_CONF_PATH> 2>&1
sudo unbound-checkconf <UNBOUND_CONF_PATH> 2>&1

# 4. NSD 运行与区域状态只读查询（需本机已配置 nsd-control 证书与权限）
sudo nsd-control status 2>&1
sudo nsd-control zonestatus <ZONE> 2>&1 | head -40

# 5. Unbound 运行状态与只读统计查询（不 reset 统计计数器）
sudo unbound-control status 2>&1
sudo unbound-control stats_noreset 2>&1 | grep -E 'total.num.queries|total.num.cachehits|total.num.cachemiss|total.num.prefetches|total.num.recursion|answer.rcodes|total.num.queries.timedout' | head -40

# 6. DNSSEC 验证链对照查询（关键诊断组合：不加 +cd 与加 +cd 对比 AD/SERVFAIL）
dig @<RESOLVER_IP> <DOMAIN> A +dnssec +noall +comments +answer +authority
dig @<RESOLVER_IP> <DOMAIN> A +dnssec +cd +noall +comments +answer   # CD=1：绕过解析器拦截；若上次 SERVFAIL 本次 NOERROR，说明是验证失败而非记录不存在
dig @<RESOLVER_IP> <DOMAIN> DNSKEY +dnssec +noall +answer
dig @<RESOLVER_IP> <DOMAIN> DS +dnssec +noall +answer
dig @<RESOLVER_IP> <DOMAIN> A +trace +dnssec 2>&1 | tail -40         # 从根开始跟踪委派链（会向根/顶级/权威服务器发只读查询，需授权出口）

# 7. 独立验证客户端 delv（若安装了 BIND dnssec-tools/delv，直接从根锚开始自行验证而非盲信递归器 AD 位）
delv -a <TRUST_ANCHOR_FILE> @<RESOLVER_IP> <DOMAIN> A 2>&1 | tail -40

# 8. 服务器进程监听与配置文件权限（核对 named/unbound 非 root 运行、TSIG 密钥文件权限不为全局可读）
ps -eo pid,user,comm,args | grep -E 'named|nsd|unbound' | grep -v grep
ss -tulnp 2>/dev/null | grep -E ':(53)\b'
stat -c '%a %U:%G %n' /etc/named.conf /etc/named/*.key /var/named/slaves/*.jnl 2>/dev/null
```

参数就地说明：
- `named-checkconf -z` 会加载并检查 zone 文件语义，`-p` 打印规范化后的完整配置（解析 include 后的真实生效值，注意脱敏打印结果中若有内联 `secret` 不要直接贴到工单，用管道过滤掉 `secret` 行）。
- `dig` 的 `+noall +comments +answer +authority` 只输出响应头（含 `status:` 与 `flags:`）和答案/授权段，屏蔽冗长附加段；`+cd` 只改变本次查询头的 CD 标志，**不修改服务器配置**；`+trace` 会绕过本地递归器从根服务器逐级发起只读迭代查询，应在允许访问根/顶级 DNS 的环境中使用。
- `unbound-control stats_noreset` 与 `stats` 的区别：`stats` 读完会把累计计数器清零，`stats_noreset` 不清零（用于监控轮询时不会破坏其他运维人员的统计基线）——**监控脚本只应用 `stats_noreset`**。

## 6. 预期输出或字段样例

以下为合成输出（文档网段、合成域名 `example-lab.internal` / `example.com`、合成 RRSIG 日期）：

1. **`dig` 正常 DNSSEC 验证通过**：
   ```text
   ;; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 48213
   ;; flags: qr rd ra ad; QUERY: 1, ANSWER: 2, AUTHORITY: 0, ADDITIONAL: 1
   ;; ANSWER SECTION:
   example.com.   300   IN   A      192.0.2.20
   example.com.   300   IN   RRSIG  A 13 2 300 20270101000000 20261201000000 <KEY_TAG> example.com. <SIG_BASE64>
   ```
   判读：`status: NOERROR` + `flags` 含 `ad`（AD 位为 1）表示该递归器完成了签名链验证。`flags` 无 `ad` 可能原因：未配信任锚/未开启 `dnssec-validation`（或 Unbound 未配置 `auto-trust-anchor-file`）、该域名本身未签名（没有 `RRSIG` 记录）、或者查询带了 `+cd`。
2. **签名损坏/过期与 CD 对照**：不加 `+cd` 输出 `status: SERVFAIL, flags: qr rd ra`（`ad` 位为 0，`ANSWER: 0`）；加 `+cd` 输出 `status: NOERROR` 并返回 `A` 与 `RRSIG`，且 `RRSIG` 的过期时间字段早于当前 UTC 时间（例如 `20261201000000` 早于本机时间），判定为签名过期（先核对解析器时钟与区域签名续期任务，再判断是否为篡改剥离）。
3. **`named-checkconf -z` 正常输出**：无报错且退出码 `0`，末尾可能列出加载测试的区域名与 serial（`zone <ZONE>/IN: loaded serial <SERIAL>`）；配置语法错误会打印文件行号与错误（如 `missing ';'`、`unknown option`、`update-policy` 与 `allow-update` 不能同时出现），退出码非 `0`。
4. **配置权限样例**：`-rw-r----- root named`（权限码 `0640`）；若 TSIG 密钥文件显示 `-rw-r--r--`（`0644`）说明任何本机用户都能读取密钥——这是配置基线违规。

## 7. 失败或空结果判据

| 现象 | 含义与原因 | 下一步只读动作 |
| --- | --- | --- |
| `dig +dnssec` 查不到 `RRSIG` 且 `status: NOERROR`、`flags` 无 `ad` | 目标域未部署 DNSSEC 签名（合法未签名域），或本机/上游配置了关闭 DNSSEC 验证（`dnssec-validation no` / Unbound `val-permissive-mode: yes` 或非验证 forwarder 行为差异） | 先用 `dig DS` 与 `dig DNSKEY` 确认该区域是否真已签名；对预期已签名域查 `unbound-checkconf`/named.conf 中验证开关与信任锚 |
| `nsupdate` 返回 `update failed: REFUSED` | 服务器 zone ACL（`update-policy` / `allow-update`）未允许客户端 key 或源地址 | 检查 `named` `update` 类别日志中的 `denied` 原因（是 TSIG key 不匹配还是规则拒绝名字/类型） |
| `nsupdate` 返回 `update failed: SERVFAIL` 或 `NOTIMP`/`FORMERR` | 可能 journal 文件不可写、zone 文件权限/属主错误、动态更新区配置不支持（如 static-stub 或特殊后端），或 TSIG Fudge 超时报错 `BADTIME`（在附加 TSIG 错误字段显示 BADTIME，而非普通 RCODE） | 看 named `update`/`security` 日志与 `journal` 目录属主；若 BADTIME 立即查 NTP 时钟同步 |
| AXFR 返回 `Transfer failed` 或连接被重置 | 主控 `allow-transfer` 拒绝（未带正确 TSIG key）、TCP/53 被防火墙阻断、或请求的不是权威服务器（递归服务器对非本机权威 zone 通常拒绝 AXFR） | 区分“ACL 拒绝”（DNS 响应/日志明确拒绝）与“TCP 53 不通”（连接超时）；核对 `named-checkconf` 中 `allow-transfer` 生效值 |
| IXFR 结果收到 AXFR 全量内容 | 从控 serial 太旧或主控未保留差异增量/未启用差异支持，服务器按 RFC 1995 回退全量 AXFR | 查主控 `ixfr`/`journal` 保留配置与从控 serial 差距；正常机制而非故障 |
| `rndc zonestatus` 无权限或 connection refused | 本机控制通道 `controls` 密钥或回环地址配置不匹配；或未运行 | 先用 `named-checkconf -p` 查 `controls` 与 `rndc` key 配置位置；不擅自生成新 rndc key 覆盖生产文件 |

## 8. 对应事件与日志字段、检测观测与规则方向

### 8.1 日志与事件字段

DNS 服务日志路径占位符：`<BIND_LOG_PATH>`（BIND `logging` channel file 路径）、`<NSD_LOG_PATH>`、`<UNBOUND_LOG_PATH>`；systemd 日志通过 `journalctl -u named`（部分发行版 unit 为 `named.service`，RHEL 为 `named-chroot.service` 变体，按实际核对）、`journalctl -u nsd`、`journalctl -u unbound` 检索。DNS 服务本身不产生 Windows `<EVENT_ID>` 数字 ID（`<EVENT_ID>` 在本节映射到 DNS RCODE、日志类别 category 或 syslog 标签）；网络侧 Suricata/Zeek 事件 ID 见下表。

| 数据源 / 类别 | 关键字段与文本标记 | 检测规则方向 | 误报与调优 |
| --- | --- | --- | --- |
| BIND `update` 日志类别（`<BIND_LOG_PATH>`） | 时间、客户端 IP `client_ip`、区域 `zone`、view 名、动作文本（`update ... add`/`delete`/`denied`）、`key` 名（启用 TSIG 日志后可见） | ① 非授权 IP 或非批准 key name 出现动态更新；② 非工作时间窗口大量 `update` 或某 `key` 短时间对大量不同主机名写入（批量注册异常主机名）；③ 反复 `update denied`（同一源每分钟 `> N` 次）——可能配置错 key 或持续尝试篡改区域 | 内网 DHCP 服务器以固定 key 周期性为客户端注册 A/AAAA 是正常 DDNS 主来源，**把 DHCP/DHCPv6 服务器地址与专用 TSIG key 作为合法基线**，只告警非 DDNS 来源更新 |
| BIND `security` 日志类别 | `zone transfer` / `transfer of ... denied`、`refused`、`query (cache) ... denied`、`bad key` / `BADSIG` / `BADTIME` TSIG 错误 | ① 来自非 secondary IP 的 AXFR 尝试或 `transfer denied` 增长（区域信息搜集探测）；② TSIG `BADSIG`/`BADKEY` 突增（密钥配错或外部伪造）；③ 递归查询被 ACL `denied` 大量出现（开放扫描探测或暴露面探测） | 主从链路断网恢复时短暂重试与源端口不一致的告警需核对 NAT；权威服务器收到本不权威的递归 RD=1 查询返回 REFUSED 属正常防护 |
| BIND `xfer-in` / `xfer-out` 类别 | 区域名、对端 IP、传输类型（AXFR/IXFR）、传输字节数/持续时间、成功或失败状态 | ① 配置/基线外服务器之间发生 AXFR 成功完成（未审批的区域复制到陌生主机）；② 单 zone 在短窗口内被频繁全量 AXFR 多次（正常 IXFR 足够，全量频繁拉取多见于配置异常或批量导出） | 从控首次上线或大 serial 跳变回退 AXFR 是正常全量同步 |
| NSD 日志与 `xfrd` 同步状态 | `nsd` 进程日志中的 `zone ... serial`、`AXFR`/`IXFR` 接收、`notify`、`denied` 记录，`nsd-control zonestatus` 的 `state`/`last-notified`/`serial` | ① 主控端 `notify` 发送了非预期 IP；② 从控 `request-xfr` 长期失败或 serial 长时间不追平主控；③ 非 `allow-notify` 来源的 NOTIFY 被拒绝日志突增 | 区域管理员手动修改区域文件但忘记递增 SOA serial，导致从控 serial 不动（最常见运维人为原因） |
| Unbound 日志（verbosity 影响详细程度，默认 `verbosity: 1` 只记概要，调试 `verbosity` 不宜在生产长期开高） | `info`/`error`/`warning`、域名、解析失败原因（如 `SERVFAIL`、DNSSEC 验证失败 `validation failure <domain>`、超时 `failed to query ...`） | ① 单个域名或少量域名持续大量 DNSSEC `validation failure`（签名过期或链配置错误导致业务解析中断，或服务端遭遇 DNSSEC 验证放大/攻击试探）；② 缓存命中率 `total.num.cachehits / total.num.queries` 骤降（大量随机子域查询穿透缓存——**随机子域 DNS 隧道/域名生成算法 DGA 候选信号**，结合 QNAME 长度和唯一性占比判断） | 内部客户端刚清缓存或冷启动后缓存命中率短暂下降；Windows 域名后缀发现产生的少量 `<随机>.<内部域>` NXDOMAIN 查询属常见终端行为，不宜仅凭 NXDOMAIN 率定性隧道 |
| Zeek `dns.log` / Suricata EVE `dns`（网络传感器旁路，库内相关映射见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)） | Zeek `id.orig_h`/`id.resp_h`、`qname`、`qtype_name`、`rcode_name`、`answers`、`TTL`；Suricata `event_type=dns`、`dns.type`、`dns.id`、`dns.rrname`、`dns.rrtype`、`dns.rcode`、`tx_id` | ① 非授权服务器 IP 向客户端发送 DNS 响应（旁路观测到 `id.resp_h` 不在批准 DNS 解析器 IP 集合内——**投毒/流氓解析器响应候选信号**，用传感器双向流量确认响应是否匹配了内网查询）；② 内网主机向非批准外网 IP 直接发 DNS 查询（绕过企业递归解析器，使 DNS 安全策略失效）；③ 对内部权威服务器 TCP/53 上非 secondary 来源的异常 AXFR 会话或大量短查询尝试 | 多租户环境或合法 DoH/公共 DNS 直连豁免清单；旁路镜像若只镜像单向流量会看不到请求从而误判响应无对应请求，先看采集点覆盖 |

### 8.2 配置基线检查汇总

| 配置项 | 安全基线期望 | 偏离风险 |
| --- | --- | --- |
| 递归与权威角色分离 | 公网权威服务器 `recursion no;`（BIND）/ 无公网递归 ACL；内网递归器只服务内网 `allow-recursion`/`access-control` | 开放递归放大 DDoS 与缓存面暴露 |
| `allow-transfer` | 仅明确 secondary 源 IP + TSIG key（BIND 9.20 默认 `none` 不得放宽为 `any`） | 内网区域全量主机名/IP 泄露 |
| `update-policy` | TSIG `hmac-sha256` key + 按 owner name/type 最小 grant；禁用 IP-only `allow-update`（如必须 IP ACL 至少限定严格来源子网） | 任意篡改内部解析记录（域名劫持/指向攻击者 IP） |
| TSIG 密钥文件权限 | `0640`（root 与 named 组）或等效严格 ACL；密钥不写进工单/聊天/代码仓库 | 任何本机低权用户窃取密钥并伪造更新/传送签名 |
| DNSSEC 验证开启与严格模式 | BIND `dnssec-validation auto`（或 `yes`）且信任锚受保护；Unbound `val-permissive-mode: no`、`auto-trust-anchor-file` 正常更新 | DNSSEC 形同虚设，`SERVFAIL` 被静默降级放行伪造应答 |
| Unbound 防 DNS Rebinding | `private-address` 覆盖内网私网段 + 仅受控内部后缀放 `private-domain` | 外部恶意域名解析成内网 `192.168.x.x` 绕过浏览器同源边界访问内网服务 |
| 出站源端口随机化 | 未强制固定 `query-source ... port 53`；出口 NAT 不把所有递归查询源端口压成单端口 | 源端口熵丢失，缓存投毒成功概率大增 |
| 时钟同步 | BIND/NSD/Unbound 主机 NTP/NTS 同步正常（偏差远小于 TSIG Fudge 默认 300 秒窗口） | TSIG 报 `BADTIME`、RRSIG 时间窗误判过期 |

## 来源与许可

- 来源：ISC BIND 9.20 Administrator Reference Manual（ARM），官方文档入口 https://bind9.readthedocs.io/en/stable/ （在线选择 `v9.20.x` 版本分支）与 ISC 官方站点 https://www.isc.org/bind/ ；本文第 1–5、8 节关于 `update-policy`/`allow-update`/`allow-transfer`/`provide-ixfr`/`request-ixfr`/`trust-anchors`/`dnssec-validation`/`named-checkconf`/`rndc zonestatus` 的描述为对照 ARM 语义的**自写转述**（非逐字原文引用，未本地归档 ARM HTML；版本差异如 BIND 9.18 起 `allow-transfer` 默认 `none`、9.18+ `primary`/`secondary` 命名以目标安装版本对应分支的 ARM 核对）；取得时间 2026-12-24；许可：ISC BIND 软件本体为 MPL 2.0，ARM 文档版权归 ISC 并按 ISC 文档版权条款提供，本文不复制整段原文。
- 来源：NLnet Labs NSD 4.x 官方文档与 `nsd.conf(5)`（https://www.nlnetlabs.nl/projects/nsd/documentation/ 及 https://manpages.debian.org/ 或 NLnet Labs manpage 镜像核对），Unbound 1.x 官方文档与 `unbound.conf(5)`（https://unbound.docs.nlnetlabs.nl/ 与 https://nlnetlabs.nl/documentation/unbound/ ）；版本：NSD 4.x / Unbound 1.x 系列官方手册，具体参数名以现场 `man nsd.conf` / `man unbound.conf` 为准；许可：NSD/Unbound 软件为 BSD 3-Clause 风格开源许可，文档版权归 NLnet Labs，本文仅作语义转述与自写示意配置，未复制整篇手册；取得时间 2026-12-24。
- 来源：IETF RFC：RFC 2845（TSIG，https://www.rfc-editor.org/rfc/rfc2845.html ）、RFC 2136（Dynamic Updates in the Domain Name System，https://www.rfc-editor.org/rfc/rfc2136.html ）、RFC 5936（DNS Zone Transfer Protocol (AXFR)，https://www.rfc-editor.org/rfc/rfc5936.html ）、RFC 1995（Incremental Zone Transfer in DNS，https://www.rfc-editor.org/rfc/rfc1995.html ）、RFC 1982（Serial Number Arithmetic，https://www.rfc-editor.org/rfc/rfc1982.html ）、RFC 5452（Measures for Making DNS More Resilient against Forged Answers，https://www.rfc-editor.org/rfc/rfc5452.html ）、RFC 5011（Automated Updates of DNS Security (DNSSEC) Trust Anchors，https://www.rfc-editor.org/rfc/rfc5011.html ）、RFC 6840（Clarifications and Implementation Notes for DNS Security，https://www.rfc-editor.org/rfc/rfc6840.html ）、RFC 9156（DNS Query Name Minimisation to Authoritative Nameservers，https://www.rfc-editor.org/rfc/rfc9156.html ）。版本：RFC 正式版本；取得时间：2026-12-24；许可：IETF Trust 文档版权条款。
- 相邻库内材料：[DNS 动态更新检查](../命令卡/DNS动态更新检查.md)、[DNS 区域传送与子域枚举](../命令卡/DNS区域传送与子域枚举.md)、[DNSSEC 链与信任锚验证](../命令卡/DNSSEC链与信任锚验证.md)、[DNS 与证书检查卡](../../防守检查命令卡/DNS与证书.md)、[DNS 报文解析与 DNSSEC 校验边界](../../../参考资料/来源说明/红队与对抗/DNS报文解析与DNSSEC校验边界.md)、[IPv6 ND 与 RA 安全机制](IPv6_ND与RA安全机制.md)（同目录 IPv6 邻居发现侧机制）。本页自写文字、示意配置与检测映射许可 MIT。
- 适用条件：仅用于授权 DNS 服务器配置审计与解析边界验证；不在公网对非授权服务器发起 AXFR、`nsupdate` 或 `+trace` 探测，不在正文写入真实 TSIG 密钥。证据状态：`文档核对`。

## 证据状态

证据状态：文档核对
