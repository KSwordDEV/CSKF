# TLS 连接与证书链验证（R-CRY-06）

- 适用系统与版本：Linux/macOS；实测 OpenSSL 3.6.5（Kali Rolling 2026.3，WSL2）。
- 前提：目标 TLS 端口可达；只在授权目标或本地 `openssl s_server` 上测试。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<SNI>`、`<CA>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw4.txt` 第 25–50 行；`raw5.txt` 第 19–28 行）。

靶场：`openssl s_server -accept 127.0.0.1:9443 -cert srv.pem -key srv.key -cert_chain chain.pem -www -tls1_2`，CA 为自签 `ca.pem`。

## 用 SNI 连接并校验链

```bash
# -connect 目标；-servername 发送 SNI；-CAfile 指定信任根；-verify_return_error 让校验失败直接报错退出
openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -servername <SNI> -CAfile <CA> -verify_return_error
```

实测输出：

```text
Protocol: TLSv1.2
Cipher: ECDHE-RSA-AES256-GCM-SHA384
Verify return code: 0 (ok)
```

## 错误 SNI 与默认信任库

```bash
# 换一个目标未签发的 SNI，观察校验失败的具体码
openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -servername wrong.local -CAfile <CA>
```

实测输出：`Verify return code: 19 (self-signed certificate in certificate chain)`。错误 SNI 使服务端回落到自签默认证书，校验失败。

## 打印服务端发送的链

```bash
# -showcerts 把服务端发送的每个证书 PEM 全部打印出来，用于核对中间证书是否缺失或乱序
openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -servername <SNI> -showcerts
```

实测输出列出两级：`0 s:CN=lab.local, O=Lab`（`i:CN=Lab Root CA, O=Lab`）与 `1 s:CN=Lab Root CA, O=Lab`。

## 查看协商版本与套件

```bash
# -brief 只打印连接摘要；协商出的 Protocol 与 Cipher 在输出前几行
openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -servername <SNI> -brief
```

实测协商到 `TLSv1.2` 与 `ECDHE-RSA-AES256-GCM-SHA384`；用 `-tls1_1` 连接只开 1.2 的服务端，实测报 `tlsv1 alert protocol version`、`SSL alert number 70`，这是版本不匹配的正常拒绝。

## 失败输出与下一分支

- `Verify return code: 19 (self-signed certificate in certificate chain)`：目标用自签证书，或 `-CAfile` 给错了；确认真实链后再判断是否业务问题。
- `Verify return code: 20 (unable to get local issuer certificate)`：缺中间证书或本机信任库无该 CA。
- `alert protocol version`：协商版本被服务端拒绝，转 [TLS配置检查.md](TLS配置检查.md) 用 sslyze/testssl 确认支持的版本。
- `verify: Unknown option: -verify_return_error`：把 `s_client` 的选项误用到了 `openssl verify` 上。
- 想要验证「证书是否被吊销」见 [吊销检查.md](吊销检查.md)。

## 对应检测观测

- TLS 握手中 SNI 与目标证书不一致、或同一客户端短时间内多次换 SNI 探测，可在 TLS 指纹/代理日志中识别。

## 来源与许可

- 命令来自 OpenSSL 3.6.5 实测；参数以 `openssl s_client -help` 与 man 为准，Apache-2.0。
- 相关机制：[证书身份与运维](../../../身份权限/证书身份与运维/README.md)
