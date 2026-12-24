# Web 安全头与 TLS 配置检查

适用系统与版本：HTTPS 服务通用（Nginx / Apache / IIS / 负载均衡器）；`curl` 7.x+、OpenSSL 1.1.1/3.x；`openssl s_client` 参数随版本有差异 ｜ 权限与前提：对授权的 `<TARGET_HOST>` 有 HTTPS 访问权；离线只读检查响应头与握手信息，不做主动漏洞利用 ｜ 完整命令：`curl -sSI --max-time <TIMEOUT_SEC> https://<TARGET_HOST>/`、`openssl s_client -connect <TARGET_HOST>:<PORT> -servername <TARGET_HOST> -tls1_2 </dev/null` ｜ 预期输出或字段样例：响应头含 `Strict-Transport-Security`、`Content-Security-Policy`、`Set-Cookie` 属性；握手输出 `Protocol`/`Cipher is`/证书 `subject`/`issuer`/`notAfter` ｜ 失败或空结果判据：无 HSTS/CSP 或缺 `Secure`/`HttpOnly` 按缺口登记；TLS 1.0/1.1 握手成功或证书过期为明确风险；连接超时先核对网络与端口 ｜ 对应事件与日志字段：Web 服务器访问日志 `<LOG_PATH>` 的 `status`、`request_method`、`user_agent`、`tls_version`、`cipher`；系统事件 ID 写卡时核对（TLS 配置本身通常不写 Windows 安全日志） ｜ 来源与许可：OWASP 安全速查手册、MDN Web Docs 与库内检查材料，2026-12-24，详见文末 ｜ 证据状态：文档核对

## 完整命令

在授权测试目标上只读检查响应头、Cookie 属性与 TLS 协议/套件。以下 `<TARGET_HOST>` 用测试域名或文档网段，不指向未授权站点。

```bash
# 1) 获取响应头；-I 只发 HEAD，-sS 静默但报错，--max-time 限制等待
curl -sSI --max-time <TIMEOUT_SEC> https://<TARGET_HOST>/

# 2) 检查 Cookie 属性（-D 保存头，/dev/null 丢弃响应体）
curl -sS --max-time <TIMEOUT_SEC> -D <HEADER_FILE> -o /dev/null https://<TARGET_HOST>/<LOGIN_PATH>
grep -i '^set-cookie:' <HEADER_FILE>

# 3) 分别验证 TLS 1.2 与 TLS 1.3 握手是否成功，观察协商协议与套件
openssl s_client -connect <TARGET_HOST>:<PORT> -servername <TARGET_HOST> -tls1_2 </dev/null 2>/dev/null | grep -E 'Protocol|Cipher is|subject=|issuer=|notBefore|notAfter'
openssl s_client -connect <TARGET_HOST>:<PORT> -servername <TARGET_HOST> -tls1_3 </dev/null 2>/dev/null | grep -E 'Protocol|Ciphersuite|subject=|issuer=|notBefore|notAfter'

# 4) 列举服务端支持的套件（仅在授权范围内使用）
nmap --script ssl-enum-ciphers -p <PORT> <TARGET_HOST>
```

```powershell
# Windows 侧只读查看响应头
(Invoke-WebRequest -Method Head -MaximumRedirection 0 -Uri "https://<TARGET_HOST>/").Headers
```

参数说明：`-I` 发 HEAD 请求（部分应用对 HEAD 返回不同头，必要时用 `-X GET -o /dev/null -D -`）；`-servername` 提供 SNI 以命中正确虚拟主机；`-tls1_2`/`-tls1_3` 锁定版本探测是否支持；`nmap --script ssl-enum-ciphers` 枚举套件与等级，仅在明确授权的目标上执行。其余参数查 `curl --help`、`openssl s_client -help` 与 `nmap` 官方文档。

## 预期输出或字段样例

```text
HTTP/2 200
strict-transport-security: max-age=<AGE>; includeSubDomains
content-security-policy: default-src 'self'; object-src 'none'; base-uri 'self'
x-content-type-options: nosniff
referrer-policy: strict-origin-when-cross-origin
set-cookie: <SESSION_COOKIE>=<SYNTH_VALUE>; Path=/; Secure; HttpOnly; SameSite=Lax
```

