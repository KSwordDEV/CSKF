# TLS 证书读取（R-REC-02）

- 服务：TLS/SSL（HTTPS 等 TLS 端口） ｜ 端口：443/tcp 及任意 TLS 端口（自定义 `<PORT>`） ｜ 动作：读取远端证书链、解析证书字段与 SAN、校验证书与按主机名访问 ｜ 工具：`openssl`、`curl` ｜ 适用系统与版本：OpenSSL 3.x、curl 8.x（Kali Rolling 验证） ｜ 前提：目标端口提供 TLS；查看与校验需能连接该端口 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<DOMAIN>`、`<CERT_FILE>` ｜ 证据状态：靶场实测

## 读取远端证书链

`echo | openssl s_client -connect <TARGET_IP>:<PORT> -servername <DOMAIN> -showcerts 2>&1 | grep -E 'subject=|issuer=|Verify return|Protocol|Cipher'`
条件：目标端口提供 TLS 时读取证书链、校验收据与协商结果；对明文 HTTP 端口会报错。
作用：`echo |` 让 s_client 在握手后立即结束，`-connect host:port` 指定目标，`-servername` 发送 SNI，`-showcerts` 打印完整链，`2>&1` 合并 stderr 后用 grep 只留关键行。

判读：对明文 HTTP 端口会输出 `tls_validate_record_header:wrong version number` 与 `no peer certificate available`，说明该端口不是 TLS，换 HTTPS 端口或转 [端口与服务.md](端口与服务.md)。对自签证书输出 `Verify return code: 18 (self-signed certificate)`；生产证书关注 `subject=` 的 CN、`issuer=`、有效期与 SAN。

## 证书字段与 SAN

`openssl x509 -in <CERT_FILE> -noout -subject -issuer -dates -ext subjectAltName`
条件：已有证书文件（PEM）需要离线解析字段时使用。
作用：`-noout` 不输出 PEM 本体，`-subject`/`-issuer`/`-dates` 分别取主题、签发者与有效期，`-ext subjectAltName` 输出 SAN。

判读：输出形如 `subject=CN=<DOMAIN>`、`issuer=CN=<DOMAIN>`、`notBefore=`/`notAfter=`，以及 `X509v3 Subject Alternative Name: DNS:<DOMAIN>, DNS:..., IP Address:...`。SAN 中的域名/IP 是目标证书覆盖的主机名，可补充资产清单；自签且有效期仅 1 天说明是实验/临时证书。

## 校验证书与按主机名访问

`echo | openssl s_client -connect <TARGET_IP>:<PORT> -servername <DOMAIN> -CAfile <CERT_FILE> -verify_return_error`
条件：需要用指定信任证书校验证书链并让校验失败以非零退出码体现时使用。
作用：`-CAfile` 指定信任的 CA/自签证书，`-verify_return_error` 开启校验错误退出。
`curl -sS -i --cacert <CERT_FILE> --resolve <DOMAIN>:<PORT>:<TARGET_IP> https://<DOMAIN>:<PORT>/`
条件：需要按主机名访问并把域名固定到目标 IP（绕过 DNS）时使用。
作用：`--cacert` 指定信任证书，`--resolve` 做 host:port 到 IP 的映射，`-i` 输出响应头；证书与主机名校验通过时返回 `HTTP/... 200`。

判读：按 `--resolve` 的主机名访问时证书 SAN/CN 匹配则通过；改按 `<TARGET_IP>` 直接访问同一证书会因主机名不匹配失败（`rc=60`）。

## 预期输出与失败分支

- `wrong version number`：端口不是 TLS；回到端口扫描结果。
- `Verify return code: 18`：自签；需要显式 `-CAfile`/`--cacert` 或评估为不受信证书。
- `Verify return code: 10`（expired）：证书过期属于配置问题，记录有效期。
- 无 `subjectAltName`：旧式证书只靠 CN，匹配规则会失败，记录为证书配置缺陷。
- curl 返回 `000` 且 `rc=60`：证书校验失败，核对 CA、CN/SAN 与访问用的主机名。

## 对应检测观测

- 访问日志中按 SNI 分组的 TLS 握手；证书异常指纹如自签/过期/CN 与访问域名不符。

## 来源与许可

- openssl 3.x、curl 8.x 实测；证书机制正文见 `知识库/身份权限/证书身份与运维/`；工具许可按各自上游仓库；项目补写部分许可 MIT。
