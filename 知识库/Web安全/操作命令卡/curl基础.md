# curl 基础请求（R-WEB-01）

- 服务：HTTP/HTTPS 服务 ｜ 端口：HTTP `<PORT>`（如 80/tcp、443/tcp 或自定义） ｜ 动作：发送基础请求，采集响应头、正文、状态码与响应体大小 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.x（Linux/macOS/Windows）；核对 curl 8.22.0（Kali Rolling 2026.3） ｜ 前提：目标端口可访问，命令行能发出 HTTP 请求 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>` ｜ 证据状态：靶场实测

## 请求与响应头

`curl -sS -D - -o /dev/null --max-time 10 http://<TARGET_IP>:<PORT>/`
条件：只想查看响应头、不需要正文时使用。
作用：-sS 静默进度但保留错误；-D - 把响应头打印到 stdout；-o /dev/null 丢弃正文；--max-time 限制单次请求最长等待时间。

典型响应头包含 `HTTP/1.1 200 OK`、`Content-Type`、`Content-Length` 与一条或多条 `Server`。若出现两条 `Server`（例如上游框架的 `Werkzeug/3.1.x Python/3.x` 与另一条 `nginx/1.24.0`），说明其中一条来自应用层添加或代理未覆盖上游头，见 [手工指纹.md](手工指纹.md)。

## 获取正文与状态码

`curl -sS -i --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要把状态码、响应头与正文一起留档时使用。
作用：-i 附带响应头，便于核对状态码、Content-Type、Content-Length 与错误页格式。

成功响应为 `200 OK` 与页面正文；不存在的路径返回 `HTTP/1.1 404 NOT FOUND`，正文通常是框架默认错误页，可用其结构识别站点框架。

## 只取状态码与大小

`curl -sS -o /dev/null -w '%{http_code} %{size_download}\n' --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：批量探测或只需记录状态码与响应体大小时使用。
作用：-o /dev/null 丢弃正文；-w 按格式输出 `http_code` 与 `size_download`。

## 预期输出与失败分支

- `curl: (28) Operation timed out`：目标不可达或端口被过滤，回到 [端口与服务](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/端口与服务.md) 核实端口状态。
- `curl: (7) Failed to connect`：端口关闭或拒绝，换端口或停止。
- 返回 403/406 且正文一致：可能被 WAF 或前置代理拦截，记录响应特征后降低速率，或换 [HTTP方法枚举.md](HTTP方法枚举.md) 验证。

## 对应检测观测

- Web 访问日志：状态码与 `User-Agent: curl/8.x`；短时间大量 404/500 见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali Rolling 2026.3）与授权靶场核对；参数释义以 `curl --help` 与 man 为准，curl 为 MIT/类似许可（以仓库为准）。
