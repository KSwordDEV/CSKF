# TLS 指纹与异常检测（B-NET-03）

从 Zeek `ssl.log`、Suricata EVE `tls` 事件与 TShark 提取 JA3/JA4、SNI、证书主题/颁发者/有效期与连接时长、流量体积特征，给出指纹匹配规则、判据、误报与调优。离线分析为主，主动探测需另行授权。

适用系统与版本：Zeek 6.x–7.x（含 JA3/JA4 扩展时字段可用）、Suricata 8.0.2（启用 `ja3-fingerprints`/`ja4`）、TShark 4.x、OpenSSL 3.x ｜ 权限与前提：TLS 日志或 PCAP 读取权限；`ja3`/`ja4` 字段需 Suricata/Zeek 启用对应功能，否则为空；主动 `openssl s_client` 需目标授权 ｜ 完整命令：`zeek-cut`、`jq`、`tshark`、`suricata -T/-r`、`openssl s_client` ｜ 预期输出或字段样例：`server_name`、`ja3`、`ja4`、`issuer`、`validation_status`、`tls.sni`、`tls.ja4`、`tls.not_after` ｜ 失败或空结果判据：`ja3`/`ja4` 为空先核对解析开关；SNI 缺失可能是 IP 直连或 TLS 1.3 ECH，不能直接判恶意 ｜ 对应事件与日志字段：Zeek `ssl.log`、Suricata `event_type=tls`、证书字段 `subject`/`issuerdn`/`fingerprint`/`not_before`/`not_after`；`<LOG_PATH>`、`<RULE_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Zeek、Suricata、Wireshark、OpenSSL 官方文档（2026-12-24 核对）＋项目自写规则 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Zeek 6.x–7.x 的 `ssl.log`；JA3/JA4 字段取决于加载的脚本包与版本，写卡时先核对 `head -2 <LOG_PATH>/ssl.log` 的 `#fields`。
- Suricata 8.0.2 EVE `tls` 事件与 `ja3.hash`、`ja3s.hash`、`ja4.hash` sticky buffer；需在 `suricata.yaml` 启用 JA3/JA4 指纹记录。
- TShark 4.x 与 OpenSSL 3.x；`openssl s_client` 属于主动探测，仅用于已授权目标，离线 PCAP 分析不触发该命令。

## 权限与前提

- 只读分析 `<LOG_PATH>` 或 `<PCAP_PATH>`；主动证书核对仅限授权目标与授权时间窗。
- 占位符：`<LOG_PATH>`、`<PCAP_PATH>`、`<OUT>`、`<RULE_PATH>`、`<TARGET_IP>`、`<PORT>`、`<SNI>`、`<JA4_HASH>`、`<EVENT_ID>`。

## 完整命令

```bash
# 1) 查看 ssl.log 实际字段头，确认 ja3/ja4/server_name/validation_status 是否存在。
head -2 <LOG_PATH>/ssl.log

# 2) 裁切 TLS 握手与证书字段（列名需按 #fields 调整）。
zeek-cut ts uid id.orig_h id.resp_h id.resp_p version cipher server_name \
    established validation_status issuer subject ja3 ja4 < <LOG_PATH>/ssl.log |
    grep -v '^#' > <LOG_PATH>/ssl_fields.tsv

# 3) Suricata EVE JSON 提取 TLS 指纹、SNI、证书有效期与证书指纹。
jq -r 'select(.event_type=="tls") |
       [.timestamp,.src_ip,.dest_ip,.dest_port,.tls.version,.tls.sni,.tls.ja3,.tls.ja3s,.tls.ja4,.tls.issuerdn,.tls.subject,.tls.not_before,.tls.not_after,.tls.fingerprint] | @tsv' <LOG_PATH>/eve.json |
    head -50

# 4) 按 JA4 与 SNI 统计出现频次，找出环境内罕见指纹或异常域名。
jq -r 'select(.event_type=="tls") | [.tls.ja4 // "-", .tls.sni // "<no-sni>"] | @tsv' <LOG_PATH>/eve.json |
    sort | uniq -c | sort -nr | head -40

# 5) TShark 提取 ClientHello 的 SNI 与版本（离线）。
tshark -r <PCAP_PATH> -Y "tls.handshake.type == 1" -T fields \
    -e ip.src -e tcp.dstport -e tls.handshake.extensions_server_name -e tls.handshake.version \
    -E header=y -E separator=tab > <LOG_PATH>/clienthello.tsv
```

