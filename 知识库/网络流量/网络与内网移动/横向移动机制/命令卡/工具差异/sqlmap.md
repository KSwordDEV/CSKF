# sqlmap 版本与参数变化（R-TRAP-08）

- 服务：sqlmap（HTTP 请求注入检测） ｜ 端口：80/443/tcp 或任意 HTTP 端口（`<PORT>`） ｜ 动作：核对版本与帮助、用 `-r` 请求文件跑检测 ｜ 工具：`sqlmap`、`cat` ｜ 适用系统与版本：sqlmap 1.10.x#stable（Python 3.14，Kali Rolling 验证） ｜ 前提：本地授权 HTTP 靶场；注入测试仅在授权范围内 ｜ 占位符：`<REQ_FILE>`、`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 版本与帮助

`sqlmap --version`
条件：确认 sqlmap 版本时使用。
作用：banner 首行显示 `{1.10.x#stable}`。
`sqlmap -h`
条件：查看基础帮助时使用。
作用：列出常用选项。
`sqlmap -hh`
条件：查看高级帮助（`-r`/`--data`/`--level`/`--risk`/`--threads`/`--batch`）时使用。
作用：`-hh` 输出完整选项与默认值。
`sqlmap -hh | grep -E -- '^\s+-r |--data=|--batch|--level|--risk|--threads'`
条件：只需要确认关键选项是否存在于当前版本时使用。
作用：`grep -E` 过滤 `-r`、`--data=`、`--batch`、`--level`、`--risk`、`--threads` 行；可确认 `-r REQUESTFILE`、`--threads=THREADS`（默认 1）、`--level=LEVEL`（1-5，默认 1）、`--risk=RISK`（1-3，默认 1）、`--batch`。

## 用 -r 读请求文件

以下 heredoc 用于写入原始 HTTP 请求文件，无法安全单行化，保留最小代码块：

```bash
cat > <REQ_FILE> <<'EOF'
GET /item?id=1 HTTP/1.1
Host: <TARGET_IP>:<PORT>
User-Agent: example
Accept: */*
EOF
```
条件：需要让 sqlmap 按原始 HTTP 报文测试时使用；请求文件必须保留请求行（`GET /path?x=1 HTTP/1.1`）与 `Host:` 头，否则 sqlmap 解析不出目标主机（`'EOF'` 加引号保证不做变量展开）。
作用：写入一个最小 GET 请求到 `<REQ_FILE>`，供下一条 `-r` 读取。

`sqlmap -r <REQ_FILE> --batch --level=1 --risk=1 --threads=2`
条件：已准备请求文件并希望无交互跑完检测时使用。
作用：`-r` 读原始请求文件，`--batch` 用默认回答免交互，`--level`/`--risk` 控制测试广度与风险等级，`--threads` 并发数。

判读：自动先测 error-based/stacked/time-based/UNION 等，无可注入时输出 `[WARNING] GET parameter 'id' does not seem to be injectable` 与 `[CRITICAL] all tested parameters do not appear to be injectable`，末尾 `[*] ending @ HH:MM:SS`（时间）。尽管给了 `--batch`，中途仍可能输出 `Do you want to reduce the number of requests? [Y/n] Y`——这是 `--batch` 默认回答 Y 的提示，不是卡住；请求数随 `--level`/`--risk` 增大。

## 常见参数变化与坑

- `-r` 文件内必须带完整的请求行（`GET /path?x=1 HTTP/1.1`）与 `Host:` 头，否则 sqlmap 解析不出目标主机。
- 旧教程常用 `--random-agent`/`--tamper`：`--tamper` 见 `-hh` 帮助（未逐一验证 tamper 插件），`--random-agent` 存在但不要与特定 UA 混淆。
- `--batch` 只是免交互默认值，不等于「不会发提示」；日志里出现提示行是正常。
- 版本从 1.7→1.10 后基础选项名稳定（`-r`/`--data`/`--batch`/`--level`/`--risk`/`--threads` 未变）；变化集中在依赖（Python 3.14 下运行正常）与内部 payload 集合。

## 预期输出与失败分支

- 提示 `all tested parameters do not appear to be injectable`：先 `--level`/`--risk` 升一级，或确认参数是否在 cookie/header（用 `--cookie`/`--headers` 或 `-r` 里的头）。
- `[CRITICAL] target URL is not reachable`：检查 `Host` 头、目标端口与代理环境变量（`NO_PROXY`）。
- 长时间无输出：`--threads` 调小、加 `--timeout`/`--retries`，或先用 `--flush-session` 清掉旧的会话缓存。

## 对应检测观测

- Web 访问日志里出现大量同类请求（payload 编码、布尔/时间盲注探测），`User-Agent: sqlmap/1.10.x#stable`（未加 `--random-agent` 时）。
- WAF 规则命中 SQL 关键字、`'`/`--`/`SLEEP` 等 payload；异常 500 响应模式。

## 来源与许可

- 项目自行补写（MIT）。依据 sqlmap 1.10.x#stable 帮助与本地靶场实测；工具许可按上游仓库（sqlmap 为 GPLv2）。
