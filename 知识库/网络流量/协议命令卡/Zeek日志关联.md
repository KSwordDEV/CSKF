# Zeek 日志关联（R-PROTO-10）

- 服务：Zeek 日志（conn/http/dns/ssl/ssh 等） ｜ 端口：— ｜ 动作：用 uid、端口与时间窗关联并统计日志 ｜ 工具：`zeek-cut`、`grep`、`awk`、`sort`、`uniq`、`join` ｜ 适用系统与版本：Linux，Zeek 5.x（`zeek-cut` 随包提供） ｜ 前提：已有一组 Zeek 日志（`conn.log`、`http.log` 等），通常位于日志目录内执行 ｜ 占位符：`<UID>` ｜ 证据状态：文档核对

## 用 uid 关联 conn 与协议日志

`zeek-cut ts uid id.orig_h id.orig_p id.resp_h id.resp_p proto service duration orig_bytes resp_bytes conn_state < conn.log | head`
条件：需要先取几条 conn.log 记录并确认 uid 与五元组时使用。
作用：`zeek-cut` 按 `#fields` 列名取列并输出 TSV，`head` 只看前几行。
`UID='<UID>'`
条件：选定要关联的那条连接的 uid 后使用。
作用：把 uid 存进 shell 变量，供后续 `grep`/`awk` 复用。
`grep -F "$UID" http.log dns.log ssl.log smb_files.log ssh.log`
条件：已拿到 uid、需要在各协议日志中找对应记录时使用。
作用：`-F` 按固定字符串匹配（避免 uid 中被当作正则的字符），多个日志文件逐个搜索。
`awk -F'\t' -v u="$UID" '!/^#/ && $2==u {print $4,$5,$9,$10}' http.log`
条件：只需要该 uid 对应的 HTTP 请求字段时使用。
作用：`-F'\t'` 以制表符分列，`-v u=` 传入 uid 变量，`!/^#/` 跳过 `#` 头行，`$2==u` 匹配 uid 列后打印第 4、5、9、10 列。

判读：`conn.log` 每行是一个连接，字段位置是 `ts uid id.orig_h id.orig_p id.resp_h id.resp_p proto service ...`（按 `#fields` 头确认，版本间可能增列）；应始终用 `zeek-cut` 或读 `#fields` 头列名，不要硬编码列序号。

## 按端口与服务类型切分

`zeek-cut id.orig_h id.resp_h id.resp_p conn_state duration < conn.log | awk '$3 == 443 {print}' | head`
条件：需要筛选目的端口为 443 的连接并看流向与状态时使用。
作用：把 `id.resp_p` 放在第 3 列，`awk '$3 == 443'` 按目的端口过滤，`head` 只看前几行（端口 443 可换成实际关注端口）。
`zeek-cut query qtype_name rcode_name answers < dns.log | awk -F'\t' '$3=="NXDOMAIN" {print $1}'`
条件：只看 DNS 查询并筛出 NXDOMAIN 时使用。
作用：`$3=="NXDOMAIN"` 匹配 `rcode_name` 列，`{print $1}` 只打印查询名 `query`。
`zeek-cut server_name subject issuer < ssl.log | head`
条件：查看 TLS 连接的 SNI 与证书主体/签发者时使用。
作用：一次输出三列，`head` 看前几行。
`zeek-cut id.orig_h id.resp_h client server auth_success < ssh.log | head`
条件：查看 SSH 连接、客户端/服务端版本与认证结果时使用。
作用：列出来源、目的、`client`/`server` 版本串与 `auth_success` 布尔值。

## 时间窗关联与统计

`zeek-cut ts id.orig_h id.resp_h orig_bytes resp_bytes < conn.log | awk '$1 >= 1766000000 && $1 <= 1766003600 {print}'`
条件：需要截取某个时间窗口内的连接时使用。
作用：`ts` 是 Unix epoch（秒，带小数）；`awk` 按起止 epoch 比较，示例数值仅为约 1 小时的区间，按实际时间替换。
`zeek-cut id.orig_h < conn.log | sort | uniq -c | sort -rn | head -20`
条件：统计每个源 IP 新建连接数、找扫描/爆破嫌疑时使用。
作用：`sort | uniq -c` 计数，`sort -rn` 按次数降序，`head -20` 取 Top 20。
`zeek-cut id.resp_p < conn.log | sort | uniq -c | sort -rn | head -20`
条件：统计目的端口的连接峰值时使用。
作用：同上，按目的端口聚合。
`join -1 1 -2 1 <(zeek-cut uid orig_bytes resp_bytes < conn.log | sort -k1,1) <(zeek-cut uid method host uri < http.log | sort -k1,1) | head`
条件：需要按 uid 把 conn 的字节数与 http 请求字段并到一起时使用。
作用：`-1 1 -2 1` 指定两侧都以第 1 列（uid）为连接键，进程替换给 `join` 传入两个已按 uid 排序（`sort -k1,1`）的流。

判读：`conn.log` 的 `orig_bytes`/`resp_bytes` 是该连接双向总字节数；`http.log` 的 `request_body_len`/`response_body_len` 是按请求粒度。二者差值可用作隧道流量线索。

## 预期输出与失败分支

- `zeek-cut` 报 `too many columns` 或列错位 → 日志被截断或 `#fields` 与内容不一致；直接用 awk 按 `#fields` 解析。
- `grep uid` 找不到对应记录 → 该协议日志可能未加载对应脚本（默认站点脚本才会记录 http/dns/ssl/smb）。
- `join` 结果为空 → 两边排序键不一致或连接键列号写错（uid 不含空格，注意 `sort -k1,1` 与 `-1 1 -2 1` 对应）。
- 需要从 pcap 重建这些日志见 [Zeek运行.md](Zeek运行.md)。

## 对应检测观测

- 短时间窗口内大量 `conn_state=S0` 且目的端口递增 → 端口扫描；同源多小时段多个端口连接 → 也可能是正常客户端。
- `dns.log` 的 `query` 高频长域名（随机子域）与 NXDOMAIN 比例，是 DNS 隧道的观测特征。
- `ssl.log` 的 `ja3` 指纹在不同主机间请求同一服务但指纹不同，可作异常客户端检出线索。

## 来源与许可

- 字段与命令来自 Zeek 5.x 文档（`zeek-cut`、日志字段表）；Zeek 为 BSD-3-Clause；卡片为项目补写，MIT 许可。
