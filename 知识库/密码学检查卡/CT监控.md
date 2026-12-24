# 证书透明度监控（B-CRY-13）

适用系统与版本：curl 7.x/8.x、jq 1.6+、OpenSSL 1.1.1/3.x、dig（BIND 9.x）；目标为公信 CA 签发的公网域名证书，数据源为 CT（Certificate Transparency）日志与公开查询服务 crt.sh / Cert Spotter ｜ 权限与前提：只读查询公网 CT 接口（需出网权限）或离线分析已缓存 JSON `<CT_JSON_FILE>`；需持有授权域名清单 `<DOMAIN>` 与已批准证书台账 `<INVENTORY_FILE>` ｜ 完整命令：`curl -sS --max-time 30 'https://crt.sh/?q=%25.<DOMAIN>&output=json' -o <CT_JSON_FILE>` 与 `jq -r '.[] | [.entry_timestamp,.name_value,.issuer_name,.not_before,.not_after] | @tsv' <CT_JSON_FILE> | sort -u` ｜ 预期输出或字段样例：`2026-12-01T... <SUBDOMAIN>.<DOMAIN> <ISSUER> <NOT_BEFORE> <NOT_AFTER>`；DNS `CAA 0 issue "letsencrypt.org"` ｜ 失败或空结果判据：crt.sh 502/超时或限流需重试并改用 Cert Spotter 交叉核验；空结果可能是通配符查询未覆盖 apex、私有 CA 证书不进入公网 CT 或新证书尚在日志发布延迟内 ｜ 对应事件与日志字段：CT 条目 `entry_timestamp`、`name_value`、`issuer_name`、`not_before`、`not_after`、`serial_number`，RFC 6962 SCT 的 `version`/`log_id`/`timestamp`；告警平台 `<EVENT_ID>` 与日志路径 `<LOG_PATH>` 写卡时核对 ｜ 来源与许可：RFC 6962、RFC 9162（IETF Trust）、crt.sh 公开查询服务、Cert Spotter API（SSLMate）、OWASP Subdomain Takeover Prevention Cheat Sheet（CC BY-SA 4.0）｜ 证据状态：文档核对

域名覆盖与滥用场景见库内原文 [子域名接管预防](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Subdomain_Takeover_Prevention_Cheat_Sheet.md) 与 [HTTP 严格传输安全](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/HTTP_Strict_Transport_Security_Cheat_Sheet.md)。

## 适用系统与版本

- CT 强制要求（RFC 6962 / CA/Browser Forum Baseline Requirements）适用于公信 CA 向公网域名签发的 TLS 证书；内部私有 CA 或自签证书不进入公网 CT 日志，需另用企业 CA 签发台账核对。
- 查询侧使用 curl + jq 处理 crt.sh JSON 与 Cert Spotter JSON；上机解析证书使用 OpenSSL 3.x，CAA 检查使用 BIND dig 9.x。API 字段与速率限制随服务变更，写卡时核对其帮助或文档。
- 监控目标包括：已授权域名及其子域上出现的未批准证书、签发机构异常、SAN 中包含未登记主机名、证书有效期与台账不一致、已下线子域仍被签发（常伴随子域接管或误签发）。

## 权限与前提

- 出网访问 `crt.sh`、`api.certspotter.com` 与 DNS CAA 查询；离线环境用已缓存的 `<CT_JSON_FILE>` 执行 jq 比对，不把真实业务证书清单写进正式卡。
- 维护 `<INVENTORY_FILE>`：每行一个已批准名称（或 JSON 数组），格式与 jq 输出保持一致，示例值仅使用文档域名 `example.com`。
- CT 数据是公开可枚举的：查询结果会暴露子域名称，查询与存储需遵守内部数据分级要求，原始结果留在本地工作目录。
- 公网 CT 查询仅用于自有或已授权域名，不对第三方域名批量枚举。

## 完整命令

### 1. 拉取 CT 记录并去重展开名称

```bash
# %25.<DOMAIN> 为 URL 编码的 %.<DOMAIN>，匹配该域下的子域 SAN；apex 需另查 q=<DOMAIN>
curl -sS --max-time 30 'https://crt.sh/?q=%25.<DOMAIN>&output=json' -o <CT_JSON_FILE>
curl -sS --max-time 30 'https://crt.sh/?q=<DOMAIN>&output=json' -o <CT_APEX_JSON_FILE>

# name_value 可能为多行 SAN，用 @tsv 展开并按 6 列去重排序
jq -r '.[] | [.entry_timestamp,.name_value,.issuer_name,.not_before,.not_after,.id] | @tsv' \
  <CT_JSON_FILE> <CT_APEX_JSON_FILE> | tr ',' '\n' | sed 's/^[[:space:]]*//' | sort -u > <CT_NAMES_TODAY>
head -n 20 <CT_NAMES_TODAY>
```

