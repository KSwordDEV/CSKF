# DNS 与证书记录

适用系统与版本：Linux/Unix 主机与 DNS 服务器（BIND 9.16–9.20、Unbound 1.13–1.22、Knot Resolver 5.x、dnsutils/bind-utils、ldns、OpenSSL 1.1.1/3.x、certbot 可选；`dig`、`delv`、`kdig`、`openssl`、`jq`） ｜ 权限与前提：查询记录与证书一般无需 root；读取 DNS 服务器配置/区域文件与私钥目录需 root 或 bind 组；只读检查，不更新区域、不签发/吊销证书、不改信任库 ｜ 完整命令：见下节，覆盖 DNS 记录、DNSSEC 验证、解析器配置、证书链/SAN/到期与本地证书清单 ｜ 预期输出或字段样例：`dig` 的 `ANSWER SECTION`/`flags`（`qr aa rd ra`、`ad`）、`DS`/`DNSKEY`/`RRSIG`、`delv` 的 `fully validated`、`openssl s_client` 的 `subject`/`issuer`/`notAfter`/`X509v3 Subject Alternative Name`、`openssl verify` 的 `OK` ｜ 失败或空结果判据：`dig` 返回 `status: NXDOMAIN` 表示记录不存在，`SERVFAIL` 可能为 DNSSEC 验证失败或上游故障，`REFUSED` 为查询被 ACL 拒绝；无 `ad` 标志可能是解析器未启用验证；`openssl s_client` 连接失败需区分网络、端口、SNI 与协议版本；`openssl verify` 返回非 0 表示链/有效期/用途错误 ｜ 对应事件与日志字段：BIND query log（`queries` 类别，`client @0x... <SOURCE_IP>#<PORT> (<DOMAIN>): query: <DOMAIN> IN A +E(0)K (…): <RESULT>`）、`journalctl -u named`/`unbound`、`systemd-resolved` journal；Zeek `dns.log`（`query`、`qtype_name`、`rcode_name`、`answers`、`TTL`、`AA`/`AD`）、`ssl.log`（`server_name`、`validation_status`、`cert_chain_fuids`、`last_alert`）；Suricata `eve.json` 的 `dns`/`tls` 事件；证书到期可结合监控告警与 CT 外部来源（需在线，非本卡默认） ｜ 来源与许可：BIND 9、Unbound、Knot Resolver、ISC/BIND ARM、OpenSSL、ldns 官方文档与 RFC（1034/1035、4033–4035、5155、5280、6962 等）；库内自写 MIT；取得 2026-12-24；仅用于授权域名与主机检查 ｜ 证据状态：文档核对

## 适用系统与版本

- `dig`/`delv`/`kdig` 分别来自 bind-utils/dnsutils、BIND（带 `-I`/内置验证）、Knot DNS utilities；`drill` 来自 ldns。不同发行版包名与版本不同，以 `dig -v`、`delv -v`/`kdig --version` 确认。
- BIND 9.16+、Unbound 1.13+ 支持 RFC 8914 Extended DNS Errors（EDE）与较完整的 DNSSEC 验证；旧版本对 `+dnssec`、`+cd`、DoH/DoT 支持有限。
- `openssl` 1.1.1 与 3.x 在 `s_client`/`x509` 输出格式与默认安全级别（TLS 1.2/1.3、默认密码套件）上不同；旧系统可能缺少 `-ext subjectAltName` 选项，可用 `-text` 后过滤。
- 区域文件校验工具 `named-checkzone`、`dnssec-verify` 需 BIND 工具包及对应区域文件读取权限。

## 权限与前提

- 公共递归查询只读、无副作用；向权威服务器发起查询需有授权，避免高频率查询触发限速。内部域名查询需确保从正确解析器/VPN 出口发起，否则可能因 split-horizon 得到不同结果。
- 读取区域文件、`/etc/named.conf`、`/etc/unbound/unbound.conf*`、私钥与证书目录需相应权限；不要打印私钥内容。
- 本卡只读：不执行 `rndc reload`、`certbot renew`、`update-ca-certificates`、DNS 更新、证书签发/吊销；`openssl s_client` 仅建立 TLS 握手并读取服务端证书，属于主动连接，需在授权范围内。
- 占位符 `<DOMAIN>`、`<DNS_SERVER>`、`<ZONE>`、`<ZONE_FILE>`、`<HOST>`、`<PORT>`、`<CERT_FILE>`、`<CA_BUNDLE>` 按现场替换；示例域名使用 `example.test`/`<DOMAIN>`。

