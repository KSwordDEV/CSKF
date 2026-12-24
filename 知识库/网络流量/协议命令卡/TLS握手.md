# TLS 握手与证书检查（R-PROTO-18）

- 服务：TLS/HTTPS ｜ 端口：443/tcp（自定义端口用 `<PORT>`） ｜ 动作：查看握手、证书链、ALPN/SNI 与版本协商，并用 curl 校验证书 ｜ 工具：`openssl s_client`、`openssl x509`、`curl` ｜ 适用系统与版本：Linux，OpenSSL 3.x、curl 8.x ｜ 前提：可达的 TLS 服务；正向证书校验需对应 CA（测试时可用 `-k` 跳过） ｜ 占位符：`<HOST>`、`<PORT>`、`<SNI>`、`<CA>` ｜ 证据状态：靶场实测

## 查看握手与证书

`openssl s_client -connect <HOST>:<PORT> -servername <SNI> -showcerts </dev/null`
条件：需要查看握手结果与完整服务端证书链时使用。
作用：`-connect` 建连，`-servername` 指定 SNI，`-showcerts` 打印服务端证书链（PEM），`</dev/null` 避免等待标准输入。
`openssl s_client -connect <HOST>:<PORT> -servername <SNI> </dev/null 2>/dev/null | grep -E 'Protocol|Cipher|Verify return code|subject=|issuer='`
条件：只关心协议版本、密码套件与校验码时使用。
作用：用 `grep -E` 从握手输出过滤关键行；`2>/dev/null` 丢弃握手过程的警告噪声。
`openssl s_client -connect <HOST>:<PORT> -servername <SNI> </dev/null 2>/dev/null | openssl x509 -noout -text | grep -A2 -E 'Subject Alt Name|Validity|Subject:'`
条件：需要解析证书扩展（SAN、有效期、主体）时使用。
作用：把输出的 PEM 证书交给 `openssl x509 -noout -text` 以文本显示，`-A2` 连带打印各字段后两行。

判读：输出中可见 `Protocol : TLSv1.3`、`Cipher   : TLS_AES_256_GCM_SHA384`、`Peer signature type: ...` 与 `Verify return code: 18 (self-signed certificate)`；TLS 1.3 会话在 `New, TLSv1.3, Cipher is ...` 之后跟证书与会话细节。`Verify return code: 18` 是自签证书导致；DNS/IP 名称不匹配对应代码 62（`hostname mismatch`）。

## ALPN 与 SNI

`openssl s_client -connect <HOST>:<PORT> -servername <SNI> -alpn h2,http/1.1 </dev/null 2>/dev/null | grep -E 'ALPN protocol|Protocol'`
条件：需要确认服务端协商出的 ALPN（如 h2）时使用。
作用：`-alpn` 带上客户端支持的协议列表，`grep` 只取协商结果与协议版本。
`curl -s -k -o /dev/null -w 'code=%{http_code} ver=%{http_version} ssl_verify=%{ssl_verify_result}\n' --resolve <SNI>:<PORT>:<HOST> https://<SNI>:<PORT>/`
条件：需要同时看 HTTP 状态码、HTTP 版本与证书校验结果时使用。
作用：`-k` 跳过证书校验（仅测试），`--resolve` 把域名解析到指定主机，`-w` 输出状态码、HTTP 版本（`2` 即 HTTP/2）与校验结果码（自签时为 18）。

## curl 证书校验

`curl -s -k --resolve <SNI>:<PORT>:<HOST> https://<SNI>:<PORT>/ -o /dev/null -w '%{http_code}\n'`
条件：测试环境跳过校验、只确认服务可达时使用。
作用：`-k` 忽略证书错误，`-o /dev/null` 丢弃正文，`-w` 输出 HTTP 状态码；不加 `-k` 时自签证书应失败。
`curl -s --cacert <CA> --resolve <SNI>:<PORT>:<HOST> https://<SNI>:<PORT>/ -o /dev/null -w 'code=%{http_code} ssl_verify=%{ssl_verify_result}\n'`
条件：已有自签/私有 CA 证书、需要做正向校验时使用。
作用：`--cacert` 指定 PEM 格式 CA；校验通过时 `ssl_verify=0` 且状态码正常。
`curl -s --resolve <SNI>:<PORT>:<HOST> https://<SNI>:<PORT>/ -o /dev/null -w '%{http_code} rc=%{exitcode}\n'`
条件：验证不提供 CA 时是否会校验失败时使用。
作用：既不传 CA 也不加 `-k`，自签证书下输出 `000 rc=60`（证书校验失败）。

注：`--cacert` 写在 `--resolve` 前后都行，但参数值不能写错（例如把下一个选项当成值），否则报 `curl: option --cacert: is badly used here`。

## 指定最低/最高版本

`openssl s_client -connect <HOST>:<PORT> -servername <SNI> -tls1_3 </dev/null 2>/dev/null | grep 'Protocol'`
条件：需要强制使用 TLS 1.3 探测服务端支持时使用。
作用：`-tls1_3` 限定只协商 TLS 1.3，`grep 'Protocol'` 输出协商结果。
`openssl s_client -connect <HOST>:<PORT> -servername <SNI> -tls1_2 </dev/null 2>/dev/null | grep 'Protocol'`
条件：需要强制使用 TLS 1.2 探测时使用。
作用：`-tls1_2` 限定只协商 TLS 1.2（另可用 `-cipher` 限密码套件）。

判读：两者都协商成功说明服务端同时支持 TLS 1.2 与 1.3；`-showcerts` 时证书首行形如 `0 s:CN=<SNI>`。

## 预期输出与失败分支

- `Verify return code: 18 (self-signed certificate)` → 自签或私有 CA；用 `--cacert` 传入对应 CA 即可通过。
- `Verify return code: 62` / 浏览器名不匹配 → 证书 SAN 不含实际访问的域名；检查 `-servername` 是否传了正确 SNI。
- `curl: (7) Failed to connect` → 端口未开或服务未起；先用 [端口连通性.md](端口连通性.md) 验证。
- `curl: (60) SSL certificate problem` → 证书不受信且没有传 CA；测试用 `-k`，生产不要。
- 握手失败 `tlsv1 alert` → 版本不兼容或证书格式问题；用 `openssl s_client -debug` 看协商消息。
- SNI 不同仍返回同一证书：服务器未做 SNI 路由，属于默认证书；抓包中若出现两个不同 SNI（如 `<SNI>` 与另一域名）可做多租户嗅探。

## 对应检测观测

- 自签证书、过期证书、SNI 与证书 CN 不一致、JA3 与 UA 不匹配均为可观测的 TLS 指纹异常。
- `openssl s_client` 为明文 TLS 探测，不做隐蔽；作为自检与资产清点手段；服务器端证书轮换需要按内部 PKI 流程。

## 来源与许可

- 命令来自 OpenSSL 3.x、curl 8.x 实测与各自文档；OpenSSL 为 Apache-2.0，curl 为 MIT；卡片为项目补写，MIT 许可。
