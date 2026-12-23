# HTML smuggling 与下载链（R-IA-06）

- 服务：HTML smuggling 页面与浏览器端解码/下载链的本地复现和观测 ｜ 端口：本地 HTTP `<PORT>/TCP` ｜ 动作：在隔离 HTTP 服务上加载含 base64/Blob 的 HTML，检查浏览器端解码结果、下载相关 DOM 与网关侧文件特征 ｜ 工具：Microsoft Edge headless 159.0.4402.78、Windows PowerShell 5.1、Python http.server、Select-String ｜ 适用系统与版本：Windows 10 Pro 19045；Python 3 的 `http.server` 与 Edge Chromium 内核按实际安装版本执行 ｜ 前提：仅加载自写隔离页面；不向真实用户投递；浏览器 headless 的下载、弹窗、剪贴板与权限行为受版本和策略影响 ｜ 占位符：`<URL>`、`<HTML_PAGE>`、`<WEB_DIR>`、`<LISTEN_ADDR>`、`<PORT>`、`<PROFILE_DIR>`、`<PATTERN>`、`<DOWNLOAD_DIR>`、`<EDGE_EXE>` ｜ 证据状态：靶场实测

## 隔离页面与静态特征

`py -m http.server <PORT> --bind <LISTEN_ADDR> --directory <WEB_DIR>`
条件：需要在本地隔离目录提供 HTML 页面做浏览器行为验证时使用；`<LISTEN_ADDR>` 选择仅本机可达的回环地址，`<PORT>` 选择未占用端口，`<WEB_DIR>` 仅放自写测试页面。
作用：本机启动静态服务后，`Invoke-WebRequest` 对测试页面返回 200，服务日志记录 GET 路径；服务只在测试期间运行，结束后应停止进程并清理临时页面。
`Invoke-WebRequest -UseBasicParsing '<URL>' -OutFile '<HTML_PAGE>'`
条件：需要从自有本地服务或已授权 URL 抓取页面做静态检查时使用；`<URL>` 指向隔离页面，`<HTML_PAGE>` 为保存的副本。
作用：本机从本地隔离服务成功下载页面文本；若页面使用重定向、认证或压缩响应，应记录最终 URL、状态码与 `Content-Type`，不要只依据单个响应体下结论。
`Select-String -Path '<HTML_PAGE>' -Pattern '<PATTERN>'`
条件：需要在页面副本中定位 base64 解码、Blob、对象 URL 或 download 属性等关键字时使用；`<PATTERN>` 填写正则或关键字，例如 `atob|Blob|createObjectURL|download`。
作用：本机页面包含 `atob`、`Blob`、`URL.createObjectURL` 与 `download` 等特征；这些静态线索说明内容由浏览器脚本拼接，不能单独证明用户已保存文件或网关无法识别 MIME。

## 浏览器端解码与下载链

`"<EDGE_EXE>" --headless=new --disable-gpu --no-sandbox --no-first-run --user-data-dir="<PROFILE_DIR>" --virtual-time-budget=2500 --dump-dom "<HTML_PAGE>"`
条件：需要验证页面在 Chromium 内核中执行后 DOM 是否生成解码数据与 Blob URL 时使用；`<EDGE_EXE>` 为 Edge 可执行文件路径，`<PROFILE_DIR>` 使用隔离配置目录，`<HTML_PAGE>` 可用 file URL 或本地 HTTP URL。
作用：本机 Edge headless 执行隔离页面后，`--dump-dom` 输出中出现解码后的 payload 属性及 Blob 字节数与 `blob:` 前缀，证明 base64→bytes→Blob 的构造在浏览器端完成；若页面脚本触发锚点下载，headless 进程可能等待下载/弹窗而不退出，需设置超时并清理该配置目录的 Edge 进程。
`Get-ChildItem -LiteralPath '<DOWNLOAD_DIR>' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 5 Name,Length,LastWriteTime`
条件：需要在受控下载完成后确认最近落盘文件、大小与时间时使用；`<DOWNLOAD_DIR>` 为隔离的浏览器下载目录，不应指向用户日常下载目录。
作用：按修改时间列出最近文件，便于与 HTTP 日志中的 GET 时间、响应大小和哈希对照；本机 headless 的锚点下载分支未作为已完成下载证据，需在交互式浏览器或受控下载目录中复核。
`Get-FileHash -Algorithm SHA256 (Get-ChildItem -LiteralPath '<DOWNLOAD_DIR>' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName`
条件：需要为隔离下载目录中最新文件记录 SHA-256 指纹并与网关/工单记录比对时使用；执行前确认目标文件来自本次自写测试页面。
作用：输出 SHA-256 便于固定证据和比较不同浏览器/代理下的文件是否一致；若目录为空或没有权限，命令会报错，不应据此判断下载链未发生。