## 完整命令

```bash
# 1) DNS 记录核对：A/AAAA/MX/NS/TXT/SOA/CAA 与 TTL；显式指定解析器避免本地缓存差异
dig @<DNS_SERVER> <DOMAIN> A +noall +answer +comments
dig @<DNS_SERVER> <DOMAIN> AAAA +noall +answer
dig @<DNS_SERVER> <DOMAIN> NS +noall +answer
dig @<DNS_SERVER> <DOMAIN> MX +noall +answer
dig @<DNS_SERVER> <DOMAIN> TXT +noall +answer
dig @<DNS_SERVER> <DOMAIN> SOA +noall +answer
dig @<DNS_SERVER> <DOMAIN> CAA +noall +answer
# CNAME 链追踪（NXDOMAIN/SERVFAIL 时查看 AUTHORITY/ADDITIONAL 段）
dig @<DNS_SERVER> <DOMAIN> A +trace 2>/dev/null | tail -40
# 反向解析（PTR）与通配符探测（示例）
dig @<DNS_SERVER> -x <TARGET_IP> +short
dig @<DNS_SERVER> <SUBDOMAIN_PLACEHOLDER>.<DOMAIN> A +noall +answer +comments

# 2) DNSSEC 核对：DS、DNSKEY、RRSIG，验证状态与 EDE
dig @<DNS_SERVER> <DOMAIN> DS +dnssec +noall +answer +comments
dig @<DNS_SERVER> <DOMAIN> DNSKEY +dnssec +noall +answer
dig @<DNS_SERVER> <DOMAIN> A +dnssec +noall +answer +comments | grep -E 'flags:|RRSIG|ad;|status:|EDE'
# 显式验证（不依赖本地解析器信任锚时用 delv +root=<TRUST_ANCHOR>）；--rtrace/--vtrace 可展开验证链
delv @<DNS_SERVER> <DOMAIN> A +rtrace 2>&1 | head -60
delv @<DNS_SERVER> <DOMAIN> A +vtrace 2>&1 | head -80
# kdig（Knot）等价查询与 DNSSEC 状态
command -v kdig >/dev/null && kdig @<DNS_SERVER> <DOMAIN> A +dnssec +short
# 区域文件静态校验（在 DNS 服务器上，只读读取区域文件）
named-checkzone <ZONE> <ZONE_FILE> 2>&1 | head -30
command -v dnssec-verify >/dev/null && dnssec-verify -o <ZONE> <ZONE_FILE> 2>&1 | head -40

# 3) 解析器与权威服务器配置检查（在 DNS 服务器/客户端上）
named-checkconf -z 2>&1 | head -40          # 只做配置/区域语法检查，不加载
grep -RInE '^\s*(dnssec-validation|dnssec-enable|allow-query|allow-recursion|allow-transfer|listen-on|querylog|directory|file)' /etc/named.conf /etc/named/*.conf 2>/dev/null | head -40
grep -RInE '^\s*(auto-trust-anchor-file|trust-anchor-file|root-hints|interface|access-control|verbosity|do-not-query-localhost)' /etc/unbound/ /etc/unbound/unbound.conf.d/ 2>/dev/null | head -40
unbound-checkconf 2>&1 | head -20
resolvectl status 2>/dev/null | head -40
cat /etc/resolv.conf

# 4) 服务端证书核对：取链、主题/颁发者、有效期、SAN、密钥与签名算法、是否到期
openssl s_client -connect <HOST>:<PORT> -servername <DOMAIN> -showcerts </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -serial -dates -ext subjectAltName
# 距到期剩余秒数（-checkend 返回 0 表示在指定秒数内仍有效；这里判断 30 天）
echo | openssl s_client -connect <HOST>:<PORT> -servername <DOMAIN> 2>/dev/null | openssl x509 -noout -checkend 2592000; echo "checkend30d rc=$?"
# 完整证书文本（核对基本约束、EKU、SCT、OCSP/CRL URL、公钥算法）
echo | openssl s_client -connect <HOST>:<PORT> -servername <DOMAIN> 2>/dev/null | openssl x509 -noout -text | sed -n '1,120p'
# 服务端协商协议与套件摘要（TLS 1.2/1.3 差异可见）
echo | openssl s_client -connect <HOST>:<PORT> -servername <DOMAIN> 2>/dev/null | grep -E 'Protocol|Cipher|Verify return code|Server Temp Key'
# 本地证书文件核对与链验证
openssl x509 -in <CERT_FILE> -noout -subject -issuer -dates -fingerprint -sha256 -ext subjectAltName
openssl verify -CAfile <CA_BUNDLE> <CERT_FILE>
# PEM 包中多个证书的摘要（CA bundle 或 fullchain）
openssl crl2pkcs7 -nocrl -certfile <PEM_FILE> | openssl pkcs7 -print_certs -noout
# 本机 TLS 服务证书到期巡检（示例：只查本地证书存储，不访问外部）
find /etc/ssl/certs /etc/pki/tls/certs /etc/letsencrypt/live -maxdepth 3 -type f \( -name '*.pem' -o -name '*.crt' \) 2>/dev/null | while read -r c; do end=$(openssl x509 -in "$c" -noout -enddate 2>/dev/null | cut -d= -f2); [ -n "$end" ] && echo "$c | $end"; done | head -50
# ACME/certbot 证书清单（如使用）
certbot certificates 2>/dev/null | grep -E 'Certificate Name|Domains|Expiry Date|Certificate Path' | head -40
```

