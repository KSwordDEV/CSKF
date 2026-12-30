# HTTP Basic 与 GET 认证口令测试（R-KALI-081）

- 服务：HTTP Web 应用（Basic/Digest/NTLM 头认证与 GET 查询表单登录） ｜ 端口：HTTP `<PORT>`（80/443 或自定义；HTTPS 用 `https-get`/`https-get-form` 或 `-S`） ｜ 动作：识别 401/`WWW-Authenticate` 认证机制、用 curl 建立成功/失败基线、用 hydra `http-get`/`http-get-form` 做低并发口令字典测试 ｜ 工具：`curl`、`hydra` ｜ 适用系统与版本：Linux（Kali Rolling 包入口；curl 8.x、hydra 9.9；按 curl 手册与 hydra v9.9 `hydra-http.c`/`hydra-http-form.c`/`hydra.c` 源码核对） ｜ 前提：目标已授权并限定时间窗；Basic 与 GET 表单凭据可能明文出现在 HTTP、URL 查询串、代理与访问日志中，只在 HTTPS 或隔离授权环境测试；禁止对真实账户无限制尝试，先核对锁定/限速；先确认认证机制是头认证还是表单，不要把 GET 表单与 `http-post-form` 混用 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<USER>`、`<PASS>`、`<PASSWORDS>`、`<OUT>` ｜ 证据状态：文档核对

## 认证机制识别与 curl 基线

`curl -sS -D - -o /dev/null --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：测试前确认受保护路径的 401/403 响应与 `WWW-Authenticate` 机制时使用；不发送凭据；HTTPS 目标换 `https://` 并核对证书，`-D -` 只打印响应头、`-o /dev/null` 丢弃正文。
作用：`-sS` 静默但显示错误、`-D -` 把响应头写到 stdout、`-o /dev/null` 丢弃正文、`--max-time 10` 设超时；401 响应应带 `WWW-Authenticate: Basic`/`Digest`/`NTLM` 与 realm，据此选择 hydra `http-get` 的 `A=BASIC|MD5|NTLM`，或确认是否 GET 表单。
`curl -sS -o /dev/null -w '%{http_code}\n' -u '<USER>:<PASS>' --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：已有授权测试凭据，需要核对 Basic 认证成功/失败基线时使用；只在 HTTPS 或授权靶场发送，避免口令明文过网；`-u` 默认直接发送 Basic（Digest 加 `--digest`、NTLM 加 `--ntlm`），用户名不能含冒号；不带 `--fail` 时 401 的 curl 退出码仍可能是 0，判断要看 `%{http_code}` 而不是只看退出状态。
作用：`-u` 生成 Authorization 头（`-u user:pass` 默认按 Basic 预发；Digest/NTLM 需显式加 `--digest`/`--ntlm`，或加 `--anyauth` 由服务器质询选择）；`-o /dev/null` 丢弃正文；`-w '%{http_code}\n'` 只打印 HTTP 状态码；2xx 表示认证通过，401 表示失败/需要认证，403 可能是认证通过但无权限（不能直接当口令错误），302 需看是否跳转登录页；用错误与正确凭据对比状态后再运行 hydra。

## hydra 头认证与 GET 表单

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -f -V -o <OUT> <TARGET_IP> http-get '/<PATH>'`
条件：授权目标使用 HTTP Basic/Digest/NTLM 头认证（401 + `WWW-Authenticate`）并需要字典测试时使用；`'/<PATH>'` 必须以 `/` 开头；默认 Basic，Digest 用 `'/<PATH>:A=MD5'`、NTLM 用 `'/<PATH>:A=NTLM'`（Basic 失败后 Hydra 也会按响应头的 NTLM/Digest 探测）；HTTPS 改用 `https-get`（默认 443）或在 `http-get` 前加 `-S`；`-t 2` 低并发，按锁定策略降低或停止。
作用：`-l` 用户、`-P` 口令字典、`-s` 端口（默认 80）、`-t 2` 低并发、`-f` 首个命中即停、`-V` 显示尝试、`-o <OUT>` 保存命中；`http-get` 发送 GET 并带 Authorization 头，命中输出 `[<PORT>][www] host: <TARGET_IP> login: <USER> password: ...`；路径串后可接可选段 `:A=...`、`:H=Name\: value`（自定义头，冒号需转义）、`:F=...`/`:S=...`、`:R=failure` 或 `:R=location=/dashboard`，选项必须为 `X=value` 形式且 `F=`/`S=` 放最后。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 2 -f -V -o <OUT> <TARGET_IP> http-get-form '/<PATH>:username=^USER^&password=^PASS^:F=invalid credentials'`
条件：授权目标使用 GET 查询表单登录（凭据出现在 URL 查询串，不是 Basic/Digest/NTLM 头认证）时使用；字段名、路径首 `/` 与失败文本从浏览器或 curl 基线取得；GET 凭据会进入 URL、代理与访问日志，优先 HTTPS/隔离靶场，POST 表单改用 [登录口测试.md](登录口测试.md)；`S=` 与 `F=` 只能选一个，失败串必须能区分失败页。
作用：`http-get-form` 将参数拼入查询串并发送 GET，`^USER^`/`^PASS^` 由字典替换（base64 场景可用 `^USER64^`/`^PASS64^`）；`F=` 表示响应出现该串即失败（默认判据），`S=` 表示出现即成功；`-t 2` 低并发、`-f` 首个命中即停、`-V`、`-o <OUT>` 保存命中；可选段支持 `C=/page` 预取 Cookie、`H=Name\: value` 加头、`g` 跳过预请求、`1=` 把 401 视为失败；`-d` 可查看发送/响应但会打印候选凭据，不写入仓库。

## 预期输出与失败分支

- 机制判断：401 带 `WWW-Authenticate: Basic` → 使用 `http-get`（默认 Basic）；带 `Digest` → curl 用 `--digest`、hydra 用 `http-get '/<PATH>:A=MD5'`；带 `NTLM` → curl 用 `--ntlm`、hydra 用 `:A=NTLM`；401 无 `WWW-Authenticate` 或返回登录页时可能是应用自定义 401/WAF/表单，不要直接套 Basic 字典；403 可能是已认证无权限，不能当作口令错误；302 可能是登录页跳转，需用 curl 看 Location 或用 `:R=failure`/`:R=location=...` 明确判据。
- Hydra `http-get` 判定（hydra 9.9 `hydra-http.c` 注释与 `usage_http`）：无 `F=`/`S=` 时普通 **2xx 判成功**，**3xx 重定向由 `R=` 策略控制且默认 `success`**（仅为历史兼容），401、403、404、5xx 默认判失败（源码注释明确旧版本曾把 403/404 默认当成功，现已改为须显式 `S=`/`F=` 才可改变）；`R=` 合法值为 `success`、`failure`、`location=/dashboard` 这类 `location=` 值，可用 `:R=failure` 或 `:R=location=/dashboard` 收紧 3xx，不能只凭 found 下结论。
- Hydra 模块参数错误：`http-get` 参数以 `/` 或 `http://`/`https://` 开头均可，否则报 `The web page you supplied must start with a "/", "http://" or "https://"...`；`http-get-form` 参数不以 `/` 开头则报 `optional parameter must start with a '/' slash!`；选项格式不是 `X=value` 会报 `optional parameters must have the format X=value`；未知认证类型会告警 `unknown http auth type`；`F=` 与 `S=` 同时写或条件字符串不是最后会被错误解析；含冒号的头部值要写 `\:`；URL 目标语法与 `-s` 同时给端口时端口冗余，本卡统一用主机 `-s <PORT> http-get/http-get-form '<参数>'` 旧语法。
- GET 表单边界：`http-get-form` 不是 Basic 头认证模块，失败串写成页面公共词会把所有尝试误报命中；先在浏览器/curl 用错误口令确认唯一失败串并写成最后一段；字段值含 `&`、引号或特殊字符时按实际请求编码并确保整段用单引号包住；GET 凭据会进 URL/日志，优先改用 POST 表单（见 [登录口测试.md](登录口测试.md)）或避免在共享环境使用；`/login:username=^USER^&password=^PASS^:F=...` 这类旧语法中，若服务端对失败返回 401，可加可选段 `1=` 把 401 判为失败，但正常 GET 表单应先用失败页文本判据。
- curl 行为：`-sS` 不隐藏错误，`--max-time` 防止挂起；不带 `--fail` 时 401 的退出码通常是 0，要用 `-w '%{http_code}'` 或 `-i` 判读；`-D -` 只给响应头、`-i` 给头+正文；`-u user:pass` 默认预发 Basic，Digest/NTLM 需 `--digest`/`--ntlm`；用户名含冒号无法用 `-u` 正确拆分，密码含冒号可保留；把正确/错误凭据的 200/401/403/302 与 `WWW-Authenticate` 对照后再决定 hydra 参数。
- 账户锁定与限速：先核对应用/反向代理认证失败阈值，用 `-t 2` 或更低并发、小字典并在命中后 `-f` 停止；出现 429、账户锁定或 WAF 拦截时立即停止并记录策略；`-o <OUT>`、`-d`、curl 命令行及 shell 历史中的测试凭据按敏感材料保护。

