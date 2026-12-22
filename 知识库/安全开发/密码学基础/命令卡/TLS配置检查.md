# TLS 配置检查（R-CRY-07）

- 服务：TLS 协议版本与套件配置检查 ｜ 端口：<PORT>（TLS 常用 443） ｜ 动作：检测支持的协议版本、弱套件与匿名套件 ｜ 工具：`openssl s_client`、`sslyze`、`testssl`、`sslscan` ｜ 适用系统与版本：OpenSSL 3.x、sslyze 5.x–6.x、testssl.sh 3.2.x、sslscan 2.x（Linux/macOS） ｜ 前提：目标 TLS 端口可达且已获授权 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

对照环境可用仅支持 TLS1.2 的本地 `openssl s_server` 复现。

## s_client 指定版本与套件

`openssl s_client -connect <TARGET_IP>:<PORT> -tls1_2 -cipher ECDHE-RSA-AES256-GCM-SHA384`
条件：只允许 TLS1.2 并指定一个套件，确认服务端是否接受该套件时使用。
作用：`-tls1_2` 锁定 TLS1.2，`-cipher` 限定套件列表；握手失败会给出 alert 原因。

`openssl s_client -connect <TARGET_IP>:<PORT> -tls1_1`
条件：观察服务端对旧版本 TLS1.1 的处理（接受或告警拒绝）时使用。
作用：`-tls1_1` 只允许 TLS1.1，被拒时输出 `tlsv1 alert protocol version`。

`openssl ciphers -v 'HIGH:!aNULL:!MD5'`
条件：在本机粗筛可用套件、排除匿名与 MD5 套件时使用。
作用：`-v` 逐行列出套件名称、协议版本、密钥交换/认证/加密/摘要；`HIGH:!aNULL:!MD5` 是筛选表达式。

## sslyze 全版本与套件概览

`sslyze --tlsv1_3 --tlsv1_2 --tlsv1_1 --certinfo <TARGET_IP>:<PORT>`
条件：需要逐版本统计服务端接受的套件并校验证书链时使用。
作用：`--tlsv1_3`/`--tlsv1_2`/`--tlsv1_1` 分别发起各版本探测，`--certinfo` 输出证书链与各信任库校验结果。

## testssl.sh 协议与套件分类

`testssl --quiet --protocols --standard <TARGET_IP>:<PORT> 5</dev/null </dev/null`
条件：对协议版本与套件分类做快速结论时使用；在非交互或 WSL 环境必须加 `5</dev/null </dev/null`，否则 testssl 会把 fd 5 当 tty 报 tty conflict。
作用：`--quiet` 只输出结论行，`--protocols` 限协议检查，`--standard` 限范围；末尾两个重定向关闭 fd 5 与 stdin。

## sslscan 快速概览

`sslscan --no-colour <TARGET_IP>:<PORT>`
条件：需要一份快速总览（协议开关、Fallback SCSV、重协商、压缩、Heartbleed、套件）时使用。
作用：`--no-colour` 去掉 ANSI 颜色，便于保存与比对。

## 预期输出与失败分支

- `s_client -tls1_2` 连接成功并打印协议与套件；`-tls1_1`、`-tls1_3` 被拒时输出 `tlsv1 alert protocol version`（`SSL alert number 70`），属正常的版本拒绝。
- sslyze 逐版本给出 `Cipher Suites:` 结论，例如 `the server rejected all cipher suites.`、`the server accepted the following ... cipher suites`，并给出 `Forward Secrecy OK - Supported`；证书信息含 `Key Size`、`Issuer`、`Received Chain Order`、`Certificate is NOT Trusted`。
- `Certificate is NOT Trusted` 对公共信任库而言，自签根不在其中属预期；`Received Chain Order: FAILED - Certificate chain out of order!` 则是服务端发送顺序问题。
- testssl 结论行示例：`SSLv2/SSLv3 not offered (OK)`、`TLS 1.2 offered (OK)`、`TLS 1.3 not offered and downgraded to a weaker protocol`；`Anonymous NULL Ciphers (no authentication) offered (NOT ok)` 与 `Obsoleted CBC ciphers ... offered` 属弱配置。
- sslscan 输出各版本 `enabled/disabled`、`TLS Fallback SCSV`、`Heartbleed` 结论与首选套件。
- `testssl: unable to open a socket because of a tty conflict`：忘了 `5</dev/null`，补上重跑。
- `Fatal error: Can't connect to ...`：端口未开或服务已停；先确认 `ss -ltnp` 或 [端口与服务.md](../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/端口与服务.md)。
- TLS1.3 不受支持但 TLS1.2 正常：记录为配置差异，不等于可利用漏洞。

## 对应检测观测

- 同一来源对同一端口循环尝试多个 TLS 版本/套件（sslyze、testssl 的握手风暴）在 TLS 握手日志中表现为大量失败握手，可配合 Suricata/Zeek 记录 `alert protocol version`。
- `sslscan`/`sslyze` 默认 UA 与 TLS 指纹可在 IDS 中检索。

## 来源与许可

- 命令依据 OpenSSL 3.x、sslyze、testssl.sh、sslscan 实测；许可按各自上游仓库（OpenSSL Apache-2.0，sslyze Apache-2.0，testssl GPLv2，sslscan GPLv3）。
- 相关机制：[证书身份与运维](../../../身份权限/证书身份与运维/README.md)
