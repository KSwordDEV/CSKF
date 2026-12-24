# Zeek 脚本与字段核对（B-NET-14）

适用系统与版本：Zeek 5.x/6.x/6.1+（`zeek -r` 离线回放、`zeek-cut`）、Spicy 分析器（可选）、tshark 4.x、jq 1.6+ ｜ 权限与前提：离线回放 pcap 与自定义脚本位于本地 `work/` 或临时目录；写 `site/local.zeek` 或脚本目录属隔离靶场/自建采集器变更 ｜ 完整命令：`zeek -r <PCAP_PATH> <SCRIPT_PATH> Log::default_logdir=<OUT_DIR>`、`zeek -NN`、检查 `loaded_scripts.log`/`reporter.log`、`zeek-cut` 字段核对 ｜ 预期输出或字段样例：`reporter.log` 无 `error`、自定义日志或 `notice.log` 按预期产生、字段与 `zeek-cut`/`conn.log` 对照一致 ｜ 失败或空结果判据：脚本语法/事件签名错误、字段名不存在导致 `field missing`、协议未识别（端口/DPD）、时间字段未按 `zeek` 进程时区、`Log::default_logdir` 未生效 ｜ 对应事件与日志字段：Zeek 日志（`conn.log`、`dns.log`、`http.log`、`ssl.log`、`files.log`、`notice.log`、`weird.log`、`loaded_scripts.log`、`reporter.log`）、自定义 `Log::create_stream` 字段 ｜ 来源与许可：Zeek 官方文档（脚本语言、Logging 框架、Command-line 参数）、zeek-cut 文档；文档核对 ｜ 证据状态：文档核对

## 适用系统与版本

- Zeek 6.x 提供 `zeek-cut`（随包安装）与 `Log::create_stream` / `Log::write` 日志框架；5.x 语法基本兼容，`zeek -NN` 列出已编译分析器与插件。
- 自写脚本放 `site/` 或通过命令行直接加载：`zeek -r <pcap> <script.zeek>`；离线回放不一定触发所有 `event`（如依赖定时器的 `schedule` 事件需要真实时钟推进）。
- 字段核对以本机生成的日志表头为准：`zeek-cut -d <file>` 或 `head -n 20 <log>` 的 `#fields` 行列出该日志全部字段名；不同版本字段可能增减（如 `ja3`、`conn_state`）。
- `reporter.log` 记录脚本运行错误（`error`/`warning`）；脚本有语法错误时回放直接退出并打印到 stderr。

## 权限与前提

- 离线验证不需要网卡权限；采集器变更（修改 `local.zeek`、重启 `zeekctl deploy`）需要维护窗口与回滚方案。
- 自定义脚本只记录元数据时也要注意隐私：不要把完整凭据、Cookie、明文口令写入新日志；字段定义遵循最小必要。
- 回放 pcap 与测试脚本放在临时目录，原始输出保留在实验记录，不写入正式卡。

## 完整命令

### 1. 环境与分析器核对

```bash
# 列出已编译分析器、插件与版本（只读）
zeek --version
zeek -NN | grep -iE 'ANALYZER|PACKET_ANALYSIS|ja3|tunnel|quic' | head -30
which zeek zeek-cut

# 查看默认日志字段（以本机实际日志或 zeek-cut 帮助为准）
zeek-cut -h 2>&1 | head -20
head -8 <ZEEK_LOG_DIR>/conn.log     # 查看 #fields / #types 表头
```

### 2. 自定义脚本编写与离线触发验证