## 预期输出与失败分支

- 本机实测覆盖：在 Windows 隔离目录启动 Python 静态服务，用 `Invoke-WebRequest` 抓取页面，用 `Select-String` 查找脚本特征；用 Edge headless `--dump-dom` 验证 base64 解码与 Blob 创建结果；确认自动点击下载会使 headless 进程挂起，因此未将未完成的下载作为证据。
- 常见失败包括：页面 base64 非法导致 `atob` 抛 `InvalidCharacterError`；CSP 禁止内联脚本或 `blob:`；浏览器策略阻止自动下载；headless 无界面等待弹窗/下载导致超时；目标返回 HTML 但实际下载由服务端 `Content-Disposition` 或代理重写决定。
- HTML smuggling 的优势在于浏览器本地拼接文件，但代理/网关仍能看到页面 HTML、响应大小、MIME、下载文件类型与签名/沙箱结果；若网关只检查扩展名，应结合下载文件名、魔数与 `File`/Office 结构判断，不能仅依赖 URL 或扩展名。
- 浏览器版本差异、CSP、`download` 属性、用户手势限制、代理缓存与 CDN 缓存都会改变结果；测试时应记录 Edge 版本、页面哈希、HTTP 响应摘要和是否触发下载，避免把静态页面当作已执行投递。
- 本卡与 [文件容器投递.md](文件容器投递.md) 的 MOTW/容器检查、[ClickFix类交互诱导.md](ClickFix类交互诱导.md) 的浏览器剪贴板交互可组合分析；页面内容只在隔离环境运行。

## 对应检测观测

- 代理、DNS 与网关日志关注：页面请求的 URL、Host、User-Agent、响应 `Content-Type` 与 `Content-Disposition`、页面 HTML 大小、同一下载会话内是否出现后续大文件下载或可疑扩展名。
- 终端侧关注浏览器下载目录的新文件、`Zone.Identifier` 标记、文件哈希、浏览器进程子进程与下载后立即执行的进程链；浏览器策略/EDR 可记录下载来源与是否被阻止。
- 页面内 `atob`、`Blob`、`createObjectURL`、`download` 等关键字可用于静态检索，但不是所有正常前端都不使用这些接口；应结合文件是否落盘、文件类型和用户交互链判断。
- 本机测试只访问回环静态服务，不产生真实外联；若观测到代理外连、真实域名解析或用户下载目录写入，应检查是否有其他程序或测试污染。

## 来源与许可

- 项目自行补写，MIT 许可；在 Windows 10 Pro 19045 与 Microsoft Edge 159.0.4402.78 headless 隔离环境中，对自写 HTML 页面完成本地行为验证，未对真实用户或第三方站点投递。
- HTML、Blob、URL.createObjectURL 与浏览器下载行为参考 MDN/WHATWG 与 Chromium 文档；Python http.server、PowerShell 按各自许可使用。
- 卡片不包含真实目标、真实用户、真实凭据或测试夹具字面值；URL、页面路径、端口、配置目录与关键字均以占位符表示。
