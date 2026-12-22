# httpx 批量探测（R-SCN-15）

- 适用系统与版本：Kali Linux；ProjectDiscovery `httpx-toolkit` v1.9.0（`run8.txt:84-90`）——注意与 Python 包 `httpx` 0.28.1 同名冲突。
- 前提：授权目标；`-tech-detect` 会被伪造响应头影响，需要回到响应头核对。
- 占位符：`<TARGET_URL>`、`<URL_LIST>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261233/`，`run5.txt`、`run6.txt`、`run8.txt`）。

## 调用与 JSON 输出

```bash
# 基本探测：状态码、标题、技术栈
httpx-toolkit -u <TARGET_URL> -status-code -title -tech-detect -silent
# JSON 输出（含 timestamp、webserver、tech、content_length）
httpx-toolkit -u <TARGET_URL> -status-code -title -tech-detect -json -silent
# 只看响应头里的 Server
httpx-toolkit -u <TARGET_URL> -status-code -server -silent
```

实测（`run5.txt:1-6`）：基本输出 `http://127.0.0.1:8080 [200] [Lab App] [Flask:3.1.9,Nginx:1.24.0,Python:3.14.8]`；JSON 含 `"webserver":"Werkzeug/3.1.9 Python/3.14.8 nginx/1.24.0"`、`"tech":["Flask:3.1.9","Nginx:1.24.0","Python:3.14.8"]`、`"status_code":200`、`"content_length":171`、`"time":"4.355899ms"`、`"timestamp":"2026-12-21T23:21:50.399334004-04:00"`；`-server` 把两个 `Server` 值都列出来。

## 批量列表、过滤与并发

```bash
# 从 URL 列表批量探测
httpx-toolkit -l <URL_LIST> -status-code -title -silent
# 只保留 200；过滤掉 404；限制并发到 1 便于抓包
httpx-toolkit -l <URL_LIST> -mc 200 -silent
httpx-toolkit -l <URL_LIST> -fc 404 -silent
httpx-toolkit -l <URL_LIST> -status-code -threads 1 -silent
```

实测（`run5.txt:7-23`）：列表 `/, /admin, /nope, /.env` 的探测结果分别为 `200 Lab App`、`401`（无标题）、`404 404 Not Found`、`200`；`-mc 200` 只输出 `.env` 与 `/`；`-fc 404` 过滤掉 `/nope` 后输出 3 条；`-threads 1` 串行结果稳定；https 打到明文端口（`https://127.0.0.1:8080`）无输出（`run5.txt:18`）。

## 技术栈误报与正确解读

实测（`run6.txt:76-77`、`run5.txt:2`）：靶场响应同时带 `Server: Werkzeug/3.1.9 Python/3.14.8` 与伪造 `Server: nginx/1.24.0`，`-tech-detect` 因此同时给出 `Nginx:1.24.0` 与 `Flask:3.1.9`，会把伪造值当真实版本。正确做法是用 `curl -sS -D - -o /dev/null <URL>` 看原始响应头（`run6.txt:58-75`），或加 `-server` 并核对两行 `Server`（详见 [中间件版本线索.md](../操作命令卡/中间件版本线索.md)）。

## 失败输出与下一分支

- 命令报 `No such option ...` 或行为像 Python HTTP 客户端 → 你调用的是 `/usr/bin/httpx`（Python httpx 0.28.1，`run8.txt:84-90`），改用 `httpx-toolkit`。
- 输出为空 → 区分协议错误（https 打到 http 端口，`run5.txt:18`）、目标不可达、被过滤；先用 curl 复核一个 URL。
- 批量结果中状态码异常一致 → 检查是否被 WAF/CDN 统一拦截（见 [结果判读.md](结果判读.md)）。

## 对应检测观测

- 批量 HTTP 探测在 Web 访问日志中表现为固定 UA 的连续请求序列；`-threads 1` 降低并发但请求模式仍可识别。
- 对 404/401 的响应长度差异可辅助判断 WAF 返回页，报告中保留响应长度字段（JSON 的 `content_length`）。

## 来源与许可

- httpx-toolkit v1.9.0（ProjectDiscovery，MIT）；项目自行补写，许可 MIT。原始输出：`work/redteam/lab-20261233/run5.txt`、`run6.txt`、`run8.txt`。