## 预期输出或字段样例

- `dig` 头部行形如 `;; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: <ID>`，flags 形如 `;; flags: qr rd ra ad; QUERY: 1, ANSWER: 1, AUTHORITY: 0, ADDITIONAL: 1`；`ad` 表示验证数据已通过验证（依赖解析器启用验证）。
- 应答行形如 `<DOMAIN>. 300 IN A 192.0.2.10`、`<DOMAIN>. 300 IN TXT "v=spf1 -all"`；`+dnssec` 时伴随 `RRSIG A 13 2 300 ...`。`DS` 输出形如 `<DOMAIN>. 3600 IN DS 12345 13 2 <DIGEST>`；`DNSKEY` 输出含 `flags: 257/256`、`algorithm: 13`（ECDSAP256SHA256）或 `8`（RSASHA256）。
- `delv` 成功输出形如 `; fully validated`；失败输出含 `;; resolution failed: SERVFAIL` 或 `no valid signature found`、`signature has expired`、`DNSKEY ... missing` 等（具体文案随版本变化）。
- `named-checkconf -z` 无输出且 rc=0 表示语法通过；`named-checkzone` 输出形如 `zone <ZONE>/IN: loaded serial <SERIAL>` 与 `OK`。
- `openssl s_client` 摘要形如：
  `subject=CN = <DOMAIN>`、`issuer=C = US, O = <CA_NAME>, CN = <CA_CN>`、`notBefore=Jan  1 00:00:00 2026 GMT`、`notAfter=Apr  1 00:00:00 2026 GMT`；
  `X509v3 Subject Alternative Name: DNS:<DOMAIN>, DNS:www.<DOMAIN>, IP Address:192.0.2.10`；
  `Verify return code: 0 (ok)` 表示链验证通过（可能依赖客户端信任库，注意主机名核对由应用完成）。
- `openssl x509 -noout -checkend 2592000` 无输出并返回 rc=0 表示 30 天内仍有效；rc=1 表示即将到期或已过期。
- 典型异常：`status: SERVFAIL` 且 `dig +dnssec` 检查显示签名过期/密钥缺失；`AUTHORITY SECTION` 含 `SOA` 的 `minimum`/负缓存且无 NS 记录；`NS`/`MX` 指向不在资产台账的主机名；`CAA` 缺失且组织要求限制签发 CA；证书 `notAfter` 临近或已过期；SAN 不含实际访问的 `<DOMAIN>`（主机名不匹配）；链中缺少中间证书（`Verify return code: 21 (unable to verify the first certificate)` 或 `20`）；自签/未知 CA 出现在生产入口；私钥与证书不匹配（`openssl x509 -noout -pubkey` 与私钥公钥比对）。

