# httpx 批量探测（R-SCN-15）

- 服务：HTTP/HTTPS Web 探测（状态码、标题、Server 头、技术栈） ｜ 端口：80/tcp、443/tcp 及 `<TARGET_URL>` 中指定的自定义 Web 端口 ｜ 动作：批量探测 URL 存活、状态码、标题、Server 头与技术栈，并按状态码过滤 ｜ 工具：`httpx-toolkit`、`curl` ｜ 适用系统与版本：ProjectDiscovery `httpx-toolkit` v1.9.x（Kali Rolling；注意与 Python 包 `httpx` 0.x 同名冲突） ｜ 前提：授权目标；`-tech-detect` 可被伪造响应头影响，需回到原始响应头核对 ｜ 占位符：`<TARGET_URL>`、`<URL_LIST>` ｜ 证据状态：靶场实测

## 调用与 JSON 输出

`httpx-toolkit -u <TARGET_URL> -status-code -title -tech-detect -silent`
条件：对单个 URL 快速确认存活、状态码、页面标题与技术栈时使用。
作用：-u 指定单个 URL；-status-code 输出状态码、-title 输出页面标题、-tech-detect 根据响应头/正文指纹给出技术栈；-silent 只输出结果行。
`httpx-toolkit -u <TARGET_URL> -status-code -title -tech-detect -json -silent`
条件：需要结构化结果（后续用 jq/脚本解析）时使用。
作用：-json 输出单行 JSON，含 `timestamp`、`url`、`status_code`、`title`、`webserver`、`tech`、`content_length`、`time` 等字段。
`httpx-toolkit -u <TARGET_URL> -status-code -server -silent`
条件：怀疑 `-tech-detect` 被伪造 Server 头误导，需要看工具解析出的 Server 值时使用。
作用：-server 输出响应头中的 Server 值；目标返回多行 `Server` 时都会列出，据此与 `curl -D -` 的原始头核对。

## 批量列表、过滤与并发

`httpx-toolkit -l <URL_LIST> -status-code -title -silent`
条件：已有一行一个 URL 的清单（如目录扫描或子域校验产物）需要批量探测时使用。
作用：-l 读 URL 列表，输出每条的 `URL [状态码] [标题]`。
`httpx-toolkit -l <URL_LIST> -mc 200 -silent`
条件：只关心 200 响应（排除 401/403/404/5xx）时使用。
作用：-mc 指定匹配的状态码列表，仅输出 200 的条目。
`httpx-toolkit -l <URL_LIST> -fc 404 -silent`
条件：需要保留除 404 外的全部结果（如 200、301、401、403）时使用。
作用：-fc 指定过滤掉的状态码，`-fc 404` 不输出 404 条目。
`httpx-toolkit -l <URL_LIST> -status-code -threads 1 -silent`
条件：需要串行请求便于抓包对照或降低对目标的并发压力时使用。
作用：-threads 1 将并发降为 1；请求仍逐条发出，结果顺序稳定。

## 技术栈误报与正确解读

`curl -sS -D - -o /dev/null <TARGET_URL>`
条件：需要核对 httpx `-tech-detect`/`-server` 结果是否被伪造头带偏时使用；也可用于确认状态行与响应头顺序。
作用：-s 静默、-S 失败仍显示错误、-D - 把响应头打到 stdout、-o /dev/null 丢弃正文；可看到全部 `Server` 行与 `X-Powered-By` 等头。

- Web 响应可同时携带真实 `Server`（如 `Werkzeug/<版本> Python/<版本>`）与伪造的 `Server: nginx/<版本>`；`-tech-detect` 会把两行都当指纹，输出同时含 `Nginx` 与 `Flask`，把伪造值当真实版本。
- 正确做法：以 `curl` 得到的原始响应头（多行 `Server`、`X-Powered-By` 等）为准，或加 `-server` 核对；结论以原始响应头为准（详见 [中间件版本线索.md](../操作命令卡/中间件版本线索.md)）。

## 预期输出与失败分支

- 基本输出格式：`<TARGET_URL> [200] [标题] [Flask:x.y.z,Nginx:x.y.z,Python:x.y.z]`；无标题时只有 `[状态码]`，如 `[401]`。
- JSON 含 `"webserver":"..."`、`"tech":[...]`、`"status_code":200`、`"content_length":<字节数>`、`"time":"<耗时>"`、`"timestamp":"<带时区的 ISO8601 时间>"`；`-server` 在响应中有多个 `Server` 头时会列出多个值。
- 列表探测中 200/401/404 等各按实际返回；`-mc 200` 只留下 200 的条目，`-fc 404` 去掉 404 后其余保留；`-threads 1` 串行结果稳定。https 打到明文 HTTP 端口通常无输出（协议不匹配），不代表端口关闭。
- 命令报 `No such option ...` 或行为像 Python HTTP 客户端 → 调用的是 `/usr/bin/httpx`（Python httpx 0.x），改用 `httpx-toolkit`。
- 输出为空 → 区分协议错误（https 打到 http 端口）、目标不可达、被过滤；先用 `curl` 复核一个 URL。
- 批量结果中状态码异常一致 → 检查是否被 WAF/CDN 统一拦截（见 [结果判读.md](结果判读.md)）。

## 对应检测观测

- 批量 HTTP 探测在 Web 访问日志中表现为固定 UA 的连续请求序列；`-threads 1` 降低并发但请求模式仍可识别。
- 对 404/401 的响应长度差异可辅助判断 WAF 返回页，报告中保留响应长度字段（JSON 的 `content_length`）。

## 来源与许可

- httpx-toolkit v1.9.x（ProjectDiscovery，MIT），Kali Rolling 靶场实测；项目自行补写，MIT 许可。
