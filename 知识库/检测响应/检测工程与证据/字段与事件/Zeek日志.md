# Zeek 日志字段表

适用系统与版本：Zeek 5.x–7.x（含原 Bro 命名时代起的核心 `uid`/五元组字段结构），日志读取工具 `zeek-cut`（随 Zeek 发行）、Python 3 标准库 ｜ 权限与前提：对 Zeek 日志输出目录（典型 `/usr/local/zeek/logs/current` 或归档目录 `YYYY-MM-DD/`）有读权限；离线分析已有 `.log`/`.log.gz` 文件，不需要启动抓包进程 ｜ 完整命令：`zeek-cut <字段1> <字段2> < conn.log`、读取文件头 `#fields` 与 `#types` 列名行后用 Python `csv`（TSV 分隔）按列名解析 ｜ 预期输出或字段样例：`conn.log` 行含 `ts uid id.orig_h id.orig_p id.resp_h id.resp_p proto service duration orig_bytes resp_bytes conn_state`；`http.log` 含 `uid host uri method status_code` ｜ 失败或空结果判据：`zeek-cut` 报列名不存在（字段随版本/脚本变化）或文件为空；协议日志缺失多因 Zeek 未加载对应脚本、加密流量无法解密或 `conn_state` 只有半截连接 ｜ 对应事件与日志字段：Zeek 不使用 Windows 数字 `<EVENT_ID>`，以日志文件名/`#path`（`conn`、`http`、`dns` 等）标识类型；核心关联键 `uid`、文件 `fuid`、`community_id`（若启用）与五元组+时间窗；日志路径占位 `<LOG_PATH>` ｜ 来源与许可：Zeek 官方文档（Zeek Project），2026-12-24 取得，BSD-3-Clause（文档与软件按上游许可）；项目补写部分 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

- 格式：本文描述 Zeek 默认 TSV（制表符分隔）日志格式；若部署时设置了 `Log::default_json_streams=T`（或 `redef Log::default_json_streams = T;`），输出为 JSON Lines（每行一个 JSON 对象，没有 `#fields` 头，嵌套字段以 `.` 展开或子对象形式输出，具体以实际文件首行为准）。解析前先看首行：以 `#` 开头为 TSV 头，以 `{` 开头为 JSON。
- 版本差异：核心五元组与 `uid` 跨 4.x–7.x 稳定；SMB 日志在较新 Zeek（Zeek 4+ 重构后）拆为 `smb_mapping.log`、`smb_files.log`、`smb_commands.log` 等，老文档里的 `smb.log` 在旧版对应较宽汇总。字段顺序可能随版本增列，**永远按 `#fields` 头列名解析，不硬编码第几列**。下文列出的具体字段在部分版本中可能不记录或新增其他列，落查询前用第 1 节命令打印目标文件 `#fields`。
- 占位符：`<LOG_PATH>`（Zeek 日志文件或目录路径占位，如 `<LOG_DIR>/conn.log`）、`<UID>`、`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<HOSTNAME>`、`<EVENT_ID>`（Zeek 无数字 `<EVENT_ID>`，对应标识是日志类型/`#path` 值，详见对应事件与日志字段节）。

## 权限与前提

- 权限：只读访问 Zeek 输出文件。若直接在线读取 `logs/current` 目录，文件正在被 Zeek 追加写入（未轮转完成），末尾一行可能未写完（半行）；离线取证优先用已轮转的归档文件（`logs/YYYY-MM-DD/*.log.gz`）或先复制副本到分析目录再解析，避免半行导致 JSON/TSV 解析报错。
- 脚本与策略前提（看不到某协议日志不等于网络中无该协议）：
  * Zeek 只记录已加载脚本与启用分析器覆盖的协议。`http.log`、`dns.log`、`ssl.log`（或新名 `tls.log`/`ssl.log` 并存期）、`ssh.log` 等由默认站点策略（`local.zeek` 引入的默认包）启用；`smb_*`、`ntlm`、`kerberos` 依赖对应 SMB/Kerberos/NTLM 脚本与 DPD（动态协议检测）成功识别端口/流量。
  * 若站点只加载了自定义最小 `local.zeek` 或裁剪了 `local` 脚本集，可能只有 `conn.log` 没有应用层日志。
  * 加密与绕过：HTTPS 未配 TLS 解密/代理导出时只有 `ssl.log`/`tls.log`（SNI `server_name`、证书与指纹），看不到 `http.log`；DoH（DNS over HTTPS）不走传统 `dns.log` 明文 DNS 记录，只表现为到 DoH 服务器的 TLS 连接；Zeek 丢包率高（见 `capture_loss.log`）时短连接/单包 UDP 可能漏建会话。

## 完整命令

### 1. 读取 TSV 头部元数据（`#fields` 与 `#types`）与 JSON 模式识别