## 失败或空结果判据

- `dig` 输出 `status: NXDOMAIN`：域名不存在或记录被删除；`NOERROR` 但 `ANSWER: 0` 可能只有 `AUTHORITY` 段（空非终结/通配符未命中）。
- `dig` 输出 `status: SERVFAIL`：上游不可达、循环依赖、DNSSEC 验证失败、RPZ/过滤策略或权威区配置错误；用 `+cd` 对比（`+cd` 跳过验证）与 `+trace` 或逐个查询权威服务器定位，不直接判定为劫持。
- `dig` 输出 `status: REFUSED`：解析器 ACL（`allow-query`/`allow-recursion`）拒绝来源，或查询了不允许递归的区域；确认 `<DNS_SERVER>` 与客户端来源网段。
- `dig` 超时 `connection timed out; no servers could be reached`：UDP/TCP 53 被防火墙阻断、DNS 服务器地址错误或服务未监听；在服务端 `ss -tulpn | grep :53` 核对。
- `delv` 返回 `resolution failed` 且提示 `no trust anchor`：本机未配置信任锚（`/etc/trusted-key.key` 或 `-a` 指定），需提供根信任锚或换用已启用验证的解析器查看 `ad` 位。
- `named-checkconf`/`named-checkzone` 报文件不存在或权限拒绝：配置/区域文件路径或运行用户权限不同；`named-checkconf -z` 会尝试加载区域，若遇动态更新区域可能报错，需结合 `-t`/`-p` 路径选项。
- `openssl s_client` 报 `connect: Connection refused`、`no peer certificate available`、`handshake failure`：端口/SNI/协议版本/密码套件不匹配或服务未启动；检查服务端监听与证书配置，必要时加 `-tls1_2` 或 `-tls1_3` 分类确认。
- `openssl s_client` 的 `Verify return code` 非 0：区分服务端证书链问题（缺少中间证书）与客户端信任库问题（内部 CA 未加入 `<CA_BUNDLE>`）；`openssl verify -CAfile ...` 可重复验证。注意 s_client 的 `Verify return code` 默认只验证链，不完成主机名校验，需另用 `-verify_hostname <DOMAIN>`。
- 本地证书巡检无输出：目录不存在或权限不足；`find ... 2>/dev/null` 会吞掉错误，需检查路径与权限后重跑。
- 查询空结果只表示本时点、本解析器视角无记录；需排除 split-horizon、CDN/地理调度、负缓存（TTL）与 DNSSEC 故障，必要时从多个授权服务器与不同解析器交叉验证。

## 对应事件与日志字段

- DNS 服务器日志：
  - BIND 9 query log（启用 `querylog` 或 `logging { category queries ... }` 后产生）：`/var/log/named/queries.log` 或配置路径（占位 `<LOG_PATH>`），行形如 `01-Jan-2026 00:00:00.000 client @0x... <SOURCE_IP>#<PORT> (<DOMAIN>): query: <DOMAIN> IN A +E(0)K (<LOCAL_IP>)`；相关类别 `queries`、`security`、`lame-servers`、`dnssec`、`resolver`；`security` 含 `denied`、`drop`、`bad cache`、ACL 拒绝。
  - `journalctl -u named`、`journalctl -u unbound`、`journalctl -u knot-resolver`（服务名因发行版不同）；Unbound 日志字段含 `info`、`notice`、`error`、`query <DOMAIN> <TYPE> IN`、`validation failure`。
  - `systemd-resolved`：`journalctl -u systemd-resolved`、`resolvectl monitor`（只读订阅查询事件，需权限）、`resolvectl statistics`。
