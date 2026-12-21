# TLS 配置检查（R-CRY-07）

- 适用系统与版本：Linux/macOS；实测 OpenSSL 3.6.5、sslyze、testssl 3.2.4、sslscan 2.1.5（Kali Rolling 2026.3，WSL2）。
- 前提：目标 TLS 端口可达且已获授权；测试对象为靶场 `openssl s_server`。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw4.txt` 第 51–72 行；`raw5.txt` 第 4–28 行；`raw6.txt` 第 4–55 行；`raw10.txt` 第 23–53 行）。

靶场：`s_server -accept 127.0.0.1:9443 -cert srv.pem -key srv.key -cert_chain chain.pem -www -tls1_2`，只支持 TLS1.2。

## s_client 指定版本与套件

```bash
# 只允许 TLS1.2 并指定一个套件，确认服务端是否接受该套件
openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -tls1_2 -cipher ECDHE-RSA-AES256-GCM-SHA384
# 只允许 TLS1.1，观察被拒时的告警
openssl s_client -connect <TARGET_IP>:<TARGET_PORT> -tls1_1
# 列本机支持的套件，粗筛弱算法与无认证套件
openssl ciphers -v 'HIGH:!aNULL:!MD5'
```

实测：`-tls1_2` 连接成功；`-tls1_1` 报 `tlsv1 alert protocol version`（`SSL alert number 70`）；`-tls1_3` 同样被拒。

## sslyze 全版本与套件概览

```bash
# --tlsv1_3/--tlsv1_2/--tlsv1_1 逐版本探测；--certinfo 校验证书链与各信任库
sslyze --tlsv1_3 --tlsv1_2 --tlsv1_1 --certinfo <TARGET_IP>:<TARGET_PORT>
```

实测：

```text
TLS 1.0 Cipher Suites:
  Attempted to connect using 80 cipher suites; the server rejected all cipher suites.
TLS 1.1 Cipher Suites:
  Attempted to connect using 80 cipher suites; the server rejected all cipher suites.
TLS 1.2 Cipher Suites:
  The server accepted the following 57 cipher suites:
Forward Secrecy  OK - Supported
```

证书信息里实测显示 `Key Size: 2048`、`Issuer: Lab Root CA`、`Received Chain Order: FAILED - Certificate chain out of order!`、`Certificate is NOT Trusted`（对公共信任库而言，自签根不在其中属预期）。

## testssl.sh 协议与套件分类

```bash
# --quiet 只输出结论行；--protocols 与 --standard 限范围
# 末尾的 5</dev/null 与 </dev/null 关掉 fd 5 和 stdin：testssl.sh 在非交互/WSL 下会把 fd 5 当 tty，否则报 tty conflict
testssl --quiet --protocols --standard <TARGET_IP>:<TARGET_PORT> 5</dev/null </dev/null
```

实测输出：

```text
SSLv2      not offered (OK)
SSLv3      not offered (OK)
TLS 1      not offered
TLS 1.1    not offered
TLS 1.2    offered (OK)
TLS 1.3    not offered and downgraded to a weaker protocol
Anonymous NULL Ciphers (no authentication)  offered (NOT ok)
Obsoleted CBC ciphers (AES, ARIA etc.)      offered
```

判读：`Anonymous NULL Ciphers offered (NOT ok)` 表示服务端接受无身份认证的匿名套件，是弱配置；`TLS 1.3 not offered and downgraded` 说明不支持 1.3、会降到 1.2。WSL 下 testssl 还会打印 `testssl: line 20939: 127.0.0.1:0: command not found`，属于脚本在 WSL 分支的无害噪声，不影响结论。

## sslscan 快速概览

```bash
# --no-colour 去掉 ANSI 颜色；输出协议开关、Fallback SCSV、重协商、压缩、Heartbleed 与套件
sslscan --no-colour <TARGET_IP>:<TARGET_PORT>
```

实测：版本 2.1.5；`TLSv1.0/TLSv1.1/TLSv1.3 disabled`、`TLSv1.2 enabled`；`TLS Fallback SCSV: Server supports`；`Heartbleed: TLSv1.2 not vulnerable to heartbleed`；首选套件 `ECDHE-RSA-AES256-GCM-SHA384`。

## 失败输出与下一分支

- `testssl: unable to open a socket because of a tty conflict`：忘了 `5</dev/null`，补上重跑。
- `Fatal error: Can't connect to ...`：端口未开或服务已停；先确认 `ss -ltnp` 或 [端口与服务.md](../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/端口与服务.md)。
- `sslyze` 报 `Certificate chain out of order`：服务端发送顺序有误（应先叶子后中间），在报告里单列配置问题。
- TLS1.3 不受支持但 TLS1.2 正常：记录为配置差异，不等于可利用漏洞。

## 对应检测观测

- 同一来源对同一端口循环尝试多个 TLS 版本/套件（sslyze、testssl 的握手风暴）在 TLS 握手日志中表现为大量失败握手，可配合 Suricata/Zeek 记录 `alert protocol version`。
- `sslscan`/`sslyze` 默认 UA 与 TLS 指纹可在 IDS 中检索。

## 来源与许可

- 四个工具均在 Kali Rolling 2026.3 实测；许可按各自上游仓库（OpenSSL Apache-2.0，sslyze Apache-2.0，testssl GPLv2，sslscan GPLv3）。
- 相关机制：[证书身份与运维](../../../身份权限/证书身份与运维/README.md)