```bash
# 查看 conn.log 的前 10 行（包含 #separator、#set_separator、#empty_field、#unset_field、#path、#fields、#types 等）
head -n 12 "<LOG_PATH>/conn.log"

# 只看列名和类型定义行（-m1 命中第一条就退出）
grep -m1 '^#fields' "<LOG_PATH>/conn.log"
grep -m1 '^#types' "<LOG_PATH>/conn.log"

# 检查日志类型与关闭/丢失标记：#close 行时间若远早于当前时间，说明文件已轮转关闭；存在 #stats/#reporter 另查
grep -E '^#(path|open|close)' "<LOG_PATH>/conn.log"
```

参数就地说明：`head -n 12` 只读前 12 行；`grep -m1` 遇到第一个匹配立即退出，避免把整个几百 MB 日志文件扫一遍（Zeek 的 `#fields` 固定在第 7–8 行附近，用 `-m1` 很快）。注意 `#types` 给出每列的 Zeek 内部类型（`time`、`string`、`addr`、`port`、`enum`、`vector of string` 等），对判断数组分隔符很重要。

### 2. 用 zeek-cut 按列名抽取字段（推荐，自动按当前文件 #fields 对齐）

```bash
# 查看连接基本流与状态（#fields 列名写在 zeek-cut 参数里，从 stdin 重定向日志文件）
zeek-cut ts uid id.orig_h id.orig_p id.resp_h id.resp_p proto service duration orig_bytes resp_bytes conn_state < "<LOG_PATH>/conn.log"

# 查看 HTTP 事务的 Host、URI、方法与响应状态、文件 UID
zeek-cut ts uid id.orig_h id.orig_p id.resp_h id.resp_p method host uri status_code resp_filenames < "<LOG_PATH>/http.log"

# 若日志压缩为 .log.gz 归档文件，用 zcat 解压流管道传给 zeek-cut
zcat "<LOG_PATH>/conn.log.gz" | zeek-cut ts uid id.orig_h id.resp_h id.resp_p service duration | head -20
```

参数就地说明：`zeek-cut <列名...>` 解析输入流的 `#fields` 定义，只输出指定列并转成新 TSV（仍保留 `#fields` 头等注释行除非加 `-D`/重定向过滤——过滤注释行用 `grep -v '^#'`）；若指定的列名不在该文件的 `#fields` 中，`zeek-cut` 会报错退出而非输出空列。`-D` 等开关存在与否以 `zeek-cut -h` 输出为准，通用去头用 `| grep -v '^#'`。

### 3. Python 标准库按 `#fields` 解析 TSV（处理空值/未设置值并关联 conn 与 dns/http）

```python
#!/usr/bin/env python3
# 只读解析 Zeek TSV 日志副本；输入路径通过占位符传入，不修改原文件
import sys, csv, gzip, collections

def open_maybe_gz(path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if path.endswith(".gz") else open(path, "r", encoding="utf-8", errors="replace")

def read_zeek_tsv(path):
    separator = "\t"
    set_separator = ","
    empty_field = "-"
    unset_field = "(empty)"
    # 默认值按 Zeek 常见约定；若文件头有 #empty_field/#unset_field/#set_separator 则覆盖
    fields = None
    rows = []
    with open_maybe_gz(path) as f:
        for raw in f:
            line = raw.rstrip("\n").rstrip("\r")
            if line.startswith("#"):
                parts = line[1:].split("\t") if "\t" in line else line.split()
                tag = parts[0]
                if tag == "separator":
                    # 形如 #separator \x09
                    esc = parts[1]
                    separator = esc.encode("utf-8").decode("unicode_escape")
                elif tag == "set_separator":
                    set_separator = parts[1]
                elif tag == "empty_field":
                    empty_field = parts[1]
                elif tag == "unset_field":
                    unset_field = parts[1]
                elif tag == "fields":
                    fields = parts[1:]
                continue
            if not line or fields is None:
                continue
            vals = line.split(separator)
            if len(vals) != len(fields):
                # 跳过末尾半行（未写完的记录）
                continue
            row = {}
            for k, v in zip(fields, vals):
                if v == unset_field:
                    row[k] = None          # unset_field：字段未设置（例如 conn.log 未建立完整连接的 duration）
                elif v == empty_field:
                    row[k] = ""            # empty_field：值为空字符串（或空集合/set）
                elif v.startswith("vector") or k in ("answers", "TTLs", "orig_fuids", "resp_fuids"):
                    row[k] = [] if v == empty_field else v.split(set_separator)
                else:
                    row[k] = v
            rows.append(row)
    return rows

conn_path = "<LOG_PATH>"  # 例如 <LOG_DIR>/conn.log 的完整路径
conns = read_zeek_tsv(conn_path)
by_uid = collections.Counter(r.get("uid") for r in conns)
# 统计同一 uid 出现超过 1 次的记录（确认是否存在多行同 uid 或日志重复）
multi = {u: c for u, c in by_uid.items() if u and c > 1}
print(f"rows={len(conns)} distinct_uids={len(by_uid)} multi_row_uids={len(multi)}")
for r in conns[:5]:
    print(r.get("ts"), r.get("uid"), r.get("id.orig_h"), "->", r.get("id.resp_h"), r.get("conn_state"), "orig_bytes=", r.get("orig_bytes"))
```

