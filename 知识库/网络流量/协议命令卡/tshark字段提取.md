# tshark 提取字段（R-PROTO-05）

- 服务：tshark 字段提取 ｜ 端口：— ｜ 动作：按显示过滤器提取 HTTP/DNS/TLS/SMB 字段并导出 CSV/JSON/EK ｜ 工具：`tshark` ｜ 适用系统与版本：Linux，TShark 4.2–4.6 ｜ 前提：可读的 pcap；字段名来自 `tshark -G fields` 或 Wireshark 显示过滤器文档 ｜ 占位符：`<PCAP>`、`<OUT.csv>` ｜ 证据状态：靶场实测

## 提取 HTTP 字段并导出 CSV

`tshark -r <PCAP> -Y 'http.request' -T fields -E header=y -E separator=, -e frame.number -e ip.src -e ip.dst -e tcp.srcport -e tcp.dstport -e http.request.method -e http.host -e http.request.uri > <OUT.csv>`
条件：需要把 HTTP 请求元数据导出成 CSV 时使用。
作用：`-Y 'http.request'` 只留请求，`-T fields` 逐字段输出，`-E header=y` 打印表头，`-E separator=,` 用逗号分隔，各 `-e` 指定输出字段，`> <OUT.csv>` 写入文件。

判读：CSV 表头与 `-e` 顺序一致，如 `frame.number,ip.src,ip.dst,tcp.srcport,tcp.dstport,http.request.method,http.host,http.request.uri`。请求与响应成对时，用 `http.request` 与 `http.response` 两遍过滤再按 URI 关联，或用 `http.response.code` 判读状态（常见如 `/admin` 返回 403、`/api` 返回 200、`/ws` 返回 101）。

## DNS / TLS / SMB 字段

`tshark -r <PCAP> -Y 'dns' -T fields -e frame.number -e frame.time_epoch -e ip.src -e dns.flags.response -e dns.qry.name -e dns.qry.type -e dns.a`
条件：需要提取 DNS 查询名、类型、是否应答与地址时使用。
作用：逐字段输出帧号、epoch 时间、源地址、响应标志、查询名、查询类型与 A 记录地址。
`tshark -r <PCAP> -Y 'tls.handshake.extensions_server_name' -T fields -e frame.number -e tls.handshake.extensions_server_name -e tls.handshake.type`
条件：需要提取 TLS SNI 与握手类型时使用。
作用：只保留带 SNI 扩展的握手包，输出帧号、SNI 与握手类型（ClientHello = 1）。
`tshark -r <PCAP> -Y 'smb2' -T fields -e frame.number -e ip.src -e ip.dst -e smb2.cmd -e smb2.tree`
条件：需要查看 pcap 中 SMB2 命令号与树连接时使用。
作用：`smb2.cmd` 为命令号（3=TreeConnect、5=Create、11=Write 等），`smb2.tree` 为 TreeConnect 的共享名。

判读：`dns.qry.type` 数值 1=A、15=MX、16=TXT、33=SRV，`dns.flags.response` 为 False/True；SMB2 帧可见 `smb2.cmd=5` 且 `smb2.tree=srvsvc`；无 SNI 的抓包里 `tls.handshake.extensions_server_name` 列为空——客户端直接用 IP 连接时不发 SNI，改用域名（或 `--resolve`）连接后会看到。

## JSON / EK 输出

`tshark -r <PCAP> -Y 'http.request' -c 1 -T json`
条件：需要每条包完整分层结构、交给程序解析时使用。
作用：`-T json` 输出完整 JSON 结构（体积大），`-c 1` 只输出第一条匹配。
`tshark -r <PCAP> -Y 'dns' -T ek | head -4`
条件：需要导入 Elasticsearch（bulk 格式）时使用。
作用：`-T ek` 每行输出两个 JSON（index action + document），字段名中的点换成下划线（如 `dns_dns_qry_name`），`head -4` 看前 4 行。

判读：JSON 输出含 `"_index": "packets-<日期>"` 与 `frame.time` 等字段；EK 首行为 `{"index":{"_index":"packets-<日期>"}}` 后跟文档行。

## 时间格式

`tshark -r <PCAP> -t ad -c 2`
条件：需要绝对日期时间输出时使用。
作用：`-t ad` 以绝对日期时间显示（`-t ud` 为 UTC，`-t r` 为相对首包秒数），`-c 2` 只看前两包。
`tshark -r <PCAP> -T fields -e frame.number -e frame.time_epoch`
条件：需要机器可读时间戳时使用。
作用：`frame.time_epoch` 为 Unix epoch（秒+纳秒），跨时区对齐时优先用 epoch/UTC。

## 失败输出与下一分支

- 输出整列为空 → 该包没有这个字段（例如未发 SNI 或不是 HTTP），先用 `-Y` 收窄再提。
- `tshark: ... is not a valid display filter` 或字段名报错 → 用 `tshark -G fields` 过滤关键字确认字段全名。
- 输出带 `Running as user "root" ...` 之类的 WARNING 噪声在 stderr，写重定向时用 `2>/dev/null` 或单独存日志。
- 需要提取会话文本或导出对象见 [流跟踪与重组.md](流跟踪与重组.md)。

## 对应检测观测

- HTTP Host/URI、DNS 查询名、TLS SNI 是明文可见的元数据；把这些字段进列管（SIEM 或表格）是网络侧检测的基本盘。
- TLS SNI 与 HTTP Host 不一致属于可疑信号，可对同一条流的两个字段做交叉比对。

## 来源与许可

- 命令来自 TShark 4.6.x 实测与 `man tshark`；Wireshark 为 GPL-2.0；卡片为项目补写，MIT 许可。
