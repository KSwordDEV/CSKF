# 网络出口 DLP 检测映射

适用系统与版本：Web 代理、NGFW 内容检查与 NDR 观测；Zeek 日志（`http.log`、`files.log`、`conn.log`、`dns.log`）版本 6.x/7.x 字段口径（写卡时按现场 Zeek 版本核对），日志可为 TSV 或 JSON 输出 ｜ 权限与前提：只读访问 Zeek 日志目录或 SIEM 导出 `<ZEEK_LOG_DIR>`；不提取/不还原对象正文，不访问真实敏感文件；仅统计元数据字段 ｜ 完整命令：见 `## 完整命令`（`zeek-cut`/`jq` 对 `http.log`、`files.log`、`conn.log` 的上传量、类型、文件名与分块基线统计） ｜ 预期输出或字段样例：按主机的 POST 次数/请求体字节汇总、大文件类型分布、低字节高次数疑似分块上传、附件类 MIME 外发清单 ｜ 失败或空结果判据：`http.log` 无 `orig_bytes` 字段（该字段在 `conn.log`；`http.log` 用 `request_body_len`/`response_body_len`），按错字段查询会得空结果；TLS 加密流量看不到 HTTP 内容，只有 `conn.log`/`ssl.log` 元数据；分块上传单条记录很小易漏；DNS/QUIC/非标准端口会绕过 HTTP 日志覆盖 ｜ 对应事件与日志字段：Zeek `http.log`（`ts`、`uid`、`id.orig_h`、`method`、`host`、`uri`、`user_agent`、`request_body_len`、`response_body_len`、`status_code`、`orig_fuids`、`orig_mime_types`、`orig_filenames`）；Zeek `files.log`（`fuid`、`tx_hosts`、`rx_hosts`、`conn_uids`、`mime_type`、`filename`、`seen_bytes`、`total_bytes`、`sha256`）；Zeek `conn.log`（`id.orig_h`、`id.resp_h`、`id.resp_p`、`orig_bytes`、`resp_bytes`、`duration`、`proto`） ｜ 来源与许可：Zeek 官方文档与日志字段定义（<https://docs.zeek.org/>，BSD-3-Clause 类许可，按上游）；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-121`，与进攻侧外置通道观测点（`R-EXF-01` 类）互补，并补充 [端点 DLP 策略与事件](端点DLP策略与事件.md) 的网络侧盲区。字段口径同时参考库内 [Zeek 日志](../../网络流量/Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)（`conn.log` 方向与字节）与 [Zeek 日志字段与事件](../../检测响应/检测工程与证据/字段与事件/Zeek日志.md)。本卡为静态核对，未读取真实流量日志。

## 适用系统与版本

- **出口内容检查的三类观测点**：
  1. **正向代理/安全 Web 网关**：记录完整 URL、方法、请求/响应体大小、用户/源地址、上传对象 MIME/文件名与内容分类结果；出站内容检查可在代理处做 DLP 判定（允许/审计/阻断），但自带 TLS 绕行、个人热点、直连出口会绕过。
  2. **NDR/流量镜像（Zeek/Suricata 等）**：旁路观测出口流量，元数据完整度取决于镜像覆盖与 TLS 可见性；Zeek 能把 HTTP 对象写入 `files.log` 并关联 `http.log` 的 `orig_fuids`，但**不解密 TLS**时只能看到连接级字节与 SNI（`ssl.log`），无法看到文件名/正文。
  3. **出口代理/DNS/防火墙日志**：提供目的地、连接时长、字节数、域名与规则命中，适合补足分块上传与长连接外传基线。