参数与代码说明：`open_maybe_gz` 同时支持普通 `.log` 和归档 `.log.gz`；`#separator \x09` 经过 `unicode_escape` 解码还原真实制表符（直接默认写死 `"\t"` 也可用于标准配置，但按头读取更稳）；脚本只读文件、不联网、不写盘。

## 预期输出或字段样例

### 1. Zeek TSV 通用值编码（先于具体字段理解）

| 头部指令 | 常见默认值 | 含义与示例 |
| --- | --- | --- |
| `#separator` | `\x09` | 字段列分隔符（制表符） |
| `#set_separator` | `,` | `set[string]`、`vector of string` 等多值字段内部的分隔符，例如 `answers` 字段 `192.0.2.10,198.51.100.10`（若元素本身含逗号 Zeek 会转义或按类型规则处理，字符串复杂列表解析优先 JSON 日志） |
| `#empty_field` | `-`（横杠） | 注意：Zeek 中 `#empty_field` 是**空容器/空值占位符**，而 `#unset_field` 默认是 `(empty)`——两个名字容易记反！以目标文件 `#empty_field` 和 `#unset_field` 两行头为准。常见经验：`conn.log` 的 `orig_bytes`/`duration` 为 `-`（unset）表示未测得或连接未建立；具体哪个符号对应 unset，直接看头部两行声明，不要背符号。 |
| `#unset_field` | `(empty)` | 字段值未设置（unset）的字面值。解析器必须同时检查 `#empty_field` 与 `#unset_field` 的声明值 |
| `#path` | `conn` | 日志流标识（去掉 `.log` 的文件名主干），常对应 Sigma `service` 或 SIEM 日志类型名 |
| `#open` / `#close` | epoch 秒（浮点） | 日志文件打开与轮转关闭时间；`#close` 为 `1766599200.123456` 格式，可用于估算单文件时间跨度 |

### 2. `conn.log`（连接摘要日志）关键字段

| 字段 | Zeek 类型 / 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `ts` | `time` / `1766599200.123456` | 连接首个被捕获包的时间戳，Unix epoch **秒**（UTC，带微秒小数浮点）；`ts` 不是连接关闭时间，持续时间要看 `duration`（结束时间约为 `ts + duration`） |
| `uid` | `string` / `C9kX2a1B2c3D4e5Fg` | Zeek 为该连接（传输会话）分配的会话标识字符串（非全局 UUID，随 Zeek 进程会话生成；默认重启后旧 UID 不复用但跨不同独立 sensor 不能单用 `uid` 全局唯一，需加传感器标识）。关联 `http`/`dns`/`ssl`/`ssh` 等协议日志的主键 |
| `id.orig_h` / `id.orig_p` | `addr`/`port` / `192.0.2.10` / `51234` | 发起方（originator）IP 与端口。注意 `orig_h` 是 **Zeek 判定的会话发起者**，不完全等于五元组中先发起三次握手的方向：中流抓取（只抓到 SYN-ACK 之后包）或 ICMP/特定流时方向可能偏差；与源端口高低配合判断 |
| `id.resp_h` / `id.resp_p` | `addr`/`port` / `198.51.100.20` / `443` | 响应方（responder）IP 与端口（服务端侧） |
| `proto` | `enum` / `tcp`、`udp`、`icmp` | **小写**传输协议名（对比 Suricata EVE 是大写 `TCP`/`UDP`） |
| `service` | `enum` / `http`、`ssl`、`dns`、`ssh`、`smb`、`-` | Zeek 通过 DPD（动态协议检测）或端口启发识别出的应用层服务；为 `-` 表示未识别到应用协议（直连非标准端口、自定义 C2 或未完成协议握手）；一个连接被识别为 `ssl` 不代表看到了解密后的 HTTP |
| `duration` | `interval` / `12.345` 或 `-` | 会话持续时间（秒浮点）；只看到一个包或未正常结束时可能为 `-` 或 `0.0`（以版本统计逻辑为准） |
| `orig_bytes` / `resp_bytes` | `count` / `1234` 或 `-` | 发起方/响应方传输的**应用载荷字节数**（不含以太网/IP/TCP 头开销）；`-` 表示未统计（如半开扫描只有 SYN 包） |
| `orig_ip_bytes` / `resp_ip_bytes` | `count` / `1452` 等 | 含 IP 头部的包字节数；做流量计量与 NetFlow/防火墙字节数对账时用这个口径更接近 L3 计数，与 `orig_bytes`（纯载荷）不要混用 |
| `orig_pkts` / `resp_pkts` | `count` / `5`、`4` | 双向数据包数 |
| `conn_state` | `enum` / `SF`、`S0`、`REJ` 等 | 连接状态摘要（最重要判读字段，见下方状态表） |
| `history` | `string` / `ShADadFf` | 包标志历史缩写：**大写字母 = 发起方（originator）发的包，小写字母 = 响应方（responder）发的包**；常见字母：`S` SYN、`H` SYN-ACK、`A` 纯 ACK、`D` 带载荷数据、`F` FIN、`R` RST（另有 `^` 标记历史记录中方向发生变化等修饰）；`S0` 常对应短 `S` 或带重传形态，`REJ` 常含 `R` |
| `missed_bytes` | `count` / `0` | 因丢包/超出重组窗口而未能跟踪捕获的字节估计；非 0 说明该连接存在抓包空洞，内容层字段可能不完整 |
| `local_orig` / `local_resp` | `bool` / `T`、`F`、`-` | 发起方/响应方是否属于本地网段（基于 Zeek `Site::local_nets` 本地网段配置判断）；未配置本地网段时可能为 `-`。判内网→外网方向时用这两个布尔值比单纯看 `orig_h` 准 |