参数就地说明：`--max-time 30` 防止查询服务卡住；`-o` 写缓存文件便于离线复算；`@tsv` 输出制表符分隔字段；`tr ',' '\n'` 拆开 crt.sh 中逗号连接的多 SAN（若名称内含空格换行，以 jq `split(",")` 处理更稳）。

### 2. 与已批准域名台账对账（未授权证书发现）

```bash
# <INVENTORY_FILE> 为已批准 FQDN 清单，每行一个名称；comm -13 输出「CT 有、台账无」的新增名称
sort -u <INVENTORY_FILE> > <INVENTORY_SORTED>
comm -13 <INVENTORY_SORTED> <CT_NAMES_TODAY> > <UNKNOWN_NAMES>
wc -l <UNKNOWN_NAMES>
cat <UNKNOWN_NAMES>
```

### 3. Cert Spotter 交叉核验与 CAA 约束检查

```bash
# Cert Spotter 公开接口按 include_subdomains=true 返回签发记录，部分场景需 API Key（按服务文档核对）
curl -sS --max-time 30 \
  'https://api.certspotter.com/v1/issuances?domain=<DOMAIN>&include_subdomains=true&expand=dns_names' \
  -o <CERTSPOTTER_JSON>
jq -r '.[] | [.tbs_sha256,.issuer.name,.not_before,.not_after,(.dns_names | join(","))] | @tsv' <CERTSPOTTER_JSON> | sort -u

# 检查证书颁发机构授权（CAA）：仅显示 DNS 应答，不修改解析
dig +short CAA <DOMAIN>
dig +short CAA <SUBDOMAIN>.<DOMAIN>
```

### 4. 在线证书 SAN 与本地证书核对

```bash
# -servername 传 SNI，-showcerts 输出链；x509 -noout -ext 读取 SAN 而不打印私钥或原始 DER
echo | openssl s_client -connect <DOMAIN>:443 -servername <DOMAIN> -showcerts 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName

# 离线核对已有证书文件
openssl x509 -in <CERT_FILE> -noout -subject -issuer -dates -ext subjectAltName
```

### 5. 每日差异巡检（只读比对，输出待人工研判）

```bash
# 将 CT_NAMES_TODAY 作为当日快照，与前一日快照比较；差异写入 <DIFF_FILE> 供告警平台消费
cp <CT_NAMES_YESTERDAY> <CT_NAMES_PREV>
comm -13 <CT_NAMES_PREV> <CT_NAMES_TODAY> | tee <DIFF_FILE>
```

## 预期输出或字段样例

- CT JSON 字段（合成）：`{"id":12345,"entry_timestamp":"2026-12-01T08:00:00.123","not_before":"2026-11-30T00:00:00","not_after":"2027-02-28T23:59:59","name_value":"<SUBDOMAIN>.<DOMAIN>","issuer_name":"<ISSUER>","serial_number":"<SERIAL>"}`。
- 展开与对账输出（合成）：`2026-12-01T08:00:00.123 <SUBDOMAIN>.<DOMAIN> <ISSUER> 2026-11-30T00:00:00 2027-02-28T23:59:59 12345`；`<UNKNOWN_NAMES>` 中出现 `<LEGACY_SUBDOMAIN>.<DOMAIN>` 表示需核对该证书是否在批准台账内。
- CAA 输出示例（合成）：`0 issue "letsencrypt.org"`、`0 iodef "mailto:security@<DOMAIN>"`。
- OpenSSL SAN 输出示例：`DNS:<SUBDOMAIN>.<DOMAIN>`、`DNS:<DOMAIN>`；`Not Before` / `Not After` 与 CT 记录不一致时说明存在同域名多张有效证书，应逐张核对签发者。

## 失败或空结果判据