- **字段纠正常见坑**：
  - Zeek `http.log` **没有** `orig_bytes` 字段：请求体长度是 `request_body_len`，响应体长度是 `response_body_len`；上传方向字节总量应结合 `conn.log.orig_bytes`（来源到目的）与 HTTP 请求体字段一起看。
  - Zeek `files.log` 有 `mime_type`、`filename`、`seen_bytes`、`total_bytes`、`sha256` 等；`http.log` 中的对象字段是 `orig_fuids`/`orig_filenames`/`orig_mime_types`（请求上传对象）与 `resp_fuids`/`resp_filenames`/`resp_mime_types`（响应下载对象）。
  - HTTP/2、QUIC、WebSocket、非标准端口与直连 443 可能不落 `http.log`；只有 `conn.log` 元数据时，需用字节基线模型补偿。

## 检测映射表

| 观测面 | 字段 | 判据（草稿） | 对应统一字段 | 误报/盲区 |
| --- | --- | --- | --- | --- |
| 单请求大上传 | `http.log`：`method=POST/PUT`、`host`、`uri`、`request_body_len`、`orig_mime_types`、`orig_filenames`、`status_code` | 单请求 `request_body_len >= <LARGE_UPLOAD_BYTES>`（按业务基线定，如 10–50 MB）且目标主机非白名单 | `time`、`actor/id.orig_h`、`object/host+uri`、`action=upload`、`bytes=request_body_len`、`source=http` | 正常文档同步、网盘、备份、代码/镜像发布；需按目标域名与业务白名单排除 |
| 分块/小包高频外传 | `http.log` 聚合：同一 `id.orig_h` + `host` 在时间窗内 POST/PUT 次数、`request_body_len` 总和、平均单包大小、`uri` 模板化 | 时间窗内请求次数 ≥ `<CHUNK_COUNT>` 且总字节 ≥ `<CHUNK_TOTAL_BYTES>`，单包中位数小（如 < 1 MB），持续时长 ≥ `<CHUNK_MINUTES>`，且 `uri` 重复/递增（分片序号） | `time_window`、`actor`、`object`、`action=chunked_upload`、`bytes_total`、`request_count` | 监控日志批量上报、浏览器分片播放/上传、SaaS 自动同步；需按域名/User-Agent 与业务任务白名单 |
| 敏感文件类型外发 | `files.log`：`mime_type`、`filename`、`seen_bytes`/`total_bytes`、`tx_hosts`、`rx_hosts`、`conn_uids` | 外发方向（`tx_hosts` 为内部主机）出现压缩包/文档/数据库导出等类型（如 `application/zip`、`application/x-rar`、`application/pdf`、`text/csv`、`application/vnd.openxmlformats-officedocument.*`，按现场清单）且字节/文件名异常 | `time`、`actor/tx_hosts`、`object/filename`、`action=file_transfer`、`mime_type`、`bytes` | 类型可能被伪造/通用 `application/octet-stream`；文件名可能含敏感信息，展示需脱敏；加密压缩包无法看内容 |
| 长连接大流量外传 | `conn.log`：`id.orig_h`、`id.resp_h`、`id.resp_p`、`proto`、`duration`、`orig_bytes`、`resp_bytes` | 内网主机到外网 `orig_bytes` 超基线（如 30 天 P99 的 5 倍）且 `duration` 长；结合 `dns.log`/`ssl.log` 域名分类 | `time`、`actor`、`object`、`action=egress`、`bytes`、`duration` | 视频会议、云备份、CDN、系统更新；需按目的域名类别与时间窗建立白名单 |
| DLP/代理判定结果 | 代理日志内容分类命中字段（按产品核对） | 代理标记为阻止/审计的敏感内容外发，与 Zeek `uid` 或时间窗关联 | `time`、`actor`、`object`、`action=dlp_match`、`outcome=blocked/allowed`、`policy` | 代理与 Zeek 时钟偏差、NAT 后 IP 复用导致关联错配；应先做时间同步与 NAT 映射 |

## 权限与前提

