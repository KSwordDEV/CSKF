# 文本与 JSON 流水线（R-LDIAG-09）

- 适用系统与版本：Linux；实测 grep、sed、awk、sort、uniq、cut、tr、jq 1.8.2（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：有文本日志或 JSONL（每行一个 JSON）文件；所有命令只读输入。
- 占位符：`<LOG>`、`<JSONL>`、`<FIELD>`、`<PATTERN>`。
- 证据状态：靶场实测（`work/redteam/lab-20261225/raw/run6.txt` 第 1–71 行；样例 `access.log` 与 `events.jsonl` 在 `work/redteam/lab-20261225/run6.sh` 中）。

## 过滤与计数：grep

```bash
# -c 计匹配行数；-n 带行号；-E 扩展正则；-o 只输出匹配片段；-F 固定字符串（不解释正则，速度最快）；-v 反向（排除）
grep -c ' 401 ' <LOG>
grep -n 'admin' <LOG>
grep -E ' 40[13] ' <LOG> | wc -l
grep -oE '" [0-9]{3} ' <LOG> | sort | uniq -c
grep -v 'curl' <LOG> | wc -l
grep -F '10.0.0.5 -' <LOG> | wc -l
```

实测（样例 6 行 access.log）：

```text
1
2:10.0.0.7 ... "GET /admin HTTP/1.1" 403 ...
5:10.0.0.5 ... "GET /admin HTTP/1.1" 200 ...
      4 " 200 
      1 " 401 
      1 " 403 
```

判读：`grep -c` 为 1 是因为样例里只有一行带 ` 401 `；`grep -oE` 抓出状态码片段后配合 `sort | uniq -c` 才是状态码分布。

## 字段提取与聚合：awk

```bash
# $1 是第一列（IP）；按 IP 统计次数并降序
awk '{print $1}' <LOG> | sort | uniq -c | sort -nr
# 条件过滤 + 打印指定列
awk '$9 == 401 {print $1, $7, $9}' <LOG>
# 用关联数组求和：按状态码累加第 10 列字节数
awk '{bytes[$9]+=$10} END {for (k in bytes) print k, bytes[k]}' <LOG> | sort -n
```

实测：

```text
      3 10.0.0.5
      2 10.0.0.7
      1 10.0.0.9
10.0.0.5 /login 401
200 3972
401 64
403 128
```

## 替换与截取：sed / cut / tr

```bash
# sed 's/旧/新/g' 全局替换；-n '2,4p' 只打印指定行；-E 启用扩展正则
sed 's/curl\/8.5/CLI/g' <LOG>
sed -n '2,4p' <LOG> | cut -d' ' -f1,7,9
sed -E 's/^([0-9.]+).*" ([0-9]{3}) .*/\1 \2/' <LOG>
# cut -d 指定分隔符 -f 选列；tr 做字符映射（小写转大写）
cut -d' ' -f1,9 <LOG> | sort | uniq -c | sort -k3 -n
tr 'a-z' 'A-Z' <<< 'get /admin'
```

实测 `sed -E` 输出每行 `IP 状态码`（`10.0.0.5 200` 等 6 行）；`tr` 输出 `GET /ADMIN`。

## JSON 处理：jq

```bash
# -r 输出去掉引号的原始字符串；-c 紧凑单行；select 过滤；-s 把整个文件读成数组
jq -r '.user' <JSONL>
jq -c 'select(.ok == false)' <JSONL>
jq -s 'group_by(.user) | map({user: .[0].user, n: length})' <JSONL>
# 组合输出为 TSV / CSV，便于丢给表格或 awk
jq -r 'select(.host=="web01") | [.ts, .user, .src] | @tsv' <JSONL>
jq -r '[.event] | @csv' <JSONL>
```

实测：

```text
{"ts":"2026-12-21T12:00:02Z","host":"web01","user":"bob","event":"login","src":"10.0.0.7","ok":false}
2026-12-21T12:00:01Z	alice	10.0.0.5
"login"
```

## 失败输出与下一分支

- `jq: parse error: Invalid numeric literal at line 1, column 5`：输入不是合法 JSON（可能是带前缀的日志文本或截断行）。先 `head -1 <JSONL>` 看格式；若每行带 syslog 前缀，先 `sed` 去掉前缀或用 `jq -R 'fromjson?'` 过滤坏行。
- `awk` 结果为空：列号与分隔符不匹配。先 `head -1 <LOG> | cat -A` 看真实分隔（tab、多个空格）；多空格分隔需 `awk -F'\\s+'`。
- `sort | uniq -c` 顺序乱：没加 `sort` 或用了不对的 LC_ALL；排序后接 `sort -rn` 实现数值降序。
- `grep` 匹配到自身/二进制：加 `-I` 跳过二进制，或 `grep -F` 固定串。

## 对应检测观测

- 日志统计流水线常用于构造检测输入；分析结论（如单 IP 多次 401）背后要看完整时间线而不是只看聚合数。
- 汇聚结果可以作为 [日志分析](../../检测响应/日志分析/README.md) 和 [检测工程与证据](../../检测响应/检测工程与证据/遥测覆盖与盲区/README.md) 的验证数据。

## 来源与许可

- 命令来自 grep、sed、awk、coreutils、jq 1.8.2 实测；各工具许可按上游（GNU GPL / MIT）。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
