# TLSA、S/MIME 与 RFC 3161 时间戳核对（R-DEEP-123）

- 服务：DNS TLSA（DANE）、S/MIME 邮件签名、RFC 3161 TSA 时间戳 ｜ 端口：53/udp（DNS）、443/tcp（HTTPS 对照 TLSA 端口）、25/587/tcp（邮件传输对照）、`<TSA_PORT>`/tcp（本地实验 TSA） ｜ 动作：读取 TLSA 记录并核对证书关联、离线验证 S/MIME 签名与证书链、生成并校验 RFC 3161 时间戳请求/响应 ｜ 工具：`dig`（BIND 9.18+）、`openssl` 3.6.5（`ts`、`smime`、`x509`） ｜ 适用系统与版本：Linux x86_64；OpenSSL 3.6.5、BIND `dig` 9.18+ ｜ 前提：已授权的测试域或隔离靶场；TLSA 查询仅做只读 DNS 解析；S/MIME 与 TSA 使用自签实验 CA，不接触真实邮件系统或公共 TSA ｜ 占位符：`<DOMAIN>`、`<TSA_PORT>`、`<MAIL_KEY>`、`<MAIL_CERT>`、`<TSA_KEY>`、`<TSA_CERT>`、`<CA_CERT>`、`<MAIL_EMIT>`、`<MAIL_SIG>`、`<TSQ>`、`<TSR>`、`<PAYLOAD>` ｜ 证据状态：文档核对

## 1. 机制与材料拆解

### 1.1 RFC 6698：TLSA 记录与 PKIX 的关系

- [RFC6698 原文](../../上游原文/RFC6698/rfc6698.txt) §2.1（第 348–370 行）定义 TLSA RR 的四元组 `Certificate Usage`、`Selector`、`Matching Type`、`Certificate Association Data`。
- §2.1.1（第 372–400 行）原文摘录：“0 -- Certificate usage 0 is used to specify a CA certificate, or the public key of such a certificate, that MUST be found in any of the PKIX certification paths for the end entity certificate given by the server in TLS... The presented certificate MUST pass PKIX certification path validation”。
- 用法 0/1 仍要求 PKIX 路径校验（0 为 CA 约束、1 为服务证书约束），用法 2/3 为信任锚/公钥固定（DANE-EE），不依赖 WebPKI 根库。
- `<PORT>._tcp.<DOMAIN>` 是 TLSA 的标准命名形式，`Selector` 取 0（完整证书）或 1（SPKI），`Matching Type` 取 0（精确匹配）、1（SHA-256）、2（SHA-512）。

### 1.2 RFC 8551：S/MIME 4.0 签名与规范化

- [RFC8551 原文](../../上游原文/RFC8551/rfc8551.txt) §3.1（第 1192 行）规定签名前 MIME 实体的准备；§3.1.1 Canonicalization（第 1272 行）与 §3.1.2 Transfer Encoding（第 1311 行）决定字节级规范化，换行转换会改变签名验算结果。
- §3.2（第 1439 行）定义 `application/pkcs7-mime` 媒体类型，§3.2.2（第 1527 行）定义 `smime-type` 参数；§4.2 Signature Generation（第 2207 行）与 §4.3 Signature Verification（第 2221 行）划分签名与验证流程。
- OpenSSL [apps/smime.c](../../上游原文/openssl-3.6.5/apps/smime.c) 第 110–158 行注册 `-sign`/`-verify`、`-signer`、`-certfile`、`-content`、`-CAfile`、`-nochain` 等选项；第 131–132 行 `-nosigs`/`-noverify` 分别跳过签名与签名者证书校验，不能用于安全核对。

### 1.3 RFC 3161：TSA 请求/响应与时间戳令牌校验

