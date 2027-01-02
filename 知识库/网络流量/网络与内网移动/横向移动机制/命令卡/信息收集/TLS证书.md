# TLS 证书读取（R-REC-02）

- 服务：TLS/SSL（HTTPS 等 TLS 端口） ｜ 端口：443/tcp 及任意 TLS 端口（自定义 `<PORT>`） ｜ 动作：读取远端证书链、解析证书字段与 SAN、校验证书与按主机名访问；补写 TLS 协议/套件枚举 ｜ 工具：`openssl`、`curl`、`nmap`（NSE ssl-enum-ciphers/ssl-cert）、`testssl.sh` ｜ 适用系统与版本：OpenSSL 3.x、curl 8.x（Kali Rolling 验证）、nmap 7.9x；testssl.sh 为上游脚本，未在本机安装，按 `--help` 核对 ｜ 前提：目标端口提供 TLS；查看与校验需能连接该端口；套件枚举会发起多次握手，仅限书面授权目标 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<DOMAIN>`、`<CERT_FILE>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-019 补写）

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

## 协议与套件枚举（R-KALI-019 补写）

`nmap -Pn -p <PORT> --script ssl-enum-ciphers,ssl-cert <TARGET_IP>`
条件：需要一次获取 TLS 协议版本、每个协议支持的套件、强度/警告与证书摘要时使用；脚本会发起多次握手。
作用：`ssl-enum-ciphers` 按 TLS 版本枚举套件并给出 strength/warnings，`ssl-cert` 输出证书主体/签发者/有效期；`-Pn` 跳过主机发现，`-p` 指定单个 TLS 端口。

`echo | openssl s_client -connect <TARGET_IP>:<PORT> -servername <DOMAIN> -tls1_2`
条件：需要单独确认 TLS 1.2 是否可握手、协商到哪个套件与证书校验结果时使用；`-tls1_2` 强制该版本，失败可判断不支持或仅支持其他版本。
作用：`-servername` 发送 SNI，`-tls1_2` 只允许 TLS 1.2；输出 `Protocol`、`Cipher`、`Verify return code`；测 TLS 1.3 改 `-tls1_3`，限定套件用 `-cipher`/`-ciphersuites`（按 OpenSSL 版本）。

`testssl.sh <TARGET_IP>:<PORT>`
条件：需要比 nmap/openssl 更完整的协议、套件、证书与已知问题检查时使用；脚本不是 Kali 默认保证安装，先核对版本与 `--help`。
作用：对 `<TARGET_IP>:<PORT>` 依次做协议/套件/证书/漏洞类检查；输出量大且选项随版本变化，`--quiet`、`--color 0`、`--jsonfile` 等按实际版本核对，不能把单一脚本结论当作唯一证据。

## 预期输出与失败分支

- `wrong version number`：端口不是 TLS；回到端口扫描结果。
- `Verify return code: 18`：自签；需要显式 `-CAfile`/`--cacert` 或评估为不受信证书。
- `Verify return code: 10`（expired）：证书过期属于配置问题，记录有效期。
- 无 `subjectAltName`：旧式证书只靠 CN，匹配规则会失败，记录为证书配置缺陷。
- curl 返回 `000` 且 `rc=60`：证书校验失败，核对 CA、CN/SAN 与访问用的主机名。
- nmap 找不到 `ssl-enum-ciphers`/`ssl-cert` 时输出 `SCRIPT ENGINE` 错误或无脚本结果；用 `nmap --script-help ssl-enum-ciphers` 确认脚本存在，再核对 nmap 版本。
- `ssl-enum-ciphers` 会对每个协议/套件发起多次握手，耗时和告警面都高于单次 `s_client`；`-Pn` 只跳过主机发现，不代表端口开放或 TLS 可用。
- `openssl ... -tls1_2` 握手失败不等于目标没有 TLS：可能只支持 TLS 1.3 或禁用了该版本；改测 `-tls1_3`，并确认 SNI `<DOMAIN>` 与端口正确。TLS 1.3 套件用 `-ciphersuites`，`-cipher` 主要作用于 1.2 及以下。
- 不带 `-servername` 访问虚拟主机可能拿到默认站点证书，误判 CN/SAN；必须先确认域名与 SNI。
- `testssl.sh` 不是所有发行版默认安装，选项也随版本变化；`--quiet`/`--color`/`--jsonfile` 等先看 `--help`，固定版本并记录调用参数，不要把脚本缺失当成目标不支持 TLS。
- 套件枚举结果含证书 SAN、内部主机名与支持的弱套件；按敏感材料保护，且只对书面授权目标执行。

## 对应检测观测

- 访问日志中按 SNI 分组的 TLS 握手；证书异常指纹如自签/过期/CN 与访问域名不符。
- 套件枚举会在短时间内对同一端口发起多版本/多套件握手，服务端/IDS 可看到连续 handshake failure 或不同 TLS 版本的 ClientHello；与正常单次 HTTPS 访问不同。
- nmap NSE、openssl、testssl.sh 的 TLS 指纹/扩展可能不同；按时间窗、源 IP 与目标端口聚合，不要只凭一次握手判断扫描工具。
- 证书 SAN/内部主机名会进入输出，检测侧同时关注敏感资产信息落盘。

## 来源与许可

- openssl 3.x、curl 8.x 实测；证书机制正文见 `知识库/身份权限/证书身份与运维/`；工具许可按各自上游仓库；项目补写部分许可 MIT。
- R-KALI-019 补写（`文档核对`）：nmap 7.9x NSE `ssl-enum-ciphers`/`ssl-cert`、OpenSSL 3.x `s_client -tls1_2/-tls1_3/-servername`、testssl.sh 上游脚本用法；未在本机安装 testssl.sh，未对真实目标枚举。取得 2027-01-02 UTC。
