# sqlmap 基础注入检测（R-WEB-25）

- 服务：HTTP Web 应用（SQL 查询参数） ｜ 端口：HTTP `<PORT>` ｜ 动作：检测 GET 参数 SQL 注入并确认注入类型与后端 DBMS ｜ 工具：`sqlmap`、`curl` ｜ 适用系统与版本：sqlmap 1.10.x（核对 1.10.10#stable，Kali Rolling 2026.3） ｜ 前提：目标参数疑似存在 SQL 拼接；仅在授权范围测试 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<VALUE>`、`<OUTDIR>` ｜ 证据状态：靶场实测

## 单参数检测

`sqlmap -u 'http://<TARGET_IP>:<PORT>/search?q=<VALUE>' --batch --level=1 --risk=1 --output-dir=<OUTDIR> --flush-session </dev/null`
条件：确认可疑查询参数需要做一次低强度注入检测时使用；仅在授权范围执行。
作用：-u 指定含参数的 URL，--batch 全用默认回答，--level=1 --risk=1 采用最低测试强度，--output-dir 保存日志与导出，--flush-session 清除上次缓存，`</dev/null` 关闭 stdin。

命中输出要点：`[INFO] GET parameter 'q' appears to be dynamic`、`[INFO] ... might be SQL injectable`、`Parameter: q (GET)`、`Type: UNION query`、`[INFO] the back-end DBMS is ...`。

判读要点：

- `appears to be dynamic` 只说明响应会随参数变化，不等于可注入；需要看到 `is '... ' injectable` 才算命中。
- `N columns` 来自 `ORDER BY` 自动探测，目标不同列数会变。
- `--level=1 --risk=1` 使用最少请求；报错型目标上反复出现 `500 (Internal Server Error)` 是字符串拼接的旁证。

## 手工确认报错信号

`curl -sS -i --max-time 10 "http://<TARGET_IP>:<PORT>/search?q=<VALUE>'"`
条件：需要手工确认参数是否进入 SQL 查询拼接、以及是否回显数据库错误时使用。
作用：-i 查看状态码与响应体；参数值末尾追加单引号触发语法错误，若返回 `500` 且正文含 `SQL error`/数据库错误文本，可作注入旁证。

报错页回显数据库错误文本，等同于向攻击者确认注入点；修复方向见 [SQL注入与参数绑定](../SQL注入与参数绑定/README.md)。

## 预期输出与失败分支

- `[CRITICAL] all tested parameters do not appear to be injectable`：参数有过滤或已参数化，回到响应差异分析。
- `--dbs` 在 SQLite 上提示 `on SQLite it is not possible to enumerate databases (use only '--tables')`：直接走 [sqlmap枚举.md](sqlmap枚举.md)。
- 报 `connection timed out`：目标不可达或 WAF 限速。

## 对应检测观测

- 单次运行会产生大量 HTTP 请求，带 sqlmap 默认 User-Agent 与随机布尔/时间测试 payload；访问日志中出现 `UNION ALL SELECT`、`CONCAT` 等片段。
- 检测方向：[Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 sqlmap 1.10.10#stable（Kali Rolling 2026.3）与授权靶场核对；sqlmap 为 GPL-2.0 许可。