```zeek
# test_sni_script.zeek：记录 TLS SNI 与 JA3，并输出自定义日志（仅元数据，不记录载荷）
module TestSNI;

export {
    redef enum Log::ID += { LOG };
    type Info: record {
        ts: time &log;
        orig_h: addr &log;
        resp_h: addr &log;
        resp_p: port &log;
        sni: string &log &optional;
        ja3: string &log &optional;
    };
}

event zeek_init() &priority=5 {
    Log::create_stream(TestSNI::LOG, [$columns=Info, $path="test_sni"]);
}

event ssl_client_hello(c: connection, version: count, record_version: count,
                       possible_ts: time, client_random: string,
                       session_id: string, ciphers: index_vec,
                       comp_methods: vector of count, server_name: string) &priority=5 {
    # ciphers 等参数随 Zeek 主版本可能有差异，离线回放前先用 zeek -r 核对签名
    local info: TestSNI::Info = [
        $ts=network_time(), $orig_h=c$id$orig_h, $resp_h=c$id$resp_h,
        $resp_p=c$id$resp_p, $sni=server_name
    ];
    Log::write(TestSNI::LOG, info);
}
```

```bash
# 离线回放并输出到独立目录；Log::default_logdir 避免写入采集器线上日志目录
rm -rf <OUT_DIR> && mkdir -p <OUT_DIR>
zeek -r <PCAP_PATH> test_sni_script.zeek Log::default_logdir=<OUT_DIR> 2>&1 | tail -10
echo "rc=$?"

# 检查错误与加载脚本
cat <OUT_DIR>/reporter.log 2>/dev/null | head -20
grep -c 'test_sni' <OUT_DIR>/loaded_scripts.log 2>/dev/null || true

# 核对自定义日志字段与值
head -12 <OUT_DIR>/test_sni.log
zeek-cut ts orig_h resp_h resp_p sni < <OUT_DIR>/test_sni.log | head -10
```

条件：`ssl_client_hello` 事件签名随 Zeek 版本变化（4.x/5.x/6.x 参数列有增删）；若离线回放报参数不匹配，先用 `zeek -r <PCAP_PATH> test_sni_script.zeek 2>&1 | head -20` 查看报错行，再对照本机 `share/zeek/base/protocols/ssl/` 的事件签名调整；本脚本只记录 SNI 等元数据。
检测/噪声：仅离线读取 pcap，写入 `<OUT_DIR>`；不监听网卡。

### 3. 用 `zeek -e` 离线核对字段（无需落脚本）

```bash
# 在回放结束统计 conn.log 状态分布（临时表达式，不改配置）
zeek -r <PCAP_PATH> 'event zeek_done() { print "offline done"; }' Log::default_logdir=<OUT_DIR>

# 从已生成日志核对字段是否存在（表头为准）
awk '/^#fields:/{print $0}' <OUT_DIR>/conn.log
# 若字段缺失，zeek-cut 会返回空列；用 head 检查该列索引与数据

# 对照 tshark 抽取的同一五元组/SNI，确认解析与真实流量一致
tshark -r <PCAP_PATH> -Y 'tls.handshake.extensions_server_name' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e tcp.dstport -e tls.handshake.extensions_server_name | head -10
```

### 4. 采集器侧健康与脚本加载核对（只读）

```bash
# zeekctl 状态：进程、日志、最近错误（只读；不 deploy/restart）
zeekctl status 2>/dev/null | head -20
tail -30 <ZEEK_LOG_DIR>/reporter.log 2>/dev/null

# 确认 site/local.zeek 实际加载哪些脚本
grep -E '^@load|^@load-sigs' <ZEEK_SITE_DIR>/local.zeek 2>/dev/null | head -30

# 核对日志最近更新时间与是否为空（连接采集是否正常）
ls -lh --time-style=long-iso <ZEEK_LOG_DIR>/*.log 2>/dev/null | head -20
```

参数说明：`zeekctl status` 只读；`deploy`/`restart` 属于变更操作，须在维护窗执行。`<ZEEK_SITE_DIR>` 常见为 `/usr/local/zeek/share/zeek/site` 或 `/opt/zeek/share/zeek/site`，按安装路径替换。

## 预期输出或字段样例

`test_sni.log`（合成）：