`conn_state` 常见值与判据：

| `conn_state` | 含义 | 安全分析用法 |
| --- | --- | --- |
| `SF` | 正常建立并正常关闭（SYN 握手与 FIN 关闭均见到） | 完整短/长连接基准状态；正常浏览与文件传输大多在此类 |
| `S0` | 只看到发起方 SYN，未收到响应（连接尝试无应答） | 扫描（SYN 扫描大量 `S0`）、被防火墙静默 DROP 丢弃、目标端口关闭未回 RST 或回程路由不可达；`duration` 与 `orig_pkts`（SYN 重传次数）辅助判断 |
| `REJ` | 连接被拒绝（收到 RST 拒绝） | 端口关闭回 RST；大量不同目的端口的 `REJ` 也是扫描线索，但区别于 `S0`（`REJ` 收到回应，`S0` 无回应） |
| `RSTO` | 连接建立后由发起方（originator）发送 RST 中止 | 客户端异常中止（如某些恶意探测工具拿到 banner 后直接 RST 不发 FIN） |
| `RSTR` | 连接建立后由响应方（responder）发送 RST 中止 | 服务端重置（IPS/防火墙 RST 阻断、服务异常关闭） |
| `RSTOS0` | 握手未完成/特定阶段发起方发送 RST | 不完整握手后 RST（部分扫描器行为或异常协议探测） |
| `SH` / `SHR` | `SH`：发起方发送了 SYN-ACK（发起方行为像服务端，half-open 异常方向）；`SHR`：响应方只发了 SYN-ACK 后无后续正常状态 | 非标准握手/异常流量；精确定义随 Zeek 版本手册微调，判读时与 `history` 对照 |
| `OTH` | 其他（如中流接入没看到 SYN 握手直接看到后续数据/ACK，或无法归入上述状态） | 大文件下载中流重启 Zeek 常出现大量 `OTH`；不能直接把 `OTH` 当成攻击 |

### 3. `http.log` 关键字段

| 字段 | 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p` | 同 conn 结构 | 时间与五元组（与 `conn.log` 同一连接共享同一个 `uid`；一条 HTTP keep-alive 连接上可有**多条** `http.log` 行，都带同一个 `uid`，用 `trans_depth` 区分第几个请求） |
| `trans_depth` | `1`（整数） | 该 HTTP 事务在连接中的流水线/复用序号（第 1 个请求为 1）；用 `uid` join `conn.log` 时一对多关系会放大行数，需先想清楚聚合粒度 |
| `method` | `GET`、`POST`、`PUT` | HTTP 请求方法 |
| `host` | `<DOMAIN>`（如 `cdn.example.com`） | 请求 `Host` 头的域名（或直连 IP 时 `host` 可能为 IP 字符串/空；端口处理以实际值为准，部分版本 `host` 含 `:port` 或非标准端口形式，规则匹配子域用后缀匹配时考虑末尾点/端口） |
| `uri` | `/api/v1/items?id=1` | 请求 URI（路径+查询字符串），通常不含 `http://host` 前缀（完整 URL 拼接为 `http(s)://` + `host` + `uri`，HTTP/2 `:authority` 等映射也写入 `host`） |
| `referrer` | `http://example.com/` 或 `-` | HTTP `Referer` 请求头值（未发送为 `-`） |
| `version` | `HTTP/1.1` | HTTP 版本字符串 |
| `user_agent` | `<UA_STRING>` | User-Agent 头原文（极易被客户端伪造/篡改，不作为唯一归因依据） |
| `origin` | `-` 或 Origin URL | HTTP `Origin` 头（CORS 相关） |
| `status_code` / `status_msg` | `200`（整数）/ `OK` | HTTP 响应状态码（整数）与原因短语；请求未收到响应时 `status_code` 为 `-` |
| `request_body_len` / `response_body_len` | `512` / `20480` | 请求/响应**消息体**长度（HTTP 实体字节数；可能因未完整捕获或分块传输与 conn 字节数不同） |
| `proxied` | `via` 值集合或 `-` | `Via`/`X-Forwarded-For` 等代理线索集合（多值用逗号分隔，按 `#fields`/`#types` 处理） |
| `orig_fuids` / `resp_fuids` | `Fxxxx1,Fxxxx2`（逗号分隔集合）或 `-` | 请求/响应关联的文件唯一 ID（file UID）列表，**用它去 `files.log` 的 `fuid` 列查哈希、文件名与 MIME 类型** |
| `orig_filenames` / `orig_mime_types`、`resp_filenames` / `resp_mime_types` | `shell.php` / `application/x-php` 等 | 直接冗余的文件名与 MIME 摘要（多值逗号分隔；部分值需要打开 `files.log` 看全量 `mime_type`/`sha256`） |

