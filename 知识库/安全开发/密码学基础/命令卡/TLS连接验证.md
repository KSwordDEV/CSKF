# TLS 连接与证书链验证（R-CRY-06）

- 服务：TLS 服务端连接与证书链验证 ｜ 端口：<PORT>（TLS 常用 443） ｜ 动作：按 SNI 连接、校验证书链、打印服务端发送的链与协商参数 ｜ 工具：`openssl s_client` ｜ 适用系统与版本：OpenSSL 3.x（Linux/macOS） ｜ 前提：目标 TLS 端口可达；只在授权目标或本地对照服务上测试 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<SNI>`、`<CA>`、`<WRONG_SNI>` ｜ 证据状态：靶场实测

对照环境可用仅支持 TLS1.2 的本地 `openssl s_server`（证书由自签 CA 签发并附带链）复现。

## 用 SNI 连接并校验链

`openssl s_client -connect <TARGET_IP>:<PORT> -servername <SNI> -CAfile <CA> -verify_return_error`
条件：已持有信任根 CA，需要按 SNI 连接并严格校验证书链时使用。
作用：`-connect` 指定目标地址端口，`-servername` 发送 SNI，`-CAfile` 指定信任根，`-verify_return_error` 让校验失败直接报错而非只打印。

## 错误 SNI 与校验错误码

`openssl s_client -connect <TARGET_IP>:<PORT> -servername <WRONG_SNI> -CAfile <CA>`
条件：换一个证书未覆盖的 SNI，观察服务端回落默认证书时的校验失败码。
作用：不带 `-verify_return_error` 时仍会完成握手并打印 `Verify return code`，便于读取具体错误码。

## 打印服务端发送的链

`openssl s_client -connect <TARGET_IP>:<PORT> -servername <SNI> -showcerts`
条件：核对服务端发送的证书数量、顺序与中间证书是否缺失时使用。
作用：`-showcerts` 把服务端发送的每个证书 PEM 全部打印出来；输出中的 `s:`/`i:` 行依次列出 subject/issuer 与层号。

## 查看协商版本与套件

`openssl s_client -connect <TARGET_IP>:<PORT> -servername <SNI> -brief`
条件：只看连接摘要（协商协议、套件、验证结果）时使用。
作用：`-brief` 只打印简要连接信息，协商出的 `Protocol` 与 `Cipher` 在输出前几行。

## 预期输出与失败分支

- 校验通过：输出 `Protocol: TLSv1.2`（或协商版本）、`Cipher: ...`、`Verify return code: 0 (ok)`，`rc=0`。
- `-brief` 输出精简为协议、套件、验证结果等摘要几行。
- `-showcerts` 输出从 `0 s:...` 开始的各级证书；可据此看是否缺中间证书或顺序是否从叶子开始。
- SNI 不匹配或服务端回落默认证书：`Verify return code: 19 (self-signed certificate in certificate chain)`，表示链中有自签证书。
- `Verify return code: 20 (unable to get local issuer certificate)`：缺中间证书或本机信任库无该 CA。
- 用 `-tls1_1` 连接仅开 TLS1.2 的服务端：`tlsv1 alert protocol version`、`SSL alert number 70`，属于版本不匹配的正常拒绝，转 [TLS配置检查.md](TLS配置检查.md) 确认支持的版本。
- `verify: Unknown option: -verify_return_error`：把 `s_client` 的选项误用到了 `openssl verify` 上。
- 需要验证证书是否被吊销见 [吊销检查.md](吊销检查.md)。

## 对应检测观测

- TLS 握手中 SNI 与目标证书不一致、或同一客户端短时间内多次换 SNI 探测，可在 TLS 指纹/代理日志中识别。

## 来源与许可

- 命令依据 OpenSSL 3.x 实测；参数以 `openssl s_client -help` 与 man 为准；OpenSSL 采用 Apache-2.0 许可，项目补写部分按 MIT。
- 相关机制：[证书身份与运维](../../../身份权限/证书身份与运维/README.md)
