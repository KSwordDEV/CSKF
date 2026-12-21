# 协议级 TLS 检查（R-CRY-27）

- 适用系统与版本：Linux/macOS；实测 OpenSSL 3.6.5（Kali Rolling 2026.3，WSL2）。
- 前提：目标端口开放且已授权；本地靶场仅 389/LDAP 可用，未跑 SMTP/IMAP 服务。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`。
- 证据状态：LDAP STARTTLS 实测（`work/redteam/lab-20261223/raw8.txt` 第 54–62 行：`STARTTLS failed, LDAP Result Code: 2`，因靶场 slapd 未配置 TLS）；SMTP/IMAP 与被动识别为文档核对。

## 检测端口是否升级 TLS

```bash
# -starttls 支持 smtp/imap/ldap/xmpp/ftp/pop3 等；握手结束后打印协议与证书
echo | timeout 5 openssl s_client -starttls ldap -connect <TARGET_IP>:<TARGET_PORT>
echo | timeout 5 openssl s_client -starttls smtp -connect <TARGET_IP>:465
echo | timeout 5 openssl s_client -starttls imap -connect <TARGET_IP>:143
# 只看协商结果与证书主体
echo | timeout 5 openssl s_client -starttls smtp -connect <TARGET_IP>:25 2>/dev/null | openssl x509 -noout -subject -dates
```

实测（LDAP 389）：输出 `STARTTLS failed, LDAP Result Code: 2` 与 `no peer certificate available`——说明服务端收到了 STARTTLS 请求但不支持 TLS 扩展（protocol error）。该失败本身是一条配置结论：明文 LDAP 可用且无 STARTTLS。

判读要点：

- `CONNECTED` + `Verify return code: 0 (ok)`：STARTTLS 升级成功且链受信。
- `STARTTLS failed` / `LDAP Result Code: 2` / `454 TLS not available`：服务端未配置或拒绝升级，凭据可能走明文。
- 协商到低版本协议：结合 [TLS配置检查.md](TLS配置检查.md) 判断是否允许降级。

## 未支持时的替代观察

```bash
# 用明文协议看服务端是否以明文要求认证（用测试账号，别用生产口令）
printf 'EHLO lab.test\r\nQUIT\r\n' | timeout 5 nc <TARGET_IP> 25
# LDAP 根的可用认证方式（匿名/明文/不要求）
ldapsearch -x -H ldap://<TARGET_IP>:389 -s base -b '' supportedLDAPVersion supportedSASLMechanisms
```

- 被动识别：抓包看握手 ClientHello 的 SNI 与服务端 ServerHello 版本，配合 [Suricata流量检测](../../../检测响应/Suricata流量检测/README.md) 的 TLS 事件。
- 升级失败或明文回退时，记录「协议 + 端口 + 失败码」，不要只写「不支持 TLS」。

## 失败输出与下一分支

- `STARTTLS failed, LDAP Result Code: 2`：服务端不支持 STARTTLS 扩展，转明文枚举并标注风险。
- `wrong version number`：该端口根本不是 TLS 或 STARTTLS 后仍是明文，检查端口/协议是否用错。
- `Connection refused`：端口未开，先确认服务状态。
- `Unknown option -starttls`：OpenSSL 版本过旧，不支持该协议。

## 对应检测观测

- 对 25/465/587/143/993/389/636 的 TLS/STARTTLS 探测在代理日志中表现为一次连接 + 立即关闭；目标侧邮件/目录服务日志可见异常连接来源。

## 来源与许可

- LDAP STARTTLS 失败输出来自 Kali Rolling 2026.3 实测；SMTP/IMAP 命令按 OpenSSL `s_client -help` 与 RFC 3207/2595 核对。