- [RFC3161 原文](../../上游原文/RFC3161/rfc3161.txt) §2.1（第 101 行）规定 TSA 要求；§2.2 TSA Transactions（第 149–167 行）原文摘录：“the requesting entity requests a time-stamp token by sending a request (which is or includes a TimeStampReq...) ... the requesting entity SHALL verify the status error returned in the response and if no error is present it SHALL verify the various fields contained in the TimeStampToken and the validity of the digital signature of the TimeStampToken. In particular, it SHALL verify that what was time-stamped corresponds to what was requested”。
- `TimeStampReq`（第 219 行）与 `TimeStampResp`（第 308 行）为 ASN.1 结构；请求可只提交数据摘要，TSA 不需获得原文。
- OpenSSL [apps/ts.c](../../上游原文/openssl-3.6.5/apps/ts.c) 第 130–176 行给出 `-query`（`-data`/`-digest`/`-tspolicy`/`-no_nonce`/`-cert`）、`-reply`（`-queryfile`/`-signer`/`-inkey`/`-chain`）与 `-verify`（`-CAfile`/`-untrusted`/`-queryfile`/`-in`）的官方用法摘要。

### 1.4 复现与核对边界

| 对象 | 只读/离线可核对项 | 未执行项 |
| --- | --- | --- |
| TLSA | `dig +short` 的四元组与 SPKI SHA-256 手工比对 | 未在真实 DNSSEC 区域发布记录、未对生产站点做 DANE 握手 |
| S/MIME | 本地自签实验身份的 `-sign`/`-verify` 语法与选项语义 | 未接入真实邮件传输或网关，未核对 transit 改写行为 |
| RFC 3161 TSA | 本地实验 TSA 密钥生成请求与响应、摘要与 nonce 一致性 | 未连接公共 TSA，未验证 Merkle/日志审计或 RFC 3161 §2.3 撤销场景 |

## 2. 命令单元

`dig` 只读查询测试域 TLSA；`openssl smime` 与 `openssl ts` 全部在隔离靶场的临时目录使用自签实验 CA，命令连续排、不空行。

`dig +short TLSA _443._tcp.<DOMAIN>`
条件：仅查询自有测试域或授权靶场域名；DNS/53 可达且不需要递归解析外部域。
作用：返回 `usage selector matchingtype association-data` 四字段，按 RFC 6698 §2.1 核对 `3 1 1` 等常见组合。

`openssl x509 -in <MAIL_CERT> -noout -pubkey | openssl pkey -pubin -outform DER | openssl dgst -sha256`
条件：已在本地生成仅用于测试的自签 `<MAIL_CERT>`，且 TLSA 选用 `selector=1`/`matchingtype=1`。
作用：计算 SPKI 的 SHA-256，与 TLSA 记录的 `Certificate Association Data` 十六进制串比对；不一致说明证书已轮换或记录过期。

`openssl smime -sign -binary -in <MAIL_EMIT> -signer <MAIL_CERT> -inkey <MAIL_KEY> -certfile <CA_CERT> -outform PEM -out <MAIL_SIG>`
条件：`<MAIL_EMIT>` 为测试邮件正文文件，`-binary` 保持字节不被换行转换；`<MAIL_KEY>` 仅属实验身份。
作用：按 RFC 8551 §4.2 生成 S/MIME 签名；`-certfile` 附带中间/实验 CA 证书供验签方构建链。

`openssl smime -verify -binary -in <MAIL_SIG> -inform PEM -content <MAIL_EMIT> -CAfile <CA_CERT> -nochain -out /dev/null`
条件：分离式签名需 `-content` 提供原始正文，且 `-CAfile` 只含实验信任锚；`-nochain` 禁止用消息内嵌入证书充当可信 CA（smime.c 第 157–158 行）。
作用：先验签名者证书链再验消息签名；成功输出 `Verification successful`，失败需区分签名损坏与链不受信任。

`openssl ts -query -data <PAYLOAD> -sha256 -cert -out <TSQ>`
条件：`<PAYLOAD>` 为本地测试文件，`-cert` 请求 TSA 在响应中携带签名者证书以便离线校验。
作用：按 RFC 3161 §2.2 生成 `TimeStampReq`（含 SHA-256 摘要与 nonce），不把原文发给 TSA。