- **crt.sh 502/504/超时**：查询服务或上传量波动；重试并加 `--max-time`，同时用 Cert Spotter 交叉验证，不能把接口失败记为「无未授权证书」。
- **curl 返回空数组 `[]`**：`<DOMAIN>` 拼写错误、该域无公信 CA 签发记录，或 `q=%25.<DOMAIN>` 未覆盖 apex；分别查询 `<DOMAIN>` 与 `%25.<DOMAIN>`。
- **公网 CT 查不到内部域名**：内部 CA/自签证书不会进入公网 CT；改用企业 CA 签发日志与 `Get-ChildItem Cert:\LocalMachine\My` 等主机侧盘点（见 [证书清单](证书清单.md)）。
- **刚签发的证书未出现**：CT 日志存在发布延迟（RFC 6962 中的 Maximum Merge Delay，写卡时核对各日志运营方 SLA）；可用证书内嵌 SCT 与在线 `openssl s_client` 先行发现，次日复核 CT。
- **CAA 无记录**：表示未限制公信 CA 签发范围，不等于证书异常；为降低误签发风险应配置 `issue` / `issuewild` / `iodef`，同时注意部分旧 CA  historically 未严格执行 CAA（现行 BR 要求已强制）。
- **名称含通配符或大小写差异**：SAN 中 `*.example.com` 不匹配 apex；对账前统一转小写并保留通配符标记，避免误报。

## 对应事件与日志字段

- CT 查询条目字段：`entry_timestamp`、`name_value`、`issuer_name`、`not_before`、`not_after`、`serial_number`、`id`；Cert Spotter 字段：`tbs_sha256`、`issuer.name`、`dns_names`、`not_before`、`not_after`。
- RFC 6962 / RFC 9162 SCT 字段：`version`、`log_id`、`timestamp`、`extensions`；TLS 握手内 SCT 可用 `openssl s_client -servername <DOMAIN> -connect <DOMAIN>:443 -tlsextdebug` 观察（扩展字段随 OpenSSL 版本核对）。
- DNS 记录：`<DOMAIN>` 的 `CAA` 应答（`issue`、`issuewild`、`iodef`）、`DS`/`DNSKEY`（与子域接管风险一并研判）。
- 告警平台与审计日志：`<LOG_PATH>`、`<EVENT_ID>` 由自建监控或 SIEM 定义，写卡时核对；建议留痕字段 `observed_at`、`fqdn`、`issuer`、`not_before`、`not_after`、`inventory_match`、`triage_status`。
- 占位符：`<DOMAIN>`、`<SUBDOMAIN>`、`<CT_JSON_FILE>`、`<CT_APEX_JSON_FILE>`、`<CERTSPOTTER_JSON>`、`<INVENTORY_FILE>`、`<INVENTORY_SORTED>`、`<CT_NAMES_TODAY>`、`<CT_NAMES_YESTERDAY>`、`<CT_NAMES_PREV>`、`<UNKNOWN_NAMES>`、`<DIFF_FILE>`、`<CERT_FILE>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 来源与许可

- RFC 6962 Certificate Transparency（IETF / Google），https://www.rfc-editor.org/rfc/rfc6962 ；版本：2013；取得时间 2026-12-24；许可：IETF Trust 文档许可；适用条件：CT v1 日志、SCT 与最大合并延迟定义。
- RFC 9162 Certificate Transparency Version 2.0（IETF），https://www.rfc-editor.org/rfc/rfc9162 ；版本：2021；取得时间 2026-12-24；许可：IETF Trust 文档许可；适用条件：CT v2 日志与 SCT 结构。
- crt.sh 公开查询服务（Sectigo / Rob Stradling），https://crt.sh/ ；版本：在线 JSON 接口文档（`/?q=<DOMAIN>&output=json`），取得时间 2026-12-24；许可：服务条款与数据使用条件写卡时核对；适用条件：公网域名的公开 CT 查询，注意查询速率与公开数据范围。
- Cert Spotter API（SSLMate），https://sslmate.com/certspotter/api/ ；版本：v1 issuances 接口文档，取得时间 2026-12-24；许可：服务条款与 API 使用限额写卡时核对；适用条件：CT 签发监控与告警。
- OWASP Subdomain Takeover Prevention Cheat Sheet（OWASP Cheat Sheet Series Team and contributors），库内全文 [Subdomain_Takeover_Prevention_Cheat_Sheet.md](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Subdomain_Takeover_Prevention_Cheat_Sheet.md)；版本：固定提交 `53fd57a77a0a61e33fdffcb99268f639ee6aaa91`；取得时间 2026-12-24；许可：CC BY-SA 4.0；适用条件：域名资产盘点与悬空 DNS 条目识别。

## 证据状态

证据状态：文档核对

命令依据 RFC 与服务公开文档整理，未实际调用公网 CT 接口或 DNS 查询；输出字段与数值为合成示意。
