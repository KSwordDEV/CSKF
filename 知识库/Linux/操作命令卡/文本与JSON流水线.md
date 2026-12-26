# 文本与 JSON 流水线（R-LDIAG-09，含 R-KALI-274 补写）

- 服务：日志文本与 JSON/JSONL 处理流水线 ｜ 端口：— ｜ 动作：过滤计数、字段提取聚合、替换截取、jq 解析重组与二进制头部预览 ｜ 工具：`grep`、`awk`、`sed`、`cut`、`tr`、`sort`、`uniq`、`jq`、`hexdump` ｜ 适用系统与版本：Linux GNU grep/sed/awk、coreutils、util-linux hexdump；jq 1.6–1.8（核对版本 1.8.2） ｜ 前提：有本地文本日志、JSON/JSONL 或待检查字节文件；所有命令只读输入 ｜ 占位符：`<LOG>`、`<JSONL>`、`<JSON>`、`<FILE>`、`<DIR>`、`<PATTERN>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-274 补写）

## 过滤与计数：grep

`grep -c ' 401 ' <LOG>`
条件：统计日志中出现某状态码或其他固定片段的命中行数时使用。
作用：-c 只输出匹配行数；模式两侧留空格（` 401 `）避免匹配到字节数等数字字段，类似写法可换 ` 403 `。
`grep -n 'admin' <LOG>`
条件：需要定位包含关键字（如路径 admin）的行号时使用。
作用：-n 在每行前输出行号，便于回到原文；只作定位，不改变统计口径。
`grep -E ' 40[13] ' <LOG> | wc -l`
条件：统计 401 或 403 等同类状态码总行数时使用。
作用：-E 启用扩展正则，`40[13]` 匹配两种状态码，`wc -l` 计数。
`grep -oE '" [0-9]{3} ' <LOG> | sort | uniq -c`
条件：需要按状态码分布统计时使用。
作用：-o 只输出匹配片段，`" [0-9]{3} ` 抓取引号后的三位状态码，`sort | uniq -c` 汇总频次；单行 `grep -c` 只能得到一个数值，按状态码分布必须用这种提取+汇总方式。
`grep -v 'curl' <LOG> | wc -l`
条件：需要排除某类客户端或关键字的行时使用。
作用：-v 反向选择不匹配的行，再接 wc -l 计数。
`grep -F '<PATTERN>' <LOG> | wc -l`
条件：按固定字符串（如某源地址前缀加分隔符）匹配并计数时使用；`<PATTERN>` 替换为实际观察到的固定串。
作用：-F 把模式当纯字符串，不解释正则元字符。

## 字段提取与聚合：awk

`awk '{print $1}' <LOG> | sort | uniq -c | sort -nr`
条件：按第一列（常见为客户端 IP）统计出现次数并降序时使用。
作用：awk 打印第 1 列，`sort | uniq -c` 计数，`sort -nr` 按次数数值降序。
`awk '$9 == 401 {print $1, $7, $9}' <LOG>`
条件：提取第 9 列为 401 的记录并打印来源、路径与状态码时使用。
作用：`==` 精确比较，`print $1,$7,$9` 输出指定列；列号按实际日志格式调整。
`awk '{bytes[$9]+=$10} END {for (k in bytes) print k, bytes[k]}' <LOG> | sort -n`
条件：需要按状态码累加第 10 列（常见为响应字节数）时使用。
作用：关联数组以第 9 列为键累加第 10 列，END 块遍历输出后按数值排序。

## 替换与截取：sed / cut / tr