Suricata 指纹匹配规则样例（写入 `<RULE_PATH>/tls_anomaly.rules`）：

```suricata
# 命中已登记的异常 JA4 指纹（占位符，按本单位情报/基线替换）。
alert tls $HOME_NET any -> any any (msg:"SUSPICIOUS TLS rare JA4 fingerprint"; ja4.hash; content:"<JA4_HASH>"; reference:url,<DOC_URL>; sid:9003001; rev:1;)

# 命中已知 JA3 指纹（需启用 ja3-fingerprints 配置）。
alert tls $HOME_NET any -> any any (msg:"SUSPICIOUS TLS JA3 fingerprint match"; ja3.hash; content:"<JA3_HASH>"; sid:9003002; rev:1;)
```

```bash
# 规则加载校验与离线复放。
suricata -T -S <RULE_PATH>/tls_anomaly.rules
suricata -r <PCAP_PATH> -l <OUT> -S <RULE_PATH>/tls_anomaly.rules
```

授权目标证书只读核对（主动探测，需授权）：

```bash
openssl s_client -connect <TARGET_IP>:<PORT> -servername <SNI> </dev/null 2>/dev/null |
    openssl x509 -noout -subject -issuer -dates -fingerprint -sha256
```

参数就地说明：`zeek-cut` 列名按 `ssl.log` 的 `#fields` 核对；`jq -r ... | @tsv` 中 `// "-"` 为缺失字段填占位符；`ja4.hash`/`ja3.hash` 是 Suricata 指纹 sticky buffer，需配置开启；`tshark -Y "tls.handshake.type == 1"` 只取 ClientHello；`openssl s_client -servername <SNI>` 用于 SNI 握手，`openssl x509 -noout` 只打印证书文本，不保存私钥或建立业务连接。

## 预期输出或字段样例

```text
<TS>  <UID>  <CLIENT_IP>  <CLIENT_PORT>  <SERVER_IP>  443  TLSv13  TLS_AES_256_GCM_SHA384  <SNI>  T  ok  CN=<ISSUER>  CN=<SUBJECT>  <JA3_HASH>  <JA4_HASH>
```

```text
<TS>  <CLIENT_IP>  <SERVER_IP>  443  TLSv1.3  <SNI>  <JA3_HASH>  <JA3S_HASH>  <JA4_HASH>  CN=<ISSUER>  CN=<SUBJECT>  <NOT_BEFORE>  <NOT_AFTER>  <SHA256_FINGERPRINT>
```

```text
  241  <JA4_HASH>  <SNI>
    1  <RARE_JA4_HASH>  <no-sni>
```

判读要点：
- JA3 基于 ClientHello 的 TLS 版本、密码套件、扩展、椭圆曲线与格式，JA4 在其基础上加入 SNI 与 ALPN 等并采用更稳定格式；同一客户端软件版本通常产生稳定指纹，罕见指纹与「指纹变化但声称同一客户端」值得核查。
- SNI 异常：无 SNI 但非 IP 直连、SNI 与证书 `subject`/SAN 不匹配、高熵或超长 SNI、与内部资产命名规范不符的域名；TLS 1.3 ECH 会隐藏 SNI，需结合证书与目的 IP 基线判断，不能单凭缺失告警。
- 证书异常：自签或私有 CA 出现在对外连接、`validation_status` 非 `ok`、证书有效期极短或已过期、同一证书指纹在多个不相关目的 IP 上复用、Subject 与业务域名无关。
- 连接特征：长时间低吞吐 TLS 连接、固定周期小包心跳、TLS 流字节比明显偏离同协议基线，可与 [流量基线](流量基线.md) 和心跳检测联动。

## 失败或空结果判据