```text
#separator \x09
#fields ts orig_h resp_h resp_p sni ja3
1699900000.123456 192.0.2.15 198.51.100.20 443 example.test -
```

`reporter.log` 无错误时为空或仅有 `#` 注释行；`loaded_scripts.log` 中应包含：

```text
/path/to/test_sni_script.zeek
```

## 失败或空结果判据

- 启动立即报 `line N: syntax error`：检查 Zeek 脚本语法（`&log`、`&optional`、`export` 块、分号）；`zeek -r <PCAP_PATH> <script>` 的报错行号即定位。
- `event ssl_client_hello` 报参数个数不匹配：Zeek 主版本该事件签名不同；用本机 `zeek -NN` 与 `share/zeek/base/protocols/ssl/` 源码对照，或改用 `ssl.log` 的 `server_name` 字段与 `policy/protocols/ssl/` 现有事件。
- 日志为空：pcap 中没有匹配流量（TLS ClientHello 未出现，或端口非 443/8443 导致 SSL 分析器未启用）；用 `tshark -Y tls` 确认 pcap 内容。
- 输出目录不存在/日志写到默认路径：检查 `Log::default_logdir` 参数是否放在脚本参数之后且目录可写；离线 `zeek` 默认写到当前目录。
- `zeek-cut` 某列全空：该字段在该版本不存在或该日志未开启，查看 `#fields` 表头确认列名与顺序；`zeek-cut` 按列名匹配，缺失字段会报错或输出空。
- `reporter.log` 大量 `field missing`/`warning`：字段名拼写或分析器未加载，按日志逐条修正并与 `tshark` 对照。
- 只做离线回放不能证明在线采集字段完整：需在线/靶场流量下对照 `conn.log` 与真实流量，并记录原始证据。

## 对应事件与日志字段

- 标准日志：`conn.log`（`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`duration`、`orig_bytes`、`resp_bytes`、`conn_state`、`history`）、`ssl.log`（`server_name`、`ja3`、`ja3s`、`version`、`cipher`）、`http.log`（`method`、`host`、`uri`、`status_code`、`user_agent`）、`dns.log`（`query`、`qtype_name`、`rcode_name`）、`files.log`。
- 运行元数据：`loaded_scripts.log`（`name`）、`reporter.log`（`ts`、`level`、`message`、`location`）、`stats.log`、`capture_loss.log`。
- 自定义日志：`Log::create_stream` 定义的路径与 `Info` 字段；写卡时以实际表头为准。
- 机制与拆解见 [Zeek连接DNS与TLS脚本拆解](../检测响应/检测工程与证据/网络检测与协议日志/拆解注释/Zeek连接DNS与TLS脚本拆解.md)、[网络检测与协议日志检测映射](../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 与 [遥测覆盖与盲区](../检测响应/检测工程与证据/遥测覆盖与盲区/README.md)。

## 来源与许可

- Zeek 官方文档：脚本语言、事件与日志框架（`Log::create_stream`、`Log::write`）、命令行参数（`-r`、`Log::default_logdir`），https://docs.zeek.org/ ；版本：5.x/6.x，取得时间 2026-12-24；许可：BSD-3-Clause（代码与文档按项目声明）；适用条件：对应安装版本的事件签名与字段。
- Zeek 仓库与内置脚本（`ssl_client_hello` 事件、`policy/protocols/ssl`、`scripts/base/frameworks/logging`），https://github.com/zeek/zeek ；取得时间 2026-12-24；许可：BSD-3-Clause；适用条件：以本地版本源码与 `zeek -NN` 核对。
- Wireshark/tshark 文档，https://www.wireshark.org/docs/ ；版本：4.x，取得时间 2026-12-24；许可：GPL-2.0-or-later；适用条件：`-Y` 与 `-T fields`。
- 本卡为项目整理（MIT），所有命令与示例输出为合成/文档核对，未在真实采集器或靶场执行；实测需保存原始 pcap、脚本、日志与退出码后另记证据状态。