`sed 's/curl\/[0-9.]*/CLI/g' <LOG>`
条件：需要把 user-agent 等字段中的版本号片段统一替换为标记时使用。
作用：`s/旧/新/g` 全局替换，斜杠用 `\/` 转义；正则 `[0-9.]*` 匹配版本号。
`sed -n '2,4p' <LOG> | cut -d' ' -f1,7,9`
条件：只取指定行范围并按空格选列时使用。
作用：`-n` 配合 `2,4p` 只打印第 2–4 行；cut -d' ' 指定空格为分隔符，-f1,7,9 选列。
`sed -E 's/^([0-9.]+).*" ([0-9]{3}) .*/\1 \2/' <LOG>`
条件：需要把每行正则重组为「IP 状态码」格式时使用。
作用：-E 启用扩展正则，括号捕获第 1 组 IP 与第 2 组状态码，`\1 \2` 重排输出。
`cut -d' ' -f1,9 <LOG> | sort | uniq -c | sort -k3 -n`
条件：按来源与状态码组合计数并排序时使用。
作用：cut 选出两列，uniq -c 在行首加计数，`sort -k3 -n` 以第 3 列（计数列）数值排序。
`tr 'a-z' 'A-Z' <<< 'get /admin'`
条件：需要把字符串或管道输入转为大写时使用。
作用：字符映射 a-z→A-Z，输出 `GET /ADMIN`；here-string `<<<` 提供单行输入。

## JSON 处理：jq

`jq -r '.user' <JSONL>`
条件：从每行 JSON 对象提取单个字段值时使用。
作用：-r 输出原始字符串（去掉引号），每行一条结果。
`jq -c 'select(.ok == false)' <JSONL>`
条件：筛选满足条件的记录时使用。
作用：-c 每个对象紧凑输出为一行，select 保留 `.ok` 为 false 的记录，不满足的输入不输出。
`jq -s 'group_by(.user) | map({user: .[0].user, n: length})' <JSONL>`
条件：需要把整份 JSONL 读成数组并按字段聚合成组时使用。
作用：-s 把全部输入读成一个数组，group_by 按 `.user` 分组，`map` 输出每组用户名与条数。
`jq -r 'select(.host=="web01") | [.ts, .user, .src] | @tsv' <JSONL>`
条件：筛选某主机并把多个字段输出为 TSV 时使用；`web01` 为示例主机名，按实际取替换。
作用：select 过滤 `host`，数组构造后用 `@tsv` 以制表符连接。
`jq -r '[.event] | @csv' <JSONL>`
条件：需要把字段输出为 CSV 行（带引号）时使用。
作用：数组用 `@csv` 输出，字符串自动加双引号。

## 补写：二进制预览、数组/对象 jq 与递归 grep（R-KALI-274）

以下命令按 util-linux `hexdump`、jq 1.8 手册与 GNU grep 手册核对，未在本机重新执行（文档核对）；只读输入文件与目录，不执行其中内容。

`hexdump -C <FILE> | head -20`
条件：需要查看未知文本或二进制文件头部字节、换行与不可打印字符时使用；只输出前 20 行，避免大文件刷屏。
作用：`hexdump -C` 以十六进制与 ASCII 对照显示（偏移 + 16 字节分组），`| head -20` 限制约前 320 字节；适合排查 BOM、CRLF、编码或伪装成文本的二进制日志，不替代 `file`/`xxd`。
`jq '.[0] | keys' <JSON>`
条件：输入是 JSON 数组，需要查看首个元素的字段名集合时使用；若输入是单个对象，应改用 `jq 'keys' <JSON>`。
作用：`.[0]` 取数组第一个元素，`keys` 输出键名数组；用于探索数组结构，不修改文件；空数组或非数组输入会得到错误/空结果，先用 `jq 'type' <JSON>` 核对类型。
`jq -r '.[] | select(.level=="error") | .msg' <JSON>`
条件：输入是 JSON 数组（元素含 `level` 与 `msg` 字段），需要筛选 error 级消息时使用；若输入是 JSONL（每行一个对象），改用下一条无 `.[]` 的写法。
作用：`.[]` 遍历数组元素，`select(.level=="error")` 过滤，`.msg` 取消息文本，`-r` 输出不带引号的原始字符串；候选行把该写法直接配在 `<JSONL>` 上会导致逐字段遍历，已更正。
`jq -r 'select(.level=="error") | .msg' <JSONL>`
条件：输入是 JSONL（每行一个独立 JSON 对象）时使用；jq 会逐行解析并筛选 error 级对象的 `msg`。
作用：省略 `.[]`，对每个输入对象直接 `select` 并取 `.msg`，`-r` 原始输出；坏行会触发 parse error，按第 4 节方法先定位。
`jq -r 'to_entries[] | [.key,.value] | @tsv' <JSON>`
条件：输入是 JSON 对象，需要把顶层键值对输出为两列 TSV 时使用；值本身是对象/数组时按 JSON 文本输出。
作用：`to_entries` 把对象转为 `{key,value}` 数组，`to_entries[]` 展开，`[.key,.value] | @tsv` 以制表符连接，`-r` 不带外层引号。
`grep -rnI '<PATTERN>' <DIR>`
条件：需要在目录中递归查找文本线索并跳过二进制文件时使用；只读目录，按当前用户可读范围搜索。
作用：`-r` 递归、`-n` 输出行号、`-I` 跳过二进制文件；`<PATTERN>` 含空格或 shell 特殊字符时用单引号引用，结果多时用 `--include`/`--exclude-dir` 限定范围。