- 只读访问 `<ZEEK_LOG_DIR>`（Zeek 日志目录，含当前/轮转日志；TSV 默认或 JSON 输出均需确认）。若日志在 SIEM，用只读导出。
- 仅分析元数据，不下载/还原 `files.log` 中引用的文件对象；`filename`/`uri` 可能含个人信息（如带用户名的路径），保存与共享前需脱敏。
- 占位符：`<ZEEK_LOG_DIR>`、`<ZEEK_LOG_PATH>`、`<INTERNAL_CIDR>`、`<LARGE_UPLOAD_BYTES>`、`<CHUNK_COUNT>`、`<CHUNK_TOTAL_BYTES>`、`<CHUNK_MINUTES>`、`<HOST>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

1. 确认日志字段与时间范围（TSV 用 `zeek-cut`，JSON 用 `jq`；现场日志格式二选一）：

```bash
# 查看 http.log 字段名与最近 5 条记录（确认是否存在 request_body_len 等字段）
head -n 10 <ZEEK_LOG_DIR>/http.log
# TSV 示例：提取内部源地址、方法、主机、URI、请求体长度与 MIME
zeek-cut ts id.orig_h method host uri request_body_len status_code orig_mime_types < <ZEEK_LOG_DIR>/http.log |
  head -n 20
# JSON 示例（若 Zeek 配置为 JSON 输出）：等价字段提取
jq -c 'select(.id.orig_h != null) | {ts, orig_h: .["id.orig_h"], method, host, uri, request_body_len, status_code, orig_mime_types}' <ZEEK_LOG_DIR>/http.log | head -n 20
```

2. 大上传与分块上传基线统计（TSV 日志，`awk` 聚合；按内网网段过滤，输出按字节或次数排序）：

```bash
# 单请求大上传 Top 20：方法为 POST/PUT，按 request_body_len 降序；只输出元数据
zeek-cut ts id.orig_h method host uri request_body_len status_code orig_mime_types < <ZEEK_LOG_DIR>/http.log |
awk -F'\t' 'BEGIN{OFS="\t"} $3=="POST" || $3=="PUT" { if ($6+0 >= 10485760) print $1,$2,$3,$4,$5,$6,$7,$8 }' |
sort -t$'\t' -k6,6nr | head -n 20

# 分块上传候选：同一源 IP + host 在 1 小时窗口内 POST/PUT 次数与小包总量
zeek-cut ts id.orig_h method host uri request_body_len < <ZEEK_LOG_DIR>/http.log |
awk -F'\t' 'BEGIN{OFS="\t"} ($3=="POST" || $3=="PUT") && $6+0>0 {
  bucket=int($1/3600); key=$2 SUBSEP $4 SUBSEP bucket;
  cnt[key]++; bytes[key]+=$6+0;
  if (!(key in first)) first[key]=$1; last[key]=$1;
} END {
  for (k in cnt) {
    split(k,a,SUBSEP);
    if (cnt[k] >= 20 && bytes[k] >= 5242880) {
      printf "%s\t%s\t%s\t%d\t%d\t%d\n", a[1], a[2], a[3], cnt[k], bytes[k], last[k]-first[k]+1;
    }
  }
}' | sort -t$'\t' -k5,5nr | head -n 30
```

3. 文件类型与下载方向统计（`files.log` TSV；按 `seen_bytes`/`total_bytes` 排序，文件名脱敏展示）：

```bash
# 统计外发对象（tx_hosts 为内网）中压缩包/文档/导出类型的大小分布
zeek-cut ts fuid tx_hosts rx_hosts mime_type filename seen_bytes total_bytes sha256 < <ZEEK_LOG_DIR>/files.log |
awk -F'\t' 'BEGIN{OFS="\t"}
  $5 ~ /(zip|rar|7z|pdf|csv|spreadsheet|word|octet-stream)/ {
    name=$6; gsub(/.*\//,"",name);
    print $1,$3,$5,name,$7,$8,$9;
  }' | sort -t$'\t' -k6,6nr | head -n 30
```

4. `conn.log` 出口字节基线（按内网主机聚合，用于补 TLS/QUIC 盲区）：

```bash
# 对非 RFC1918 目的地址统计内网主机出站 orig_bytes 总量（示例过滤 10.0.0.0/8，现场按网段调整）
zeek-cut ts id.orig_h id.resp_h id.resp_p proto duration orig_bytes resp_bytes < <ZEEK_LOG_DIR>/conn.log |
awk -F'\t' 'BEGIN{OFS="\t"}
  $2 ~ /^10\./ && $3 !~ /^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)/ {
    total[$2]+=$7+0;
  }
  END { for (h in total) print h,total[h]; }' | sort -t$'\t' -k2,2nr | head -n 20