## 对应检测观测

- 访问日志与反向代理：同一来源 IP 对同一受保护路径的短时连续 GET，401 与 200/302 交织；请求头含 `Authorization: Basic ...`（Base64 可解码为账号口令），或 GET 表单的查询串中出现 `username=...&password=...`；Hydra 的 User-Agent 与请求节奏可作为辅助特征，但不要只凭 UA 判定。
- 应用侧：认证失败计数、账户锁定事件、限速/429 与 WAF 告警；Basic 认证失败通常出现在 Web 服务器/反向代理认证日志，GET 表单失败则出现在应用登录日志与 URL 查询日志；成功认证后出现受保护页面访问或会话 Cookie 下发。
- 端点与产物：测试机出现 `curl`/`hydra` 进程以及 `-o <OUT>` 命中文件；`-V`/`-d` 终端输出、curl 命令行与代理历史可能泄露真实凭据；`http-get`/`http-get-form` 的 found 行与 401/302 噪声需与授权测试窗口、源 IP 和时间线对应。相关卡见 [curl认证与Cookie.md](curl认证与Cookie.md)、[登录口测试.md](登录口测试.md)。

## 来源与许可

- 本卡为文档核对：按上游源码、curl 手册与 Kali 工具页核对命令、默认值与判定边界；未对真实 HTTP 认证端点执行口令测试。项目自行补写，教程文字 MIT 许可。
- 来源：hydra v9.9 `hydra-http.c`（http-head/get/post 认证 Basic/Digest MD5/NTLM、A=/H=/F=/S=/R= 选项与 9.9 响应分类）、`hydra-http-form.c`（GET 表单语法、可选段与 401 处理）、`hydra.c`（服务名、路径必须以 `/` 开头与 HTTPS 映射），<https://github.com/vanhauser-thc/thc-hydra/tree/v9.9>；Kali hydra 包信息（9.9-1），<https://pkg.kali.org/pkg/hydra>；curl 手册（`-u`、`-o`、`-w`、`-D`、`-i`、`--digest`、`--ntlm`、`--fail`、`--max-time`），<https://curl.se/docs/manpage.html>、<https://github.com/curl/curl/tree/master/docs/cmdline-opts>；取得 2026-12-28；仅核对参数与行为，未复制源码；许可按上游仓库：hydra AGPL-3.0、curl 按上游许可（<https://curl.se/docs/copyright.html>）。
