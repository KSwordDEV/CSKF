# sqlmap 选项、tamper 与失败输出判读（R-WEB-29）

- 服务：HTTP/Web 应用 ｜ 端口：`<PORT>` ｜ 动作：调整 technique、tamper、会话与风险选项并判读失败输出 ｜ 工具：`sqlmap` ｜ 适用系统与版本：sqlmap 1.10.10#stable（Linux） ｜ 前提：获得授权；目标存在可控参数；WAF 场景需确认不会造成拒绝服务 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<TAMPER>`、`<TABLE>` ｜ 证据状态：靶场实测

## 技术类型、tamper 与会话

`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --technique=U --level=2 --risk=1 --tamper=space2comment --tables`
条件：需要限定注入技术、降低默认载荷风险，并使用 tamper 改写空白或关键字以适配过滤规则时使用。
作用：`--technique=U` 只跑 UNION，`--level=2` 增加测试边界，`--risk=1` 保持低风险，`--tamper=space2comment` 将空格改写为注释形式，适合验证简单空白过滤场景。
`sqlmap --list-tampers`
条件：需要确认本机版本内置的 tamper 脚本名称与作用时使用。
作用：列出可用 tamper 脚本；实际选择前要核对目标后端、编码层与 WAF 规则，避免把不匹配的 tamper 当作通用绕过。
`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --flush-session --level=1 --risk=1 --technique=U`
条件：需要清除 sqlmap 本地会话缓存、重新获取注入点或验证配置变化时使用。
作用：`--flush-session` 删除本地会话状态并重新探测；它不会清空目标日志，也不会改变服务器端状态。
`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --technique=U --tamper=space2comment --level=1 --risk=1 --dump -T <TABLE>`
条件：tamper 已确认不会破坏请求结构，且只需提取指定表时使用。
作用：将 tamper 技术用于指定表导出，便于核对过滤规则变化前后的查询结果和响应。

## 失败输出与风险边界

- `--technique` 的取值由 `B`（布尔盲注）、`E`（错误）、`U`（UNION）、`S`（堆叠）、`T`（时间盲注）、`Q`（内联）组成；只指定一种会扩大失败面，应先根据基线响应、错误回显或时间差选择。
- `--risk` 提高后会增加重查询或数据改写类测试，生产授权范围通常保持在低值并显式记录；`--level` 增加头、Cookie、JSON 等边界测试，也会增加请求量。
- `--tamper=space2comment` 等脚本只改写特定语法，遇到大小写、注释符、编码或参数类型过滤仍可能失败；本地靶场仅验证脚本可工作，不能证明目标 WAF 可绕过。
- 本地 SQLite 靶场执行 `--tamper=space2comment` 的 `--tables`/`--dump` 均返回注入点，`--flush-session` 输出 `[INFO] flushing session file` 并重新识别参数；SQLite 不支持枚举数据库和文件/命令能力，相关提示应按后端限制解读。

## 预期输出与失败分支

- 正常命中时看到 `sqlmap identified the following injection point(s)`、`Parameter: ...`、`Type: UNION query` 和表/列结果；使用 `--flush-session` 后重复出现同一注入点。
- 未命中时可能只看到 `WARNING` 或没有注入点，进程仍以 0 退出；应检查是否被 WAF 拦截、参数位置是否选错、后端 DBMS 是否不支持所选 technique。
- 常见失败输出包括 `on SQLite it is not possible to enumerate databases`、`not possible to read files without ... readfile`、`not possible to execute commands`；这些是后端能力缺失，不是“请求没有到达”。
- tamper 脚本名称拼写错误或与目标语法不兼容会导致请求畸形或被 403/500 拒绝，应先用单次 `curl` 或 `-v` 验证请求形态，再扩大扫描。

## 对应检测观测

- WAF 日志中的 403/406/429、编码载荷、注释符替换和高频请求；tamper 会改变请求字节，但不一定改变请求数量和行为模式。
- 目标应用日志中的 SQL 错误、数据库驱动异常、JSON/头参数解析失败；`--flush-session` 后的重复探测通常在同一时间窗口成簇出现。
- 数据库审计、进程日志和文件系统审计用于区分“仅探测”与“实际执行文件/命令能力”；不要把 sqlmap 的 `CRITICAL` 输出直接等同于服务器端执行成功。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 sqlmap 1.10.10#stable 实测 `--technique=U`、`--tamper=space2comment`、`--flush-session`、`--tables` 与 `--dump -T`，参数以 `sqlmap -hh` 与 `--list-tampers` 为准；sqlmap 为 GPLv2 许可（以项目仓库为准）。