```

## 预期输出或字段样例

分块上传聚合样例（合成主机与数值，只示意输出列）：

```text
<INTERNAL_HOST>\t<EXTERNAL_HOST>\t<HOUR_BUCKET>\t<REQ_COUNT>\t<TOTAL_BYTES>\t<SPAN_SECONDS>
```

`files.log` 外发对象样例（元数据，文件名已脱敏）：

```text
1750000000.000000\t<FUID>\t<INTERNAL_HOST>\t<EXTERNAL_HOST>\tapplication/zip\t<REDACTED_FILENAME>.zip\t1048576\t4194304\t<SHA256>
```

代理/Zeek 聚合告警样例字段：

```json
{
  "actor": "<INTERNAL_HOST>",
  "object": "<EXTERNAL_HOST>",
  "action": "chunked_upload",
  "request_count": 48,
  "bytes_total": 15728640,
  "span_seconds": 900,
  "baseline_ratio": 6.2,
  "allowlisted": false
}
```

## 失败或空结果判据

- 查询 `http.log` 的 `orig_bytes` 得到空列/报错：字段名用错；`http.log` 用 `request_body_len`/`response_body_len`，`orig_bytes` 在 `conn.log`。修正后再统计。
- `http.log` 为空或记录稀疏：检查 Mir 镜像是否只采了连接级日志、Zeek 是否未加载 `HTTP` 解析器、是否几乎全是 TLS/QUIC 直连；此时只能依赖 `conn.log`/`ssl.log`/代理日志，须在结论中写明「无内容可见性」。
- `files.log` 无记录：Zeek 文件分析需启用 `FileExtract`/`Files` 分析框架与对应 MIME 识别；加密流量和未识别协议不会出现文件对象。
- 分块上传阈值告警大量误报：先用 2–4 周历史数据建立按目的域名/业务系统的基线，排除备份、日志采集、代码制品库、视频会议等；对 `request_body_len` 为 0 或缺失的记录（如 chunked transfer 未解析）不能计入小包证据，需结合 `conn.log` 字节。
- 时间窗与轮转：`ts` 为 Unix 时间戳（通常 UTC），与代理本地时间对比前先统一时区；日志轮转/缺口期间的空窗不能视为无外传。
- NAT/共享出口：多个终端经同一出口 IP 时，Zeek 侧只能定位到出口/NAT 前地址，需结合代理认证用户与 NAT 映射表定位到主机/用户。

## 对应事件与日志字段

| 来源与占位 | 事件/字段 | 用途 | 注意点 |
| --- | --- | --- | --- |
| Zeek `http.log` `<ZEEK_LOG_PATH>` | `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`method`、`host`、`uri`、`user_agent`、`request_body_len`、`response_body_len`、`status_code`、`orig_fuids`、`orig_filenames`、`orig_mime_types`、`resp_fuids`、`resp_filenames`、`resp_mime_types` | 单请求上传、分块上传、敏感 URI/附件名发现 | `orig_bytes` 不在此文件；`uri`/文件名可能含敏感信息，展示前脱敏 |
| Zeek `files.log` `<ZEEK_LOG_PATH>` | `ts`、`fuid`、`tx_hosts`、`rx_hosts`、`conn_uids`、`source`、`mime_type`、`filename`、`seen_bytes`、`total_bytes`、`missing_bytes`、`overflow_bytes`、`timedout`、`sha256` | 外发/下载对象类型、大小、哈希去重 | `tx_hosts` 为发送方；`content_gap`/`missing_bytes>0` 表示未完整看到内容，不能据此断言内容类型 |
| Zeek `conn.log` `<ZEEK_LOG_PATH>` | `ts`、`uid`、`id.orig_h`、`id.resp_h`、`id.resp_p`、`proto`、`service`、`duration`、`orig_bytes`、`resp_bytes`、`conn_state` | TLS/QUIC/非标准端口字节基线与盲区补偿 | 方向按 `id.orig_h`→`id.resp_h` 理解；NAT 后地址会失真 |
| Zeek `ssl.log` / `dns.log` `<ZEEK_LOG_PATH>` | `server_name`、`id.resp_h`、`query`、`answers`（按版本字段核对） | 目的地域名分类、加密外联与 DNS 隧道辅助判断 | TLS 不解密时看不到正文；SNI 可被 ECH 隐藏（若启用） |
| 代理/网关 DLP 日志 `<LOG_PATH>` | 用户、源 IP、URL、方法、上传字节、内容分类/策略命中、动作（allow/block/audit） | 与 Zeek 元数据关联补充身份与策略上下文 | 字段名随产品不同；先做时钟同步与 NAT 关联 |
| SIEM 聚合结果 | 规则 ID、时间窗、聚合键、基线比值、白名单标记 | 告警与误报调优 | 规则初版应影子运行，记录白名单依据 |