- `ssl.log` 无 `ja3`/`ja4` 列 → Zeek 未加载指纹脚本包或版本较旧；按 `#fields` 核对并补齐扩展后再比对，不能把空值判为「无指纹客户端」。
- Suricata EVE `tls.ja4` 为 `null` → 未在 `suricata.yaml` 启用 `ja4` 或流量为 TLS 1.3 加密握手且解析器版本不支持；核对 `suricata --build-info` 与配置。
- `tshark -e tls.handshake.extensions_server_name` 全空 → ECH、IP 直连或字段名称版本差异；核对 Wireshark 版本并用 `tcp.port == 443` 抽样确认是否确实存在 ClientHello。
- `suricata -T` 报 `unknown sticky buffer "ja4.hash"` → 版本低于支持 JA4 的门槛，改用 `ja3.hash` 或升级解析配置；登记版本差异，不伪造命中。
- `openssl s_client` 报 `Connection timed out` / `verify error` → 目标不可达、端口不通或证书链不被信任；主动探测仅在授权环境重试，不绕过高风险告警。
- 规则零命中 → 指纹情报未更新或客户端使用合法常见指纹；指纹匹配需与 SNI/证书/时段/目的 IP 联合判断。

## 判据、误报与调优

- 判据：罕见 JA3/JA4（在本网段历史基线中出现次数极低）叠加 SNI 与证书不匹配、自签证书、无 SNI 或异常心跳周期，判定为高可疑；单独一条指纹命中只作线索。
- 误报：自定义编译的 curl/Python/Go 客户端、容器与 CI 流水线、监控探针、代理与负载均衡器改写 TLS 参数，都会产生与浏览器不同的合法指纹；TLS 1.3 ECH 造成 SNI 缺失属正常现象。
- 调优：先以 7–14 天 TLS 日志建立「JA4 → SNI 集合 → 目的网段」映射，对新增指纹做变更核对；情报指纹按过期时间与误报率维护，不把全量公开 JA3 黑名单直接上线；对加密 DNS 与 ECH 盲区以端点遥测与网络策略补充。

## 对应事件与日志字段

- Zeek `ssl.log`（`<LOG_PATH>`）：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`version`、`cipher`、`curve`、`server_name`、`resumed`、`next_protocol`、`established`、`cert_chain_fuids`、`client_cert_chain_fuids`、`subject`、`issuer`、`validation_status`、`ja3`、`ja3s`、`ja4`（按版本核对存在性）。
- Suricata EVE JSON（`<LOG_PATH>/eve.json`）：`event_type="tls"`、`timestamp`、`src_ip`、`dest_ip`、`dest_port`、`tls.version`、`tls.cipher`、`tls.sni`、`tls.ja3`、`tls.ja3s`、`tls.ja4`、`tls.subject`、`tls.issuerdn`、`tls.not_before`、`tls.not_after`、`tls.fingerprint`、`tls.cert_chain`、`alert.signature_id`。
- 主机侧关联：Windows 安全日志 `<EVENT_ID>` 4624、4688、5156，字段 `ApplicationName`、`SourceAddress`、`DestAddress`、`DestPort`；网络遥测无 Windows 事件编号，`<EVENT_ID>` 仅作主机侧关联占位符。

## 来源与许可

- 来源：Zeek Project，Zeek logging framework 与 `ssl.log` 文档 <https://docs.zeek.org/en/current/frameworks/logging.html>；Open Information Security Foundation，Suricata 8.0.2 TLS 与 JA3/JA4 规则关键字 <https://docs.suricata.io/en/suricata-8.0.2/rules/tls-keywords.html>；Wireshark Foundation，TShark 手册 <https://www.wireshark.org/docs/man-pages/tshark.html>；OpenSSL Project，`s_client(1)` <https://www.openssl.org/docs/man3.0/man1/openssl-s_client.html>。版本：Zeek 6.x–7.x、Suricata 8.0.2、TShark 4.x、OpenSSL 3.x；取得时间：2026-12-24；许可：Zeek/Suricata/Wireshark/OpenSSL 文档许可见各自仓库与库内登记（Suricata 文档单独许可待核对），仅作事实核对；本卡自写规则采用 MIT；适用条件：授权 TLS 日志与 PCAP 的离线分析，主动探测须另行授权。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[流量基线](流量基线.md)、[DNS异常](DNS异常.md)、[SMB检测](SMB检测.md)。

## 证据状态

证据状态：文档核对。字段名、指纹关键字与判据按官方文档核对，未在隔离靶场验证规则命中或采集真实 TLS 日志。