```text
Protocol  : TLSv1.2
Cipher    : ECDHE-RSA-AES128-GCM-SHA256
notAfter  : <EXPIRY_DATE>
```

判定要点：
- HSTS：`max-age` 大于 0，生产 HTTPS 站点建议 `includeSubDomains`；启用 `preload` 前确认所有子域均支持 HTTPS。
- CSP：优先限制 `default-src`、`script-src`、`object-src 'none'`、`base-uri`；允许 `unsafe-inline`/`unsafe-eval` 或通配符源应登记为缺口并给出整改方案。
- Cookie：会话 Cookie 应有 `Secure`、`HttpOnly`、`SameSite=Lax|Strict`；`Path`/`Domain` 范围不过宽。
- TLS：仅允许 TLS 1.2/1.3，禁用 SSLv2/3、TLS 1.0/1.1；套件优先 AEAD（GCM/ChaCha20-Poly1305）与前向保密（ECDHE）；证书链完整、SAN 覆盖 `<TARGET_HOST>` 且未过期。

## 失败或空结果判据

- `curl` 连接拒绝/超时：先核对 `<TARGET_HOST>`、`<PORT>` 与网络策略；不能把连接失败记作「安全头缺失」。
- 无 HSTS：HTTP 响应头不出现 `Strict-Transport-Security`，或只在 HTTPS 才出现；若存在 HTTP 跳转，须同时核对跳转目标是否带 HSTS。
- `Set-Cookie` 缺失：登录路径未触发会话 Cookie，改用实际认证入口或检查前端是否通过脚本设置 Cookie；此时不能判定 Cookie 属性合格。
- `-tls1_2`/`-tls1_3` 握手报 `alert protocol version` 或 `no protocols available`：该版本不受支持，需结合两版结果判断支持范围；TLS 1.0/1.1 若握手成功则记为不合规。
- 自签名或过期证书：`verify error` / `certificate has expired` 说明链或有效期异常；内部 CA 需先导入信任链再复验。
- HEAD 与 GET 响应头不同：以实际业务请求方法为准重测，避免误判。

## 对应事件与日志字段

- Web 服务器访问日志：`<LOG_PATH>`（如 Nginx `access.log`、Apache `access_log`、IIS `u_ex*.log`），字段 `timestamp`、`status`、`request_method`、`uri`、`user_agent`、`server_name`、`tls_version`、`cipher`、`bytes_sent`。
- 负载均衡/CDN 日志：字段名称随平台变化，核对 `tls_version`、`cipher_suite`、`response_header_policy` 是否记录。
- Windows 系统事件 ID 写卡时核对：TLS 协议与套件由 Schannel 提供，相关事件是否开启取决于系统审计配置，不在未核对前写死编号。
- 与告警平台关联时按 `<TARGET_HOST>`、时间戳与请求 ID 对齐，示例值仅用合成数据。

## 误报与调优

- 反向代理与后端应用可能各自设置安全头，重复 `Set-Cookie` 或冲突的 CSP 需在网关层统一；以客户端实际收到的响应头为判据。
- 内部测试域名或纯 HTTP 管理接口不强制 HSTS，但应登记例外范围与到期复核日期。
- 对第三方嵌入脚本、统计分析等需要放宽 `script-src` 的场景，用一次性 nonce/hash 或独立子域隔离，避免全局 `unsafe-inline`。
- 自动化巡检按发布流水线执行，把安全头与 TLS 基线纳入回归用例，变更网关配置后重跑本卡命令。

## 来源与许可

- 来源：OWASP Cheat Sheet Series `HTTP Headers`、`HTTP Strict Transport Security`、`Content Security Policy`、`Session Management`（库内 [OWASP 安全速查手册](../安全开发/应用安全工程/OWASP安全速查手册/README.md)，CC BY-SA 4.0）；MDN Web Docs HTTP 头与 TLS 文档（<https://developer.mozilla.org/>，CC BY-SA 2.5+）；OpenSSL 与 curl 工具手册（Apache-2.0 / curl 许可）。取得时间 2026-12-24。
- 适用条件：安全头取值与 TLS 基线须按业务兼容性与合规要求裁剪；示例域名与 Cookie 值为合成值，检查仅面向授权目标。本文补写部分许可 MIT。
