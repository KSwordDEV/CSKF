# TLS 证书读取（R-REC-02）

- 适用系统与版本：实测 openssl 3.6.5、curl 8.22.0（Kali Rolling 2026.3）。
- 前提：目标端口提供 TLS，或需要预先查看证书字段。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<DOMAIN>`。
- 证据状态：靶场实测（`raw/run1.txt` 的 `openssl_s_client`、`openssl_gen` 段；`raw/run3.txt` 的 `openssl_s_server_test`、`openssl_s_client_showcerts`、`curl_https_resolve` 段）。

## 读取远端证书链

```bash
# -servername 发送 SNI；-showcerts 打印完整链；-connect 指 host:port；对明文 HTTP 端口会报错
echo | openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -servername <DOMAIN> -showcerts 2>&1 | grep -E 'subject=|issuer=|Verify return|Protocol|Cipher'
```

实测（明文 HTTP 端口）：

```text
...tls_validate_record_header:wrong version number
no peer certificate available
```

判读：`wrong version number` 说明该端口不是 TLS，换 HTTPS 端口或转 [端口与服务.md](端口与服务.md)。

对 TLS 端口（自签证书 `raw/tls/cert.pem`）：

```text
Verify return code: 18 (self-signed certificate)
```

判读：`Verify return code: 18` 表示自签；生产证书可关注 `subject=` 的 CN、`issuer=`、有效期和 SAN。

## 证书字段与 SAN

```bash
# x509 -noout 只输出字段；-subject/-issuer/-dates/-ext subjectAltName 分别取主题、签发者、有效期、SAN
openssl x509 -in cert.pem -noout -subject -issuer -dates -ext subjectAltName
```

实测输出：

```text
subject=CN=lab.local
issuer=CN=lab.local
notBefore=Dec 21 13:44:26 2026 GMT
notAfter=Dec 22 13:44:26 2026 GMT
X509v3 Subject Alternative Name: 
    DNS:lab.local, DNS:www.lab.local, IP Address:127.0.0.1
```

判读：SAN 中的域名/IP 是目标证书覆盖的主机名，可补充资产清单；自签且有效期仅 1 天说明是实验证书。

## 校验证书与按主机名访问

```bash
# -verify_return_error 开启校验错误退出；-CAfile 指定信任的证书即可通过
echo | openssl s_client -connect 127.0.0.1:8443 -servername lab.local -CAfile raw/tls/cert.pem -verify_return_error
# curl 用 --cacert 指定信任证书，--resolve 绕过 DNS 把域名固定到目标 IP
curl -sS -i --cacert raw/tls/cert.pem --resolve lab.local:8443:127.0.0.1 https://lab.local:8443/
```

实测 `curl` 返回 `HTTP/1.0 200 ok`，说明证书与主机名校验通过。

## 失败输出与下一分支

- `wrong version number`：端口不是 TLS；回到端口扫描结果。
- `Verify return code: 18`：自签；需要显式 `-CAfile`/`--cacert` 或评估为不受信证书。
- `Verify return code: 10`（expired）：证书过期属于配置问题，记录有效期。
- 无 `subjectAltName`：旧式证书只靠 CN，匹配规则会失败，记录为证书配置缺陷。

## 对应检测观测

- 访问日志中按 SNI 分组的 TLS 握手；证书异常指纹如自签/过期/CN 与访问域名不符。

## 来源与许可

- openssl 3.6.5、curl 8.22.0 实测；证书机制正文见 `知识库/身份权限/证书身份与运维/`。