## 预期输出与失败分支

- `jq: parse error: Invalid numeric literal at line 1, column 5`：输入不是合法 JSON（可能是带 syslog 前缀的日志文本或截断行）。先 `head -1 <JSONL>` 看格式；若每行带前缀，先用 `sed` 去掉前缀或用 `jq -R 'fromjson?'` 过滤坏行。
- `awk` 结果为空：列号与分隔符不匹配。先 `head -1 <LOG> | cat -A` 看真实分隔（tab、多个空格）；多空格分隔改用 `awk -F'[[:space:]]+'`（gawk 亦可用 `-F'\\s+'`）。
- `sort | uniq -c` 顺序乱：未接 `sort` 或 locale 排序不同；计数后接 `sort -rn` 实现数值降序。
- `grep` 匹配到自身或二进制：加 `-I` 跳过二进制，或用 `grep -F` 固定串。
- `hexdump: <FILE>: No such file or directory` 或权限不足：先核对路径、属主与读取权限；`head` 提前关闭管道时可能触发 SIGPIPE，属正常终止，不代表文件损坏。
- jq 报 `Cannot index object with number`/`Cannot iterate over null`：通常是把单对象当数组用 `.[0]`/`.[]`，或把 JSONL 当数组用；先执行 `jq 'type' <JSON>` 或 `head -1 <JSONL>` 判断输入形态。`parse error` 表示非法 JSON 或 JSONL 中混入非 JSON 行。
- `grep -r` 出现 `Permission denied` 时续扫其他目录，但有无结果不能证明线索不存在；避免对 `/proc`、`/sys` 或不可读挂载区做无效递归，必要时改用明确授权目录。

## 对应检测观测

- 日志统计流水线常用于构造检测输入；分析结论（如单 IP 多次 401）背后要看完整时间线而不是只看聚合数。
- 汇聚结果可以作为 [日志分析](../../检测响应/日志分析/README.md) 和 [检测工程与证据](../../检测响应/检测工程与证据/遥测覆盖与盲区/README.md) 的验证数据。
- 补写的 `hexdump`/单对象与数组 jq/`grep -r` 只用于字段探查与日志预处理，不改变检测结论；输出中的真实主机名、用户名、令牌或地址需按敏感数据脱敏。

## 来源与许可

- 命令来自 grep、sed、awk、coreutils、jq 1.8.2 与隔离靶场实测；各工具许可按上游（GNU GPL / MIT）。
- 来源：util-linux `hexdump(1)` 手册，<https://man7.org/linux/man-pages/man1/hexdump.1.html>；jq 手册，<https://jqlang.org/manual/>；GNU grep 手册，<https://www.gnu.org/software/grep/manual/grep.html>；取得 2026-12-26；R-KALI-274 补写命令为文档核对，仅核对选项与语义，未复制正文。
- 项目补写部分采用 MIT 许可。
