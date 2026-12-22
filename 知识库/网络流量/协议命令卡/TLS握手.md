# TLS 握手与证书检查（R-PROTO-18）

- 适用系统与版本：Linux；实测 OpenSSL 3.6.5（Kali GNU/Linux Rolling 2026.3，WSL2）、curl 8.22.0。
- 前提：可达的 TLS 服务（本靶场 `127.0.0.1:18443`，自签证书 CN=lab.local，SAN 含 `DNS:lab.local,DNS:www.lab.local,IP:127.0.0.1`）。
- 占位符：`<HOST>`、`<PORT>`、`<SNI>`、`<CA>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run6b.txt` 第 1–36 行）。

## 查看握手与证书

```bash
# -connect 建连，-servername 指定 SNI，-showcerts 打印服务端证书链（PEM）
openssl s_client -connect <HOST>:<PORT> -servername <SNI> -showcerts </dev/null
# 只看关键行：协议版本、密码套件、验证码
openssl s_client -connect <HOST>:<PORT> -servername <SNI> </dev/null 2>/dev/null \
  | grep -E 'Protocol|Cipher|Verify return code|subject=|issuer='
# 解析证书扩展（SAN、有效期）：-x509 -text 直接给证书文本
openssl s_client -connect <HOST>:<PORT> -servername <SNI> </dev/null 2>/dev/null \
  | openssl x509 -noout -text | grep -A2 -E 'Subject Alt Name|Validity|Subject:'
```

实测输出关键行（`run6b.txt:6-11`）：

```text
Protocol : TLSv1.3
Cipher   : TLS_AES_256_GCM_SHA384
Peer signature type: rsa_pss_rsae_sha256
Verify return code: 18 (self-signed certificate)
```

判读：`Verify return code: 18` 是自签证书导致；DNS/IP 名称不匹配对应代码 62（`hostname mismatch`）。TLS1.3 会话握手后 `New, TLSv1.3, Cipher is ...` 后跟证书/会话细节。

## ALPN 与 SNI

```bash
# 查看服务端协商出的 ALPN（如 h2）
openssl s_client -connect <HOST>:<PORT> -servername <SNI> -alpn h2,http/1.1 </dev/null 2>/dev/null \
  | grep -E 'ALPN protocol|Protocol'
# 只支持 h2 的客户端（curl --http2）会自动发送 ALPN
curl -s -k -o /dev/null -w 'code=%{http_code} ver=%{http_version} ssl_verify=%{ssl_verify_result}\n' \
  --resolve <SNI>:<PORT>:127.0.0.1 https://<SNI>:<PORT>/
```

实测（`run6b.txt:12-15`）：`ALPN protocol: h2`。curl（`run6b.txt:26-27`）在不指定 `--cacert`、用 `-k` 时输出 `https_code=200 version=2 ssl_verify=18`。

## curl 证书校验

```bash
# -k 跳过校验（仅测试）；不加 -k 且自签时应失败
curl -s -k --resolve <SNI>:<PORT>:127.0.0.1 https://<SNI>:<PORT>/ -o /dev/null -w '%{http_code}\n'
# 指定自签 CA 做正校（--cacert 指定 PEM 证书）
curl -s --cacert <CA> --resolve <SNI>:<PORT>:127.0.0.1 https://<SNI>:<PORT>/ -o /dev/null \
  -w 'code=%{http_code} ssl_verify=%{ssl_verify_result}\n'
# 不提供 CACERT 时失败并给出退出码 60
curl -s --resolve <SNI>:<PORT>:127.0.0.1 https://<SNI>:<PORT>/ -o /dev/null -w '%{http_code} rc=%{exitcode}\n'
```

实测（`run6b.txt:31-36`）：`--cacert srv.pem` 成功 `ssl_verify=0`、`200`；不带 `--cacert` 且不带 `-k` 时 `code 000, rc=60`（证书校验失败）。

注意命令顺序：`--cacert` 写在 `--resolve` 前后都行，但 `curl: option --cacert: is badly used here` 出现在把参数值写错（例如把 `--cacert` 后直接跟 `--resolve` 当参数）时；`run6.txt:74-80` 首次那组就是参数顺序写错。

## 指定最低/最高版本

```bash
# 强制 TLS1.2（-tls1_2）或 TLS1.3（-tls1_3）；-cipher 限密码套件
openssl s_client -connect <HOST>:<PORT> -servername <SNI> -tls1_3 </dev/null 2>/dev/null | grep 'Protocol'
openssl s_client -connect <HOST>:<PORT> -servername <SNI> -tls1_2 </dev/null 2>/dev/null | grep 'Protocol'
```

实测（`run6b.txt:20-25`）：`-tls1_3` 与 `-tls1_2` 均协商成功；`-showcerts` 时有 `0 s:CN=lab.local`。

## 失败输出与下一分支

- `Verify return code: 18 (self-signed certificate)` → 自签或私有 CA；用 `--cacert` 传入对应 CA 即可通过。
- `Verify return code: 62` / 浏览器名不匹配 → 证书 SAN 不含实际访问的域名；检查 `-servername` 是否传了正确 SNI。
- `curl: (7) Failed to connect` → 端口未开或服务未起；先用 [端口连通性.md](端口连通性.md) 验证。
- `curl: (60) SSL certificate problem` → 证书不受信且没有传 CA；测试用 `-k`，生产不要。
- 握手失败 `tlsv1 alert` → 版本不兼容或证书格式问题；用 `openssl s_client -debug` 看协商消息。
- SNI 不同仍返回同一证书：服务器未做 SNI 路由，属于默认证书；抓包中若出现两个 SNI（`run6b.txt:39-46`：`lab.local` 与 `wrong.local`）可做多租户嗅探。

## 对应检测观测

- 自签证书、过期证书、SNI 与证书 CN 不一致、JA3 与 UA 不匹配均为可观测的 TLS 指纹异常。
- `openssl s_client` 是明文 GOOSE/OSCP 探测，不做隐蔽；作为自检与资产清点手段；服务器端证书轮换需要按内部 PKI 流程。

## 来源与许可

- 命令来自 OpenSSL 3.6.5、curl 8.22.0 实测与各自文档；OpenSSL 为 Apache-2.0，curl 为 MIT。
- 靶场证书与原始输出在 `work/redteam/lab-20261226/`（本地）。