### 4. `dns.log` 关键字段

| 字段 | 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p` | 同 conn 结构 | 查询发起方在 `id.orig_h`（客户端 IP）；UDP DNS 一问一答通常单 uid，TCP DNS 单连接多查询时多行共享 `uid` 并以 `trans_id` 区分 |
| `proto` | `udp` 或 `tcp` | 传输协议（小写；对比 Zeek 之外数据源写法） |
| `trans_id` | `12345` | DNS 报文 Transaction ID（16 位整数，**同一客户端短时间里会复用/碰撞**，不是会话唯一键，跨 uid 关联 DNS 事务不要只靠 `trans_id`） |
| `rtt` | `0.015` 或 `-` | DNS 查询到应答的往返时延（秒）；无应答（超时丢包/未回复）时为 `-` |
| `query` | `sub.example.com` | 查询域名（QNAME）。Zeek 记录的主机名通常**不带末尾根点 `.`**（与 Windows Sysmon 22 `QueryName` 常带末尾 `.` 对比时需归一化） |
| `qclass` / `qclass_name` | `1` / `C_INTERNET` | DNS 查询类（互联网为 1 / `C_INTERNET`） |
| `qtype` / `qtype_name` | `1` / `A`（或 `28`/`AAAA`、`5`/`CNAME`、`16`/`TXT`、`65`/`HTTPS` 等） | 查询类型数值与可读名；规则优先匹配 `qtype_name` 可读字符串（整数 `qtype` 在少见记录类型更新时易错） |
| `rcode` / `rcode_name` | `0` / `NOERROR`（或 `3`/`NXDOMAIN`、`2`/`SERVFAIL`、`5`/`REFUSED`） | DNS 响应码；只有收到响应时才有值，查询无应答时 `rcode`/`rcode_name` 可能为 `-`（写过滤 `rcode_name=="NXDOMAIN"` 自然排除无应答，而查「无应答查询」要用 `rtt` 为 unset/`rcode` unset） |
| `AA`、`TC`、`RD`、`RA`、`Z` | `F`、`T` 等布尔标志（`T`/`F`） | DNS 头部标志位：Authoritative Answer、Truncated（置位说明响应被截断走 TCP 重查）、Recursion Desired、Recursion Available 等；列名以 `#fields` 为准（大小写敏感） |
| `answers` | `1.2.3.4,5.6.7.8` 或 CNAME 名集合（多值 `set_separator` 分隔）或空/`-` | 应答资源记录 RR 的数据值集合（A 记录就是 IPv4 地址；CNAME 记录值可能是目标域名；`NXDOMAIN` 时为空/`-`）。不要假定每个元素都是 IP |
| `TTLs` | `300.000000,300.000000` 或 `-` | 与 `answers` 对应的 TTL（秒浮点向量），TTL 极短（如 1–30 秒）常见于快速变换基础设施或 DGA/短 TTL 策略 |
| `rejected` | `T`/`F` 或 `-` | 查询是否被 Zeek 内部标记拒绝/异常处理（字段存在性依版本配置） |

### 5. SMB 相关日志（`smb_mapping.log` / `smb_files.log` / `smb_commands.log`；旧版 `smb.log` 说明）

