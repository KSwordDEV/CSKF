# Zeek 日志关联（R-PROTO-10）

- 适用系统与版本：Zeek 5.x（离线/实时）；`zeek-cut` 随包提供。
- 前提：已有一套 Zeek 日志（`conn.log` 等），以及能按列过滤的 awk/zgrep。
- 占位符：`<LOGDIR>`、`<UID>`、`<TSV>`。
- 证据状态：文档核对（本机未装 Zeek；日志字段名按 5.x 文档核对，`raw/run7.txt:120-127` 记录安装失败）。

## 用 uid 关联 conn 与协议日志

```bash
# 先取一条 conn.log 的 uid 和五元组
zeek-cut ts uid id.orig_h id.orig_p id.resp_h id.resp_p proto service duration orig_bytes resp_bytes conn_state < conn.log | head
# 用同一个 uid 去 http/dns/ssl 日志里找对应记录
UID='<UID>'
grep -F "$UID" http.log dns.log ssl.log smb_files.log ssh.log
# 只取关联到该 uid 的 HTTP 请求
awk -F'\t' -v u="$UID" '!/^#/ && $2==u {print $4,$5,$9,$10}' http.log
```

判读：Zeek 的 `conn.log` 每行是一个连接，字段位置是 `ts uid id.orig_h id.orig_p id.resp_h id.resp_p proto service`（按 `#fields` 头确认，版本间可能增列）；应始终用 `zeek-cut` 或读 `#fields` 头列名，不要硬编码列序号。

## 按端口与服务类型切分

```bash
# 当天所有 443 连接的流向与状态
zeek-cut id.orig_h id.resp_h conn_state duration < conn.log | awk '$1 ~ /443$/ {print}' | head
# 只看 DNS 查询并找出 NXDOMAIN（rcode_name）
zeek-cut query qtype_name rcode_name answers < dns.log | awk -F'\t' '$3=="NXDOMAIN" {print $1}'
# TLS 证书主体与 SNI
zeek-cut server_name subject issuer < ssl.log | head
# 只看 SSH 连接与版本
zeek-cut id.orig_h id.resp_h client server auth_success < ssh.log | head
```

## 时间窗关联与统计

```bash
# 只看某个时间窗口内的连接（ts 是 Unix epoch，秒精度带小数）
zeek-cut ts id.orig_h id.resp_h orig_bytes resp_bytes < conn.log \
  | awk '$1 >= 1766000000 && $1 <= 1766003600 {print}'
# 统计每个源 IP 新建连接数，排序取 Top 20（可能表示扫描/爆破）
zeek-cut id.orig_h < conn.log | sort | uniq -c | sort -rn | head -20
# 统计每个目的端口的连接峰值
zeek-cut id.resp_p < conn.log | sort | uniq -c | sort -rn | head -20
# 按 uid 把 conn 上某个连接的字节数 join 到 http 日志，找出大响应下载
join -1 2 -2 2 <(zeek-cut uid orig_bytes resp_bytes < conn.log | sort -k1) \
  <(zeek-cut uid method host uri < http.log | sort -k1) | head
```

判读：`conn.log` 的 `orig_bytes`/`resp_bytes` 是该连接双向总字节数；`http.log` 的 `request_body_len`/`response_body_len` 是按请求粒度。二者差值可用作隧道流量线索。

## 失败输出与下一分支

- `zeek-cut` 报 `too many columns` 或列错位 → 日志被截断或 `#fields` 与内容不一致；直接用 awk 按 `#fields` 解析。
- `grep uid` 找不到对应记录 → 该协议日志可能未加载对应脚本（默认站点脚本才会记录 http/dns/ssl/smb）。
- `join` 结果为空 → 两边排序键不一致（uid 不含空格，注意 `sort -k1,1`）。
- 需要从 pcap 重建这些日志见 [Zeek运行.md](Zeek运行.md)。

## 对应检测观测

- 短时间窗口内大量 `conn_state=S0` 且目的端口递增 → 端口扫描；同源多小时段多个端口连接 → 也可能是正常客户端。
- `dns.log` 的 `query` 高频长域名（随机子域）与 NXDOMAIN 比例，是 DNS 隧道的观测特征。
- `ssl.log` 的 `ja3` 指纹在不同主机间请求同一服务但指纹不同，可作腻用客户端检出线索。

## 来源与许可

- 字段与命令来自 Zeek 5.x 文档（`zeek-cut`、日志字段表）；Zeek 为 BSD-3-Clause。
- 测试环境记录在 `work/redteam/lab-20261226/raw/run7.txt`（本地）。
