# 协议级 TLS 检查（R-CRY-27）

- 服务：明文协议的 STARTTLS 升级（LDAP/SMTP/IMAP 等） ｜ 端口：<PORT>（LDAP 389、SMTP 25/587、IMAP 143） ｜ 动作：探测端口是否支持 STARTTLS 升级并判断是否明文回退 ｜ 工具：`openssl s_client`、`timeout`、`nc`、`ldapsearch` ｜ 适用系统与版本：OpenSSL 3.x（Linux/macOS） ｜ 前提：目标端口开放且已授权；只对授权目标做探测 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<DOMAIN>` ｜ 证据状态：靶场实测

## 检测端口是否升级 TLS

`echo | timeout 5 openssl s_client -starttls ldap -connect <TARGET_IP>:<PORT>`
条件：对 LDAP 明文端口（通常 389）探测 StartTLS 升级时使用。
作用：`echo |` 立即关闭 stdin 避免交互挂起，`timeout 5` 限时，`-starttls ldap` 发起 LDAP StartTLS 扩展请求，`-connect` 指定目标地址与端口。

`echo | timeout 5 openssl s_client -starttls smtp -connect <TARGET_IP>:<PORT>`
条件：对 SMTP 明文端口（通常 25 或 587）探测 STARTTLS 时使用；465 为隐式 TLS，不加 `-starttls`。
作用：`-starttls smtp` 发送 `STARTTLS` 命令，握手后打印协议与证书。

`echo | timeout 5 openssl s_client -starttls imap -connect <TARGET_IP>:<PORT>`
条件：对 IMAP 明文端口（通常 143）探测 STARTTLS 时使用。
作用：`-starttls imap` 发送 `STARTTLS` 命令并继续 TLS 握手。

`echo | timeout 5 openssl s_client -starttls smtp -connect <TARGET_IP>:<PORT> 2>/dev/null | openssl x509 -noout -subject -dates`
条件：只看协商后的证书主体与有效期时使用；`2>/dev/null` 丢弃握手过程噪声。
作用：管道把 `s_client` 输出中的证书交给 `openssl x509`，`-noout -subject -dates` 只打印主体与起止时间。

判读要点：

- `CONNECTED` + `Verify return code: 0 (ok)`：STARTTLS 升级成功且链受信。
- `STARTTLS failed` / `LDAP Result Code: 2` / SMTP `454 TLS not available`：服务端未配置或拒绝升级，凭据可能走明文。
- 协商到低版本协议：结合 [TLS配置检查.md](TLS配置检查.md) 判断是否允许降级。

## 未支持时的替代观察

`printf 'EHLO <DOMAIN>\r\nQUIT\r\n' | timeout 5 nc <TARGET_IP> <PORT>`
条件：用明文 SMTP 看服务端是否以明文要求认证（用测试账号并对比明文/密文行为，不要用生产口令）。
作用：`printf` 发送 `EHLO` 与 `QUIT`，`nc` 连接目标明文端口；观察响应中 `STARTTLS` 能力与实际认证要求。

`ldapsearch -x -H ldap://<TARGET_IP>:<PORT> -s base -b '' supportedLDAPVersion supportedSASLMechanisms`
条件：用明文 LDAP 查看服务端支持的版本与 SASL 机制（匿名 bind）。
作用：`-x` 简单认证，`-H` 指定 LDAP URL，`-s base` 只查根 DSE，`-b ''` 基底为空，末尾两个参数为请求的属性。

- 被动识别：抓包看握手 ClientHello 的 SNI 与服务端 ServerHello 版本，配合 [Suricata流量检测](../../../检测响应/Suricata流量检测/README.md) 的 TLS 事件。
- 升级失败或明文回退时，记录「协议 + 端口 + 失败码」，不要只写「不支持 TLS」。

## 预期输出与失败分支

- 升级成功：输出 `CONNECTED`、协商协议版本与套件、`Verify return code: 0 (ok)`，并打印对端证书链。
- LDAP 不支持 StartTLS：输出 `STARTTLS failed, LDAP Result Code: 2` 与 `no peer certificate available`；说明服务端收到 StartTLS 请求但不支持该扩展，可判为明文 LDAP 且未配置 TLS。
- `STARTTLS failed, LDAP Result Code: 2`：服务端不支持 StartTLS 扩展，转明文枚举并标注风险。
- `wrong version number`：该端口根本不是 TLS 或 STARTTLS 后仍是明文，检查端口/协议是否用错。
- `Connection refused`：端口未开，先确认服务状态。
- `Unknown option -starttls`：OpenSSL 版本过旧，不支持该协议。

## 对应检测观测

- 对 25/465/587/143/993/389/636 的 TLS/STARTTLS 探测在代理日志中表现为一次连接 + 立即关闭；目标侧邮件/目录服务日志可见异常连接来源。

## 来源与许可

- 命令依据 OpenSSL 3.x 实测（LDAP StartTLS 失败路径）；SMTP/IMAP 变体按 `openssl s_client -help` 与 RFC 3207/2595 核对；OpenSSL 采用 Apache-2.0 许可，ldapsearch 属 OpenLDAP 项目（OpenLDAP Public License）。
