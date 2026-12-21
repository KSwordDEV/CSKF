# curl 基础请求（R-WEB-01）

- 适用系统与版本：Linux/macOS/Windows；实测 curl 8.22.0（Kali Rolling 2026.3）。
- 前提：可访问目标端口，命令行能发出 HTTP 请求。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<PATH>`、`<OUTFILE>`。
- 证据状态：靶场实测（本地授权靶场 `127.0.0.1:8080`，原始输出 `work/redteam/lab-20261221/raw/run1.txt`）。

## 请求与响应头

```bash
# -sS 静默进度但保留错误；-D - 把响应头打印到 stdout；-o /dev/null 丢弃正文；--max-time 防止目标无响应时一直等
curl -sS -D - -o /dev/null --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/
```

实测输出（靶场）：

```text
HTTP/1.1 200 OK
Server: Werkzeug/3.1.9 Python/3.14.8
Date: Mon, 21 Dec 2026 13:44:25 GMT
Content-Type: text/html; charset=utf-8
Content-Length: 171
Server: nginx/1.24.0
X-Powered-By: Flask
X-Lab-Version: 1.2
Connection: close
```

判读：响应里同时出现两条 `Server` 头，`nginx/1.24.0` 是应用层伪造的指纹头；见 [手工指纹.md](手工指纹.md)。

## 获取正文与状态码

```bash
# -i 附带响应头，便于把状态码和正文一起留档；-sS 静默；--max-time 10 单次请求最多 10 秒
curl -sS -i --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/<PATH>
```

实测输出（`/` 与 `/does-not-exist`）：

```text
HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Content-Length: 171

<html><head><title>Lab App</title><meta name="generator" content="LabCMS 1.2">...</html>
```

```text
HTTP/1.1 404 NOT FOUND
Content-Length: 207

<!doctype html>
<h1>Not Found</h1>
```

## 只取状态码与大小

```bash
# -o /dev/null 丢弃正文；-w 用变量输出 http_code/size_download，适合批量探测时记录
curl -sS -o /dev/null -w '%{http_code} %{size_download}\n' --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/<PATH>
```

## 失败输出与下一分支

- `curl: (28) Operation timed out`：目标不可达或端口被过滤，回到 [端口与服务识别](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/端口与服务.md) 核实端口状态。
- `curl: (7) Failed to connect`：端口关闭或拒绝，换端口或停止。
- 返回 403/406 且正文一致：可能被 WAF 或前置代理拦截，记录响应特征后降低速率或换 [HTTP方法枚举.md](HTTP方法枚举.md) 验证。

## 对应检测观测

- Web 访问日志：状态码与 `User-Agent: curl/8.22.0`；短时间大量 404/500 见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- 命令来自 curl 8.22.0 实测；参数释义以 `curl --help` 与 man 为准，许可为 curl 项目自带 MIT/类似许可。