- 流量传感器（只读日志，非本卡直接生成）：
  - Zeek `dns.log` 字段：`ts`、`uid`、`id.orig_h`/`id.orig_p`、`id.resp_h`/`id.resp_p`、`proto`、`trans_id`、`rtt`、`query`、`qclass_name`、`qtype_name`、`rcode_name`（`NOERROR`/`NXDOMAIN`/`SERVFAIL`/`REFUSED`）、`AA`、`TC`、`RD`、`RA`、`Z`、`answers`、`TTLs`、`rejected`；`ssl.log` 字段 `server_name`（SNI）、`issuer`、`subject`、`validation_status`（如 `ok`、`self signed certificate`、`unable to get local issuer certificate`）、`cert_chain_fuids`、`server_name`、`last_alert`、`ja3`/`ja3s`、`ja4`。
  - Suricata `eve.json`：`event_type":"dns"` 含 `dns.type`（`query`/`answer`）、`dns.id`、`dns.rrname`、`dns.rrtype`、`dns.rcode`、`dns.answers`（含 `rrname`、`rrtype`、`ttl`、`rdata`）；`event_type":"tls"` 含 `tls.sni`、`tls.subject`、`tls.issuerdn`、`tls.notbefore`、`tls.notafter`、`tls.serial`、`tls.fingerprint`、`tls.sni_matches_cert`（是否主机名匹配，随版本）、`tls.chain`。Suricata 规则可对 `dns.query`、`tls.sni`、`tls.cert_subject`、`tls.cert_fingerprint` 告警。
- 证书与 DNS 配置变更的检测：
  - 文件完整性/auditd 监视 `/etc/ssl/certs`、`/etc/pki/tls/certs`、`/etc/letsencrypt`、`/etc/named.conf`、区域文件目录（`-w <PATH> -p wa -k dns_cert`，只读核对现有规则）。
  - 证书到期：本地定时任务/监控脚本输出与告警记录；外部 CT 日志查询需联网，不在离线检查卡范围，文档核对时标注依赖。
- 关联要点：DNS 查询日志与 TLS 日志可发现 NXDOMAIN 异常、高熵子域（DGA/隧道）、异常 TXT 长度、新签发/自签证书、SNI 与证书 SAN 不一致；这类观测需流量传感器或 DNS 服务器日志，单机 `dig` 属于点时间查询，不能替代历史日志。

## 来源与许可

- 依据：RFC 1034/1035（DNS）、RFC 4033–4035/5155（DNSSEC）、RFC 5280（X.509 PKI）、RFC 6962（Certificate Transparency）、RFC 8659（CAA）、RFC 8914（EDE）；BIND 9 Administrator Reference Manual 与 `dig(1)`、`delv(1)`、`named-checkconf(8)`、`named-checkzone(8)`、`dnssec-verify(8)`（ISC，https://www.isc.org/bind/）；Unbound 文档（https://nlnetlabs.nl/projects/unbound/about/）、`unbound-checkconf(8)`；Knot DNS `kdig(1)`（https://www.knot-dns.cz/）；OpenSSL 文档与 `openssl-s_client(1)`、`openssl-x509(1)`、`openssl-verify(1)`（https://docs.openssl.org/）；Zeek 文档 `dns.log`/`ssl.log`（https://docs.zeek.org/）；Suricata `eve.json` 文档（https://docs.suricata.io/）。
- 版本：对照上述项目当前稳定版文档与手册页；BIND 9.16–9.20、Unbound 1.13–1.22、OpenSSL 1.1.1/3.x、Zeek 5.x–7.x、Suricata 6.x–7.x 的字段与输出差异以本机版本与文档为准。取得时间：2026-12-24。
- 许可：本卡为库内自写，采用 MIT；引用的官方文档、RFC 与手册页版权归各项目/IETF 所有，仅作事实核对，未复制原文。第三方材料遵守原许可，详见各项目发布页与 RFC 版权声明。
- 适用条件：仅用于本人管理或已取得授权的域名、DNS 服务器与服务证书检查；外部主动查询与 TLS 握手需在授权范围与时间窗内执行，原始查询输出不写入正式文档，不包含私钥、真实内部域名清单等敏感信息。

## 证据状态

文档核对。本卡未在靶场执行命令，未采集真实主机输出；所有命令、字段与判据依据上述工具手册和官方文档整理，上线前需在目标发行版、DNS 软件与 OpenSSL 版本上复核参数与输出差异。
