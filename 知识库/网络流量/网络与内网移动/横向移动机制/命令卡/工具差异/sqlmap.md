# sqlmap 版本与参数变化（R-TRAP-08）

- 适用系统与版本：Kali Rolling 2026.3 WSL2；sqlmap 1.10.10#stable（Python 3.14）。
- 前提：本地 HTTP 靶场（`127.0.0.1:18082` 模拟 `/item?id=1`，含单引号时返回 500）。
- 占位符：`<URL>`、`<REQ_FILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run1.txt` 第 221–255 行；`run3.txt` 第 25–44 行）。

## 版本与帮助

```bash
sqlmap --version      # 1.10.10#stable
sqlmap -h             # 基础帮助
sqlmap -hh            # 高级帮助（-r/--data/--level/--risk/--threads/--batch）
sqlmap -hh | grep -E -- '^\s+-r |--data=|--batch|--level|--risk|--threads'
```

实测（`run1.txt:221-255`）：banner 首行 `{1.10.10#stable}`；`-hh` 中可确认的关键选项：

```
-r REQUESTFILE      Load HTTP request from a file
--data=DATA         Data string to be sent through POST
--threads=THREADS   Max number of concurrent HTTP(s) requests (default 1)
--level=LEVEL       Level of tests to perform (1-5, default 1)
--risk=RISK         Risk of tests to perform (1-3, default 1)
--batch             Never ask for user input, use the default behavior
```

## 用 -r 读请求文件

```bash
# 请求文件保留原始 HTTP 报文（GET/POST 行 + Host 头 + 头 + 空行 + body）
cat > req.txt <<'EOF'
GET /item?id=1 HTTP/1.1
Host: 127.0.0.1:18082
User-Agent: lab
Accept: */*
EOF
sqlmap -r req.txt --batch --level=1 --risk=1 --threads=2
```

实测（`run3.txt:25-44`）：

- `-r req.txt --batch --level=1 --risk=1 --threads=2` 自动跑完无交互；先测 error-based/stacked/time-based/UNION，最后输出 `[WARNING] GET parameter 'id' does not seem to be injectable` 和 `[CRITICAL] all tested parameters do not appear to be injectable`，`[*] ending @ 00:54:39`（`run3.txt:41-43`）。
- 尽管参数 `--batch` 给了，中途还是输出 `Do you want to reduce the number of requests? [Y/n] Y`（`run3.txt:39`）——这是 `--batch` 默认回答 Y 的提示，不是卡住。
- 全程 1 秒内完成，说明本地很小、`--level=1 --risk=1` 请求数有限。

## 常见参数变化与坑

- `-r` 文件内必须带完整的请求行（`GET /path?x=1 HTTP/1.1`）与 `Host:` 头，否则 sqlmap 解析不出目标主机。
- 旧教程常用 `--random-agent`/`--tamper`：`--tamper` 见 `-hh` 帮助（本批未测 tamper 插件），`--random-agent` 存在但不要与特定 UA 混淆。
- `--batch` 只是免交互默认值，不等于「不会发提示」；日志里出现提示行是正常。
- 版本从 1.7→1.10 后基础选项名稳定（`-r`/`--data`/`--batch`/`--level`/`--risk`/`--threads` 未变）；变化集中在依赖（Python 3.14 下运行正常）与内部 payload 集合。

## 失败输出与下一分支

- 提示 `all tested parameters do not appear to be injectable`：先 `--level`/`--risk` 升一级，或确认参数是否在 cookie/header（用 `--cookie`/`--headers` 或 `-r` 里的头）。
- `[CRITICAL] target URL is not reachable`：检查 `Host` 头、目标端口与代理环境变量（`NO_PROXY`）。
- 长时间无输出：`--threads` 调小、加 `--timeout`/`--retries`，或先用 `--flush-session` 清掉旧的会话缓存。

## 对应检测观测

- Web 访问日志里出现大量同类请求（payload 编码、布尔/时间盲注探测），`User-Agent: sqlmap/1.10.10#stable`（未加 `--random-agent` 时）。
- WAF 规则命中 SQL 关键字、`'`/`--`/`SLEEP` 等 payload；异常 500 响应模式。

## 来源与许可

- 项目自行补写（MIT）。依据本机 sqlmap 1.10.10#stable 帮助与本地靶场实测；原始输出 `work/redteam/lab-20261236/raw/run1.txt`、`run3.txt`。