规则方向（文档核对级，未在真实出口流量上实测）：

1. **分块小包长时上传**：按 `id.orig_h` + `host` 1 小时窗聚合 POST/PUT，满足次数/总字节/时长阈值且单包中位数低、URI 呈分片序号模式；需排除对象存储分片上传、浏览器大文件分片、备份任务。
2. **压缩/加密文件外发突增**：`files.log` 中 `mime_type` 为压缩或加密容器、`seen_bytes`/`total_bytes` 超主机 30 天基线 P99；常见误报为设计稿/日志包上传，需结合目标域名信誉与业务白名单。
3. **大流量长连接到非业务目的地**：`conn.log.orig_bytes` 超基线且 `duration` 长，目的地址不在批准 SaaS/业务清单；CDN/视频/更新服务需按域名类别排除。
4. **代理判定与旁路不一致**：代理显示 allow 但旁路观测到 DLP 标记对象外发，或 Zeek 有大流量而代理无对应记录，提示直连出口/NAT/时钟偏差，先核查可见性覆盖。

## 来源与许可

- Zeek 官方文档与日志字段参考：<https://docs.zeek.org/components/logs/>（`http.log`、`files.log`、`conn.log` 字段定义；Zeek 以 BSD-3-Clause 类许可发布，按上游许可）；库内相关材料：[Zeek 日志字段与事件](../../检测响应/检测工程与证据/字段与事件/Zeek日志.md)、[读取 Zeek conn.log 的方向、字节与缺口字段](../../网络流量/Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)、[Zeek协议日志与日志框架](../../参考资料/来源说明/Zeek协议日志与日志框架.md)。
- 工具文档：`zeek-cut`（Zeek 发行包附带）与 `jq`（<https://jqlang.github.io/jq/>，MIT/CC 按上游）；`awk`/`sort`/`head` 按 POSIX/各发行版许可。
- 取得时间与版本：2026-12-24；按 Zeek 字段定义与常见代理/NDR 能力静态核对，未读取真实流量日志，未执行命令，阈值均为占位示例，部署前需按现场基线确定。
- 许可：本卡自写正文、映射与命令片段采用 MIT；Zeek 文档与第三方工具沿用各自许可。适用条件：授权网络出口/隔离实验环境中的只读流量日志分析与规则设计。
- 证据状态：文档核对