`openssl ts -reply -queryfile <TSQ> -signer <TSA_CERT> -inkey <TSA_KEY> -out <TSR>`
条件：在隔离靶场使用本地实验 TSA 密钥 `<TSA_KEY>` 与证书 `<TSA_CERT>`；`<TSA_CERT>` 应带 `extendedKeyUsage=timeStamping`。
作用：生成 `TimeStampResp`（含 `TimeStampToken`）；`ts.c` 第 162–166 行列出了 `-queryfile`/`-signer`/`-inkey`/`-chain` 用法。

`openssl ts -verify -data <PAYLOAD> -in <TSR> -CAfile <CA_CERT> -queryfile <TSQ>`
条件：同时提供原始 `<PAYLOAD>`、请求 `<TSQ>` 与响应 `<TSR>`，验证“被加时的是所请求的摘要”（RFC 3161 §2.2）。
作用：核对 TSA 签名、策略、消息摘要与 nonce；成功后输出 `Verification: OK`。

## 预期输出与失败分支

- `dig +short TLSA` 为空：域未发布 TLSA 或查询域名/端口写错；先核对 `_<PORT>._tcp.<DOMAIN>` 与 DNSSEC 验证状态。
- SPKI 哈希与 TLSA 关联数据不等：证书轮换后 TLSA 未更新，或 `selector`/`matchingtype` 组合读取错误；核对记录四元组再判断。
- `openssl smime -verify` 报 `Verification failure` 或 `unable to get local issuer certificate`：先确认 `-binary` 与 `-content` 是否对应原始字节，再用 `-CAfile` 检查信任锚；不得以 `-noverify` 绕过。
- `openssl ts -verify` 报 `message imprint mismatch`：`<PAYLOAD>` 与生成 `<TSQ>` 时的文件不一致；`nonce mismatch` 表示响应与请求不配对，需重新请求。

## 检测观测与核对清单

| 信号 | 日志/事件字段与位置 | 误报边界与核对方法 |
| --- | --- | --- |
| TLSA 与服务端证书不匹配 | DNS 解析日志 `TLSA` 应答；TLS 客户端 DANE 校验错误；证书透明度日志中的新证书 | 用法 0/1 仍要求 PKIX 通过，用法 2/3 不依赖 WebPKI；先看 usage 字段再判断是否是 PKIX 失败 |
| 邮件签名无效或身份不一致 | 邮件客户端验证结果；`smime` 输出 `Verification successful`/`Verification failure`；From 头与签名者 SAN/emailAddress 对照 | 邮件网关转发改写正文或换行会破坏签名；`Verification successful` 只证明签名有效，不代表发件人获授权 |
| 时间戳摘要或时间异常 | `openssl ts -verify` 的 `message imprint mismatch`、`nonce mismatch`、`TimeStampToken` 的 `genTime` 与 TSA 策略 OID | TSA 签名有效不等于原文可信；必须同时核对 `<PAYLOAD>` 摘要与业务时间窗口 |

ATT&CK ID：写卡时核对。本卡只读核对 DNS/邮件/时间戳字段，未绑定具体攻击技术。

## 来源与许可

- 来源与固定版本：[RFC 6698](../../上游原文/RFC6698/rfc6698.txt)、[RFC 8551](../../上游原文/RFC8551/rfc8551.txt)、[RFC 3161](../../上游原文/RFC3161/rfc3161.txt)（IETF）；[openssl/openssl](https://github.com/openssl/openssl) 标签 `openssl-3.6.5`，提交 `c8bd5a57108599ac650bbae77fcabe3109dab2e8`。
- 取得时间：2026-12-24；SHA-256 见 [上游原文/SHA256SUMS.txt](../../上游原文/SHA256SUMS.txt)，说明见 [上游原文/README.md](../../上游原文/README.md)。
- 许可：RFC 按 IETF Trust BCP 78（RFC 3161 代码组件按原文许可条款）；OpenSSL 3.6.5 为 Apache-2.0（`LICENSE.txt`）。非 MIT 上游独立归档，不并入自写 MIT 内容。
- 适用条件：未查询真实第三方部署、未发送邮件、未连接公共 TSA，也未在本机执行 `dig`、`openssl smime` 或 `openssl ts`；输出与分支为静态推导。证据状态：**文档核对**。本卡为项目补写，许可 MIT。
