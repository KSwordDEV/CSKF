# Zeek 脚本基础（R-PROTO-11）

- 适用系统与版本：Zeek 5.x 脚本语言（ZeekScript）。
- 前提：Zeek 可执行；脚本可在离线 pcap 上验证后再用于实时运行。
- 占位符：`<PCAP>`、`<MY.zeek>`、`<FILTER>`。
- 证据状态：文档核对（本机未装 Zeek，脚本写法按 5.x 文档核对，`raw/run7.txt:120-127` 有安装失败记录）。

## 最小可运行脚本

```zeek
# <MY.zeek>：事件处理器 + 打印字段
event zeek_init() {
    print "zeek_init: 开始处理";
}

event new_connection(c: connection) {
    if ( c$id$resp_p == 18080/tcp ) {
        print fmt("conn %s -> %s:%s state=%s", c$id$orig_h, c$id$resp_h, c$id$resp_p, c$conn$conn_state);
    }
}

event http_request(c: connection, method: string, original_URI: string, unescaped_URI: string, version: string) {
    print fmt("%s %s %s", c$id$orig_h, method, unescaped_URI);
}

event dns_request(c: connection, msg: dns_msg, query: string, qtype: count, qclass: count) {
    print fmt("dns query: %s (type=%d)", query, qtype);
}
```

```bash
# 载入自定义脚本并在 pcap 上跑，-e exit(0) 表示处理完即退出
zeek -C -r <PCAP> <MY.zeek> -e 'exit(0)'
```

判读：`zeek -r` 会先跑 `zeek_init`，再按时间顺序触发各事件；`print` 写到 stdout，`print fmt(...)` 支持格式化。`c$id$resp_h` 是 `connection` 记录的嵌套字段访问（`$`），记录字段不存在时访问会报运行时错误。

## 访问字段与判断

```zeek
# 统计每个 HTTP URI 的出现次数；table 是 Zeek 的关联容器
global uri_count: table[string] of count default {};

event http_request(c: connection, method: string, original_URI: string, unescaped_URI: string, version: string) {
    if ( unescaped_URI in uri_count )
        uri_count[unescaped_URI] += 1;
    else
        uri_count[unescaped_URI] = 1;
}

event zeek_done() {
    for ( u in uri_count )
        print fmt("%s %d", u, uri_count[u]);
}
```

要点：

- 变量声明在顶层（事件之外）为全局状态；`default {}` 让 table 初始化为空。
- 字符串比较、正则用 `==`、`/pattern/` 或 `in`（子串包含），大小写敏感。
- `zeek_done` 在所有包处理完后触发，适合输出汇总。

## 写文件与告警

```zeek
# 用 Log::create 建自定义日志，比 print 更适合结构化输出
module MyLog;
export {
    redef enum Log::ID += { LOG };
    type Info: record {
        ts: time &log;
        src: addr &log;
        uri: string &log;
    };
}
event zeek_init() {
    Log::create_stream(MyLog::LOG, [$columns=Info, $path="httplog"]);
}
```

判读：需要结构化日志（TSV/JSON）时用 `Log::create_stream` + `Log::write`，字段加 `&log` 会在日志头里自动列出。实时告警可发 `Notice::` 事件写入 `notice.log`。

## 调试与失败输出

```bash
# 先只加载脚本做语法检查（不读 pcap）；报错会直接退出
zeek -C -e 'exit(0)' <MY.zeek>
# 查看内置脚本如何写事件，例如 http 相关事件
grep -rn "event http_request" /usr/share/zeek/ | head
```

- 语法错误：`error in <MY.zeek>, line N: ...`，按行修。
- 字段不存在：`field value missing (c$http)` → 所有访问 `c$http` 的地方要先用 `if ( c?$http )` 判存在。
- 运行时 `out of bounds` → table 下标未先判断存在；用 `in` 或 `lookup()`。

## 对应检测观测

- 自定义脚本最适合做无损旁路统计（每分钟按源汇总连接、按 URI 路径计数），不阻塞转发路径。
- 输出接入现有日志管道（`filebeat`/采集器读 `*.log`）时保持 TSV/JSON 格式，便于与 `conn.log` 按 `uid` 关联，见 [Zeek日志关联.md](Zeek日志关联.md)。

## 来源与许可

- 语法来自 Zeek 5.x 脚本参考（events、table、Log::create_stream）；Zeek 为 BSD-3-Clause。
- 测试环境原始记录在 `work/redteam/lab-20261226/raw/run7.txt:120-127`。