| 文件 / 字段 | 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `smb_mapping.log`：`ts`、`uid`、`id.orig_h`、`id.resp_h`、`path`、`service`、`native_fs`、`share_type` | `path` 形如 `\\<TARGET_IP>\<SHARE>`（TSV 转义/反斜杠原样以文件为准） | 记录 SMB 会话（Session）与树连接（Tree Connect）到具体共享的映射。`path` 是 UNC 共享路径（含服务器 IP 或主机名与共享名，如 `\\192.0.2.50\ADMIN$`），`share_type` 标识共享类型（如 `FILE`、`IPC`、`PRINT`，字段是否存在以 `#fields` 为准），`service` 标识共享服务类型 |
| `smb_files.log`：`ts`、`uid`、`id.orig_h`、`id.resp_h`、`fuid`、`smb_file_id`、`smb_path`、`name`、`size` 等 | `name` = `evil.dll`，`smb_path` 为目录或完整 SMB 路径（字段含义按版本 `#types`） | 记录 SMB 文件打开/操作（open/read/write 聚合到文件对象粒度）：`fuid` 是该文件对象在 Zeek 内的唯一文件 ID，可与 `files.log`（提取文件与哈希）关联；`name` 是文件名或相对路径分量（具体范围按版本字段定义核对） |
| `smb_commands.log`：`ts`、`uid`、`id.orig_h`、`id.resp_h`、`command`/`command_str`（字段名按版本核对）、`status`/`status_str`（若有）、`smb1_header_message_id`/`smb2_header_message_id`（或对应 `message_id` 列名） | 命令如 `SMB2_CREATE`、`SMB2_READ`、`SMB2_TREE_CONNECT`；状态如成功/错误码文本（按实际列值） | 按命令粒度审计 SMB 操作；SMB2 请求与响应通过 `uid` + SMB header `message_id` 关联（字段名以 `#fields` 为准）。早期/旧版 Zeek 用单个 `smb.log` 记录汇总字段，升级 Zeek 后不能照搬老列名，先 `grep -m1 '^#fields'` 查实际列 |

### 6. `kerberos.log` 关键字段

| 字段 | 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p` | 客户端 IP 在 `id.orig_h` | Kerberos AS-REQ/TGS-REQ 客户端→KDC（KDC 通常是域控 IP `<TARGET_IP>`，端口 88） |
| `client` | `<USER>@<DOMAIN>` 或机器账户 `HOSTNAME$@<DOMAIN>` | 请求客户端主体（Principal，带 Realm 大写域名字符串或按原始 realm 大小写） |
| `server` | `krbtgt/<DOMAIN>@<DOMAIN>` 或 `MSSQLSvc/<HOSTNAME>.<DOMAIN>@<DOMAIN>` | 请求的目标服务主体（Principal）；AS 交换目标是 `krbtgt`，TGS 交换目标是具体 SPN（可用于 Kerberoasting 目标识别，比 Windows 4769 只看 `ServiceName` 更完整，因为这里常有完整 `service/fqdn` 形式） |
| `action` | `AS` 或 `TGS`（枚举字符串） | 交换类型：`AS` 为 AS-REQ（获取 TGT），`TGS` 为 TGS-REQ（获取服务票据）。字段取值文本以 Zeek 版本 `#types` 对应枚举为准（常见 `AS`/`TGS`） |
| `error_msg` | `-`（无错误）或 `KDC_ERR_PREAUTH_FAILED` / `KDC_ERR_C_PRINCIPAL_UNKNOWN` 等错误名 | **关键认证结果字段**：成功时通常为 `-`（unset）；失败时给 Kerberos 错误字符串，如 `KDC_ERR_PREAUTH_FAILED`（预认证失败，密码错误爆破/喷洒常见，对应协议错误码 24/`0x18`）、`KDC_ERR_C_PRINCIPAL_UNKNOWN`（客户端主体不存在，错误码 6，常见于用户枚举）、`KDC_ERR_S_PRINCIPAL_UNKNOWN`（服务主体未知）。判成功票据发放看 `error_msg` 为 unset 且非空响应记录（并结合 `service`/`action`） |
| `strong_auth` / `cipher`（后者视版本在列） | `T`/`F` 或加密类型编号 | `strong_auth` 指示是否使用强认证特性标志（按版本字段定义）；`cipher`（若存在）为 Kerberos 加密类型整数（18 = AES256、23 = RC4-HMAC、17 = AES128）。**注意 Zeek `kerberos.log` 对预认证失败（无票据加密下发）记录的可选字段会比成功票据少** |

### 7. `ntlm.log` 关键字段

