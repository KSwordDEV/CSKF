# CSR 与自建 CA（R-CRY-05）

- 适用系统与版本：Linux/macOS/Windows；实测 OpenSSL 3.6.5。
- 前提：在本地 `work/` 或 `/tmp` 演练目录操作；自建 CA 仅用于靶场与测试签名。
- 占位符：`<CA_KEY>`、`<CA_CERT>`、`<KEY>`、`<CSR>`、`<CERT>`、`<EXTFILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw1.txt` 第 36–57 行）。

## 自签 CA 与服务器密钥

```bash
# 生成 CA 私钥（RSA 2048）
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <CA_KEY>
# 自签 CA：-x509 直接产出证书，-subj 免交互，-days 指定有效天数，-addext 写入基本约束
openssl req -x509 -new -key <CA_KEY> -sha256 -days 3650 -subj '/CN=Lab Root CA/O=Lab' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' -out <CA_CERT>
# 服务器私钥与 CSR：-new 生成请求，CSR 里不含私钥
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <KEY>
openssl req -new -key <KEY> -subj '/CN=lab.local/O=Lab' -out <CSR>
```

## 用 CA 签发证书

```bash
# 扩展文件里写 SAN 与用途；SAN 才会被浏览器/客户端认作主机名匹配依据
cat > <EXTFILE> <<'EOF'
subjectAltName=DNS:lab.local,DNS:www.lab.local,IP:127.0.0.1
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
EOF
# -req 表示输入是 CSR；-CA/-CAkey 指签发者；-CAcreateserial 首次生成序列号文件
openssl x509 -req -in <CSR> -CA <CA_CERT> -CAkey <CA_KEY> -CAcreateserial -days 30 -sha256 -extfile <EXTFILE> -out <CERT>
```

实测输出：`Certificate request self-signature ok`；`openssl x509 -text` 显示 `CA:FALSE`、`DNS:lab.local, DNS:www.lab.local, IP Address:127.0.0.1`。

## 拼接证书链

```bash
# 服务器发送「叶子 + 中间/根」的链；顺序从叶子开始
cat <CERT> <CA_CERT> > chain.pem
# 校验时分别指定信任根与中间文件
openssl verify -CAfile <CA_CERT> -untrusted chain.pem <CERT>
```

实测 `srv.pem: OK`；把链拼接后用 `s_client -showcerts` 可见两级证书。

## 失败输出与下一分支

- `error 18 at 0 depth lookup: self-signed certificate`：叶子证书只自签、没有用 CA 签，或 CA 文件不匹配。
- `errno=2` / `Can't open ...`：扩展文件路径写错，`-extfile` 用相对路径时以当前命令目录为准。
- 浏览器仍报名不匹配：检查 SAN 是否漏了实际访问的主机名，CN 只在无 SAN 时才作为回退。

## 对应检测观测

- `openssl req -x509` 或 `x509 -req -CA` 在终端或 CI 上运行是正常运维；异常在于用陌生 CA 签目标域名证书，或短期自签证书反复出现。

## 来源与许可

- 命令来自 OpenSSL 3.6.5 实测；参数以 `openssl req -help`、`openssl x509 -help` 与 man 为准，Apache-2.0。
