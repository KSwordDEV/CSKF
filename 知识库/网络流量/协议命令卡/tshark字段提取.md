# tshark 提取字段（R-PROTO-05）

- 适用系统与版本：Linux；实测 TShark 4.6.9（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：pcap 文件；字段名来自 `tshark -G fields` 或 Wireshark 显示过滤器文档。
- 占位符：`<PCAP>`、`<OUT.csv>`、`<OUT.json>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run3.txt` 第 17–60 行、第 147–176 行、第 467–476 行；`raw/run7.txt` 第 32–52 行）。

## 提取 HTTP 字段并导出 CSV

```bash
# -T fields 逐字段输出；-E header=y 打印表头，-E separator=, 用逗号分隔
tshark -r <PCAP> -Y 'http.request' -T fields -E header=y -E separator=, \
  -e frame.number -e ip.src -e ip.dst -e tcp.srcport -e tcp.dstport \
  -e http.request.method -e http.host -e http.request.uri > <OUT.csv>
```

实测 `http_requests.csv`（`run7.txt:36-42`）：

```text
frame.number,ip.src,ip.dst,tcp.srcport,tcp.dstport,http.request.method,http.host,http.request.uri
4,127.0.0.1,127.0.0.1,56202,18080,GET,127.0.0.1:18080,/
14,127.0.0.1,127.0.0.1,56204,18080,GET,127.0.0.1:18080,/api
24,127.0.0.1,127.0.0.1,56212,18080,GET,127.0.0.1:18080,/admin
44,127.0.0.1,127.0.0.1,56226,18080,POST,127.0.0.1:18080,/api
100,127.0.0.1,127.0.0.1,45070,18081,GET,127.0.0.1:18081,/ws
```

请求与响应成对时，用 `http.request` 与 `http.response` 两遍过滤再按 URI 关联，或用 `http.response.code` 判读状态（`run3.txt:17-29`：`/admin` 返回 403、`/api` 返回 200、`/ws` 返回 101）。

## DNS / TLS / SMB 字段

```bash
# DNS：查询名、类型、是否应答、地址
tshark -r <PCAP> -Y 'dns' -T fields -e frame.number -e frame.time_epoch -e ip.src \
  -e dns.flags.response -e dns.qry.name -e dns.qry.type -e dns.a
# TLS：SNI 与握手类型（ClientHello = 1）
tshark -r <PCAP> -Y 'tls.handshake.extensions_server_name' -T fields \
  -e frame.number -e tls.handshake.extensions_server_name -e tls.handshake.type
# SMB2：命令号（3=TreeConnect、5=Create、11=Write 等）
tshark -r <PCAP> -Y 'smb2' -T fields -e frame.number -e ip.src -e ip.dst -e smb2.cmd -e smb2.tree
```

实测：`dns.qry.type` 数值 1=A、15=MX、16=TXT、33=SRV，`dns.flags.response` 为 False/True（`run3.txt:30-44`）；SMB2 帧含 `smb2.cmd=5` 且 `smb2.tree=srvsvc`（`run3.txt:48-60`）；无 SNI 的抓包里 `tls.handshake.extensions_server_name` 列为空（`run3.txt:45-47`）——curl 直接连 IP 未发 SNI，改用域名连接后会看到（`run6b.txt:39-42` 见 `lab.local`/`wrong.local`）。

## JSON / EK 输出

```bash
# -T json 输出每条包完整分层结构（体积大，适合程序解析）
tshark -r <PCAP> -Y 'http.request' -c 1 -T json
# -T ek 输出 Elasticsearch bulk 格式（每行两个 JSON：action + document）
tshark -r <PCAP> -Y 'dns' -T ek | head -4
```

实测（`run3.txt:147-176`、`run7.txt:85-97`）：JSON 含 `"_index": "packets-2026-12-21"` 与 `frame.time`；EK 为 `{"index":{"_index":"packets-2026-12-21"}}` 后跟文档，字段名带下划线（`dns_dns_qry_name`）。

## 时间格式

```bash
# -t ad 绝对日期时间；-t ud UTC；-t r 相对首包秒数
tshark -r <PCAP> -t ad -c 2
# 机器可读用 epoch 字段（秒+纳秒）
tshark -r <PCAP> -T fields -e frame.number -e frame.time_epoch
```

实测 `frame.time_epoch` 示例 `1797875837.171629000`（`run3.txt:30-44`）；`-t ad` 打印带时区的本地时间，跨时区对齐时优先用 epoch/UTC。

## 失败输出与下一分支

- 输出整列为空 → 该包没有这个字段（例如未发 SNI 或不是 HTTP），先用 `-Y` 收窄再提。
- `tshark: ... is not a valid display filter` 或字段名报错 → `tshark -G fields | grep -i <关键字>` 确认字段全名。
- 输出带 `Running as user "root" ...` 或 SSH 量子密钥的 WARNING 噪声在 stderr，写重定向时用 `2>/dev/null` 或单独存日志。
- 需要提取会话文本或导出对象见 [流跟踪与重组.md](流跟踪与重组.md)。

## 对应检测观测

- HTTP Host/URI、DNS 查询名、TLS SNI 是明文可见的元数据；把这些字段进列管（SIEM 或表格）是网络侧检测的基本盘。
- TLS SNI 与 HTTP Host 不一致属于可疑信号，可对同一条流的两个字段做交叉比对。

## 来源与许可

- 命令来自 TShark 4.6.9 实测与 `man tshark`；Wireshark 为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261226/raw/run3.txt` 与 `raw/run7.txt`（本地）。
