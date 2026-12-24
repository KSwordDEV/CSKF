# TLS 与证书部署检查

适用系统与版本：OpenSSL 3.x、curl 8.x、nmap 7.9x（Linux/Windows） ｜ 权限与前提：仅对授权自有域名与端口发起只读 TLS 握手与版本探测；`<HOST>`、`<PORT>` 为占位符，默认 `<PORT>` 为 443 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-WEB-03`；机制解释见 [TLS与证书](../Web安全/TLS与证书/README.md) 与 [HTTP Strict Transport Security 速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/HTTP_Strict_Transport_Security_Cheat_Sheet.md)。

## 适用系统与版本

- OpenSSL 3.x：`s_client -servername <HOST>` 提供 SNI，缺失时可能取到默认虚拟主机证书；`x509 -noout -dates -ext subjectAltName` 解析有效期与 SAN。
- `nmap --script ssl-enum-ciphers` 枚举 TLS 版本与套件并给出等级；版本差异以本机 `openssl version`、`nmap --version` 为准。
- curl 8.x：`-v` 输出 TLS 握手摘要与 ALPN，`-w` 输出状态码与重定向目标。

## 权限与前提

- 目标为授权资产；`-servername` 必须与访问域名一致，多域名证书需逐域名核对 SAN。
- 不使用 `-k`/`--insecure` 跳过证书校验；若握手失败，先记录原始报错再判断是链路问题还是部署问题。
- 旧协议探测仅验证服务端是否拒绝 TLS 1.0/1.1，不发送任何应用数据。

## 完整命令

证书链、SAN 与有效期：

```bash
# 带 SNI 建立握手，取叶子证书的主体、签发者、有效期与 SAN
printf '\n' | openssl s_client -connect <HOST>:<PORT> -servername <HOST> -showcerts 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName

# curl 侧查看实际校验结果与协商的 TLS 版本、ALPN
curl -sS -v --max-time <TIMEOUT> -o /dev/null https://<HOST>/<PATH> 2>&1 \
  | grep -iE 'SSL connection|subject:|issuer:|start date|expire date|ALPN|SSL certificate verify'
```

协议版本与套件：

```bash
# 枚举服务端支持的协议版本、加密套件与套件等级
nmap --script ssl-enum-ciphers -p <PORT> <HOST>

# 逐项确认旧协议已禁用（成功建立连接或返回协议协商错误均需记录）
for v in -tls1 -tls1_1; do
  printf '=== %s ===\n' "$v"
  printf '\n' | openssl s_client -connect <HOST>:<PORT> -servername <HOST> "$v" 2>&1 \
    | grep -iE 'Protocol|Cipher is|alert|error' | head -n 5
done
```

HTTPS 重定向：

```bash
# 明文入口状态码与 Location；不跟随跳转以保留首跳结果
curl -sS -D - -o /dev/null --max-time <TIMEOUT> http://<HOST>/ \
  | grep -iE '^(HTTP/|location:|strict-transport-security:)'
```

`-showcerts` 显示服务端证书链（管道到 `x509` 只解析第一张叶子证书）；`-servername` 设置 SNI；`--script ssl-enum-ciphers` 只做 TLS 握手枚举；`grep -iE` 不区分大小写筛选关键行。

## 预期输出或字段样例

```text
# openssl x509
subject=C=CN, O=<ORG>, CN=<HOST>
issuer=C=US, O=<CA_ORG>, CN=<CA_NAME>
notBefore=Jan  1 00:00:00 <YEAR> GMT
notAfter=Dec 31 23:59:59 <YEAR> GMT
X509v3 Subject Alternative Name:
    DNS:<HOST>, DNS:www.<DOMAIN>

# curl -v
SSL connection using TLSv1.3 / TLS_AES_256_GCM_SHA384
ALPN: server accepted h2
SSL certificate verify ok.

# nmap ssl-enum-ciphers（合成摘要）
| ssl-enum-ciphers:
|   TLSv1.2: ciphers ... (A)
|   TLSv1.3: ciphers ... (A)
|_  least strength: A

# HTTP 重定向
HTTP/1.1 301 Moved Permanently
Location: https://<HOST>/
Strict-Transport-Security: max-age=31536000; includeSubDomains
```

判读基线：仅 TLS 1.2/1.3；套件为 AEAD（如 `TLS_AES_256_GCM_SHA384`）；证书链校验通过且签发者可信；`notBefore` 已生效、`notAfter` 未过期；SAN 覆盖访问域名；HTTP 入口 301/302 到 HTTPS 并下发 HSTS。合成示例中的 `<ORG>`、`<CA_ORG>` 为占位值。

## 失败或空结果判据

- `verify return code: 18 (self signed certificate)` 或 `20 (unable to get local issuer certificate)`：证书链不完整或自签；核对中间证书部署与本机 CA 库，不直接用 `-k` 放行。
- `verify return code: 21 (hostname mismatch)` 或 SAN 输出不含 `<HOST>`：证书与访问域名不匹配，需核对 SAN 与 SNI 设置。
- `alert protocol version` 或 `wrong version number`：服务端拒绝该旧协议（预期结果）；若 `-tls1_1` 成功建立连接，则说明旧协议仍开启。
- `curl: (60) SSL certificate problem`：与 `s_client` 的校验结果交叉核对；注意企业代理可能替换证书链。
- `nmap` 报 `Unable to open socket`：端口不可达或防火墙阻断，先核对 `<PORT>` 与网络授权，不把超时记成「无弱套件」。
- 多虚拟主机名查到同一张默认证书：缺少 SNI 或证书未覆盖新域名，需按域名逐项复测。

## 对应事件与日志字段

- Web 服务器/TLS 终止代理访问日志 `<LOG_PATH>`：`ssl_protocol`、`ssl_cipher`、`server_name`、`remote_addr`、`status`、`request_id`。
- 证书透明日志（CT）或证书管理台账 `<LOG_PATH>`：`leaf_cert.serial_number`、`subject`、`issuer`、`not_before`、`not_after`、`sans`、`issuance_time`。
- 数值 `<EVENT_ID>` 不适用；写卡时核对服务器日志格式与 OpenSSL/nmap 版本。

## 来源与许可

来源：项目补写，对照库内 [TLS与证书](../Web安全/TLS与证书/README.md)、[HTTP Strict Transport Security Cheat Sheet](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/HTTP_Strict_Transport_Security_Cheat_Sheet.md)（OWASP Cheat Sheet Series，CC BY-SA 4.0）及 OpenSSL、curl、Nmap 官方文档；工具版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 OWASP 内容按 CC BY-SA 4.0，工具文档按原许可；适用条件：仅对授权域名执行只读握手与版本枚举，不绕过证书校验。

证据状态：文档核对