| 字段 | 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p` | 客户端在 `id.orig_h` | 通常依附于 SMB（`IPC$`）或 HTTP NTLM 认证的同一连接 `uid`（可与 `conn.log` 或 `smb_mapping.log` 按 `uid` 关联找目标服务/共享） |
| `username` | `<USER>` | NTLM 认证尝试中的用户名（敏感字段，分析导出副本前按需脱敏） |
| `hostname` | `<HOSTNAME>` | **客户端在 NTLM 消息里自报的工作站名**（与 Windows 4776 的 `Workstation` 同源），可伪造或由客户端改名 |
| `domainname` | `<DOMAIN>` 或工作机组名 | 客户端在 NTLM 中自报的域名/域 NetBIOS 名 |
| `success` | `T` / `F`（Zeek `bool` 字符串） | NTLM 认证是否成功：`T` 成功、`F` 失败。`T`/`F` 是 Zeek 布尔序列化字面（不是 `true`/`false`） |

### 8. `ssh.log` 关键字段

| 字段 | 示例值（合成） | 含义与判读要点 |
| --- | --- | --- |
| `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p` | 五元组 | 标准五元组；配合 `direction` 解读 |
| `direction` | `INBOUND` 或 `OUTBOUND`（枚举字符串） | **从本地网段（`Site::local_nets`）视角看的方向**：`OUTBOUND` 表示本地主机作为 SSH 客户端向外发起，`INBOUND` 表示外部连入本地 SSH 服务。与 `id.orig_h`/`id.resp_h` 不同：`direction` 依赖 `local_nets` 配置是否正确（未配本地网段时方向判断可能不可靠） |
| `version` | `2`（协议版本号或字符串，按类型列） | SSH 协议版本（常见 `2`） |
| `auth_success` | `T`、`F` 或 `-` | 是否认证成功：`T` 成功、`F` 明确失败/认证阶段结束未成功、`-`（unset）表示未走到可判定认证结果（如 banner 探测即断开）。**注意 SSH 客户端 banner 扫描工具不发起认证，所以 `auth_success` 常为 `-` 而不是 `F`** |
| `auth_attempts` | `0`/`1`/`3` 或 `-` | 认证尝试次数（整数或 unset） |
| `client` / `server` | `SSH-2.0-OpenSSH_9.6` 等 | 客户端与服务端软件版本横幅字符串（去掉了 `SSH-2.0-` 前缀与否以版本为准，通常保留完整 banner 文本） |
| `cipher_alg` / `mac_alg` / `compression_alg` / `kex_alg` / `host_key_alg` | 算法名称字符串或 `-` | 协商选定的加密算法、MAC、压缩、密钥交换、主机密钥算法（未协商完成时为 `-`） |
| `host_key` / `host_key_fingerprint`（若版本提供） / `hassh` / `hasshServer`（视版本列名） | 字符串或 `-` | 服务器公钥、公钥哈希指纹或客户端/服务端 HASSH 算法指纹（具体列名查 `#fields`），可用于识别未知自签 SSH 服务端与横向 SSH 客户端工具指纹聚类 |

## 失败或空结果判据

- `zeek-cut: unknown field 'xxx'`（或类似列名报错）：列名在该版本日志 `#fields` 中不存在。先跑 `grep -m1 '^#fields' <文件>` 看真实列名（常见原因：老教程里的 `smb.log` 列名已拆到 `smb_*`、SSL 改 TLS 相关字段名、哈希字段需脚本启用）。
- 文件有 `#open`/`#close` 头但 0 条数据行：该时间窗口内这个日志流没有产生记录。排查：
  1. `conn.log` 也没有：检查该时段 Zeek 是否在跑（对比同目录 `reporter.log`/`stats.log` 与 `capture_loss.log` 的 `ts_delta`/丢包字段；Zeek 默认每 15 分钟写一次 stats，`capture_loss.log` 记录 `percent_lost` 丢包百分比）。
  2. `conn.log` 有而 `http.log`/`smb_*` 为空：检查协议是否被 DPD 识别（看 `conn.log` 对应流的 `service` 列是否为 `http`/`smb` 还是 `-`），或该流量是加密 HTTPS/SSH 隧道内流量，Zeek 不解密自然没有明文 HTTP 行。
  3. `kerberos.log` 为空：Kerberos 常走 UDP 88 或 TCP 88；若内网 Windows 域环境无 Kerberos 日志但 `conn.log` 有 88 端口流，可能是 Kerberos 脚本未加载，或域环境实际退化成 NTLM（查 `ntlm.log`）。
- 关联 `conn.log` 与协议日志结果为空（join 空）：
  * 检查是否跨了不同的 Zeek 实例/目录拼接日志（不同 sensor 的 `uid` 各自独立，不能跨主机直接 join `uid`）。
  * 检查时间窗：协议日志的 `ts` 是该协议首包/事务时间（例如 HTTP 请求时间），而 `conn.log` 的 `ts` 是 TCP 握手时间，长连接里事务 `ts` 可能比 `conn.ts` 晚几分钟到几小时——用 `uid` 关联而不是要求 `http.ts == conn.ts` 相等！
  * 多对多放大：一条 keep-alive `uid` 在 `conn.log` 只有一行，但在 `http.log` 有几十行，join 后 conn 字节数会重复出现几十次——先按 `uid` 聚合 conn 或对 `http.log` 去重/分组再关联。
- 解析脚本报列数不匹配：文件末尾有未写完的半行（在线文件）或某字段含换行/异常编码（少见）；正式解析必须跳过或记录异常行，并优先按 `#fields` 头动态对齐列索引。

## 对应事件与日志字段

