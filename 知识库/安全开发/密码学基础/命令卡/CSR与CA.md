# CSR 与自建 CA（R-CRY-05）

- 服务：PKI/X.509 证书签发 ｜ 端口：— ｜ 动作：生成自签 CA、签发服务器证书并校验证书链 ｜ 工具：`openssl` ｜ 适用系统与版本：OpenSSL 3.x（Linux/macOS/Windows） ｜ 前提：在本地专用演练目录操作；自建 CA 仅用于靶场与测试签名 ｜ 占位符：`<CA_KEY>`、`<CA_CERT>`、`<CA_CN>`、`<ORG>`、`<KEY>`、`<CSR>`、`<CERT>`、`<EXTFILE>`、`<DOMAIN>`、`<TARGET_IP>` ｜ 证据状态：靶场实测

## 自签 CA 与服务器密钥

`openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <CA_KEY>`
条件：搭建仅用于演练或测试签名的自建 CA 时使用；在专用目录中执行。
作用：`genpkey -algorithm RSA` 生成 RSA 私钥，`-pkeyopt rsa_keygen_bits:2048` 指定 2048 位，`-out` 写入 CA 私钥。

`openssl req -x509 -new -key <CA_KEY> -sha256 -days 3650 -subj '/CN=<CA_CN>/O=<ORG>' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' -out <CA_CERT>`
条件：已有 CA 私钥，需要一步生成自签根证书时使用。
作用：`-x509` 直接产出证书，`-new` 配合 `-key` 读取私钥，`-subj` 免交互写入主体，`-days` 指定有效天数，`-addext` 写入 `CA:TRUE` 与签发/CRL 用途约束。

`openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <KEY>`
条件：为服务端或客户端生成待签发私钥时使用。
作用：`-algorithm RSA` 指定算法，`-pkeyopt rsa_keygen_bits:2048` 指定位数，`-out` 输出私钥文件。

`openssl req -new -key <KEY> -subj '/CN=<DOMAIN>/O=<ORG>' -out <CSR>`
条件：已有私钥，需要生成证书签名请求交给 CA 时使用。
作用：`-new` 生成 CSR，`-key` 指定对应私钥，`-subj` 写入主体 CN/O，`-out` 输出请求文件；CSR 不含私钥。

## 用 CA 签发证书

`printf '%s\n' 'subjectAltName=DNS:<DOMAIN>,DNS:www.<DOMAIN>,IP:<TARGET_IP>' 'basicConstraints=CA:FALSE' 'keyUsage=digitalSignature,keyEncipherment' 'extendedKeyUsage=serverAuth' > <EXTFILE>`
条件：签发前准备扩展文件；`<DOMAIN>`、`<TARGET_IP>` 换成待签发证书实际使用的主机名与地址。
作用：`printf '%s\n'` 每条一行写入 `<EXTFILE>`；SAN 是浏览器和客户端匹配主机名的依据，`basicConstraints=CA:FALSE` 限定为叶子证书。

`openssl x509 -req -in <CSR> -CA <CA_CERT> -CAkey <CA_KEY> -CAcreateserial -days 30 -sha256 -extfile <EXTFILE> -out <CERT>`
条件：CA 私钥可用且扩展文件已准备好时，用 CA 签发 CSR。
作用：`-req` 表示输入是 CSR，`-CA`/`-CAkey` 指定签发者证书与私钥，`-CAcreateserial` 首次生成序列号文件，`-days` 设有效期，`-extfile` 写入 SAN 等扩展，`-out` 输出叶子证书。

## 拼接证书链并校验

`cat <CERT> <CA_CERT> > chain.pem`
条件：需要服务器发送「叶子 + 中间/根」的证书链时使用；顺序从叶子证书开始。
作用：按顺序拼接 PEM 证书为链文件 `chain.pem`。

`openssl verify -CAfile <CA_CERT> -untrusted chain.pem <CERT>`
条件：已按叶子到根的顺序拼好链，需要验证叶子证书能否回到信任根时使用。
作用：`-CAfile` 指定信任根，`-untrusted` 提供链中的中间/附加证书，校验通过输出 `<CERT>: OK`。

## 预期输出与失败分支

- 签发成功：`Certificate request self-signature ok`；`openssl x509 -text` 中可见 `CA:FALSE` 与 `DNS:<DOMAIN>`、`DNS:www.<DOMAIN>`、`IP Address:<TARGET_IP>` 等 SAN 项。
- 校验成功：`<CERT>: OK`；拼接后可用 `s_client -showcerts` 看到叶子与 CA 两级证书。
- `error 18 at 0 depth lookup: self-signed certificate`：叶子证书只自签、没有用 CA 签，或 CA 文件不匹配。
- `errno=2` / `Can't open ...`：扩展文件路径写错；`-extfile` 用相对路径时以当前命令目录为准。
- 浏览器仍报名称不匹配：检查 SAN 是否漏了实际访问的主机名，CN 只在没有 SAN 时作为回退。

## 对应检测观测

- `openssl req -x509` 或 `x509 -req -CA` 在终端或 CI 上运行是正常运维；异常在于用陌生 CA 签目标域名证书，或短期自签证书反复出现。

## 来源与许可

- 命令依据 OpenSSL 3.x 实测；参数以 `openssl req -help`、`openssl x509 -help` 与 man 为准；OpenSSL 采用 Apache-2.0 许可，项目补写部分按 MIT。