- 事件类型标识（替代 `<EVENT_ID>`）：Zeek 原生事件不映射 Windows 数字事件 ID。分析字段中的「事件类型」用：
  * TSV 文件头 `#path` 字段值（`conn`、`http`、`dns`、`kerberos`、`ntlm`、`ssh`、`smb_mapping` 等）或文件名主干；
  * 若转为 JSON 日志（`Log::default_json_streams=T`），每条 JSON 也含或可由 `zeekcut`/管道附加来源流标识，JSON 顶层键即字段名（`id.orig_h` 等点号字段在部分管道会被拆成嵌套 JSON，查询时字段路径以管道映射为准）。
- 跨日志与跨工具关联键：

| 关联目的 | Zeek 键 | 对端日志与键 | 注意陷阱 |
| --- | --- | --- | --- |
| Zeek 内部协议日志 → 连接摘要 | `uid`（+ 传感器/日志源目录标识） | `conn.log.uid` | 一对多关系（`http.log`/`files.log`/`ssh` 等可多行共享同一 `uid`）；先限定传感器与日期目录 |
| Zeek 文件提取与哈希 | `fuid`（或 `http.log` 的 `orig_fuids`/`resp_fuids` 拆分元素） | `files.log` 的 `fuid`（同列里有 `md5`/`sha1`/`sha256`、`filename`、`mime_type`） | 多值字段先按 `#set_separator`（默认 `,`）拆成列表再展开 join；一个连接可能传多个文件 |
| Zeek 与 Suricata 跨传感器关联 | 五元组 + 时间窗（`ts` epoch 秒）；或双方配置一致的 **Community ID**（Zeek 需加载 community-id 脚本才有对应字段，默认常见列名不在默认 `conn.log` 核心列里，以实际日志为准） | Suricata EVE JSON 的 `flow_id`（仅 Suricata 内部关联键）、`community_id`（双方种子一致时可跨引擎用）、`src_ip`/`src_port`/`dest_ip`/`dest_port` | 方向对齐：Zeek `orig` 是发起方，Suricata `src_ip`/`dest_ip` 按流的原始方向记录，但 NAT 后地址/端口已被改写——跨 NAT 边界对齐需用 NAT 映射表换算 |
| Zeek 与 Windows 主机日志 | `query`（`dns.log`）+ 客户端 `id.orig_h` + 时间窗；`username`/`domainname`（`ntlm.log`）+ `id.orig_h` | Windows 4624（`IpAddress`、`TargetUserName`、`TargetDomainName`）、Sysmon 22（`QueryName` 注意末尾根点、需先由主机 IP 映射到 Sysmon 日志主机名）、Security 5140（`IpAddress`、`ShareName`） | `IpAddress` 在 4768/4769 里可能带 `::ffff:` IPv4 映射前缀；4624 的 `LogonType=3` 与 `ntlm.log` 成功记录存在秒级偏差，建议时间窗 ±30 秒起步并做时钟偏差校准（见 [跨源时间与主体对齐](跨源对齐.md)） |

库内相关命令卡与示例：[Zeek 日志关联（uid、端口与时间窗）](../../../网络流量/协议命令卡/Zeek日志关联.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../网络流量/DNS解析/用%20Zeek%20uid%20回查同一连接的%20DNS%20事务.md)、[读取 Zeek conn.log 的方向、字节与缺口字段](../../../网络流量/Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)。

## 证据状态

文档核对：字段名、类型含义与关联键依据 Zeek 官方日志文档及库内既有 Zeek 命令卡交叉核对；未在本机运行 Zeek 采集流量实测，表中示例 IP 取自 RFC 5737 文档网段（`192.0.2.0/24`、`198.51.100.0/24`），字段组合为合成示意。

## 来源与许可

- 来源：Zeek Documentation「Logs」（Zeek Project），`https://docs.zeek.org/en/current/logs/`（连接日志 `conn.log` 与 `conn_state` 参考入口 `https://docs.zeek.org/en/current/logs/conn.html`）；版本 Zeek current（5.x–7.x 分支通用字段说明）；取得时间 2026-12-24；许可：Zeek 软件与文档按上游 BSD-3-Clause / 文档许可（以 `https://docs.zeek.org/` 与项目 LICENSE 标注为准）；适用条件：具体字段是否存在与类型以目标版本日志文件 `#fields`/`#types` 头部为准。
- 库内参考：本库已收录的 Zeek 短示例与命令卡（项目自写/补写部分 MIT）：
  * [Zeek 日志关联（R-PROTO-10）](../../../网络流量/协议命令卡/Zeek日志关联.md)（`uid` 关联、`#fields` 列名核对、时间窗与字节口径说明）；
  * [读取 Zeek conn.log 的方向、字节与缺口字段](../../../网络流量/Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)。
- 本文表格归纳、字段陷阱说明与 Python 解析脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
