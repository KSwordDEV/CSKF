# ClickFix/FileFix 类交互诱导演示（R-IA-11）

- 服务：ClickFix/FileFix 类伪造验证页与剪贴板/运行框路径的隔离靶场复现 ｜ 端口：本地 HTTP `<PORT>/TCP` ｜ 动作：渲染伪造验证页面、验证浏览器剪贴板写入与用户手势限制、检查页面脚本特征及 PowerShell/剪贴板日志判读 ｜ 工具：Microsoft Edge headless 159.0.4402.78、Windows PowerShell 5.1、Python http.server、Select-String ｜ 适用系统与版本：Windows 10 Pro 19045；Edge Chromium 内核与 PowerShell 版本以实际主机为准 ｜ 前提：仅在本机隔离页面和模拟数据上测试；不向真实用户投递；剪贴板与 Win+R 操作只在获授权的测试机进行 ｜ 占位符：`<URL>`、`<HTML_PAGE>`、`<WEB_DIR>`、`<LISTEN_ADDR>`、`<PORT>`、`<PROFILE_DIR>`、`<COMMAND_TEXT>`、`<PATTERN>`、`<SCRIPT_FILE>`、`<EDGE_EXE>` ｜ 证据状态：靶场实测

## 隔离页面与剪贴板观测

`py -m http.server <PORT> --bind <LISTEN_ADDR> --directory <WEB_DIR>`
条件：需要在本地提供自写伪造验证页面做浏览器渲染与脚本行为验证时使用；`<LISTEN_ADDR>` 选仅本机可达的回环地址，`<PORT>` 选未占用端口，`<WEB_DIR>` 只放隔离测试页面。
作用：本机启动静态服务后页面可通过回环 URL 加载；服务日志记录页面 GET，测试结束后应停止服务并清理页面与临时配置目录。
`Invoke-WebRequest -UseBasicParsing '<URL>' -OutFile '<HTML_PAGE>'`
条件：需要把页面保存为副本做关键字检索和证据固定时使用；`<URL>` 指向隔离页面，`<HTML_PAGE>` 为保存路径。
作用：本机从隔离服务成功保存页面；响应内容应检查 `Content-Type`、脚本标签与提示文案，若页面依赖远端脚本或跳转，需在授权范围内记录完整请求链。
`Select-String -Path '<HTML_PAGE>' -Pattern '<PATTERN>'`
条件：需要在页面副本中查找剪贴板写入、命令文本与伪验证按钮特征时使用；`<PATTERN>` 可填写 `clipboard|writeText|powershell|cmd.exe|mshta|verify|button` 等。
作用：本机页面包含 `navigator.clipboard`、`writeText`、按钮点击处理与 PowerShell/命令行文本等关键字；静态命中说明页面具备诱导复制的实现线索，不能单独证明用户点击或剪贴板已被改写。
`"<EDGE_EXE>" --headless=new --disable-gpu --no-sandbox --no-first-run --user-data-dir="<PROFILE_DIR>" --virtual-time-budget=2500 --dump-dom "<URL>"`
条件：需要验证页面在真实 Chromium 内核中的渲染结果、按钮状态与脚本错误分支时使用；`<EDGE_EXE>` 为 Edge 路径，`<PROFILE_DIR>` 为隔离配置目录。
作用：本机 Edge headless 渲染页面并输出 DOM；页面通过脚本自动触发按钮点击时，剪贴板写入 Promise 返回 `NotAllowedError`，并在 DOM 中记录该结果，说明没有用户激活时浏览器会拒绝 `navigator.clipboard.writeText`；真实诱导链需要用户手势点击或粘贴。
`Set-Clipboard -Value '<COMMAND_TEXT>'; Get-Clipboard -Raw`
条件：仅在获授权的隔离测试机上验证剪贴板读写与命令文本外观时使用；`<COMMAND_TEXT>` 用无副作用的测试字符串，执行前记录并恢复原剪贴板内容。
作用：本机设置测试文本后 `Get-Clipboard -Raw` 返回相同内容，说明可用 PowerShell 观测剪贴板；测试机上的剪贴板操作会影响其他程序，演练结束应恢复原值，不把真实凭据或攻击命令写入演示记录。
`Select-String -Path '<SCRIPT_FILE>' -Pattern '<PATTERN>'`
条件：需要对用户可能复制的脚本或命令片段做静态检查时使用；`<SCRIPT_FILE>` 为隔离副本，`<PATTERN>` 可检索 `Set-Clipboard`、`Invoke-Expression`、`DownloadString`、`-EncodedCommand`、`Start-Process` 等。
作用：定位脚本中的执行、下载与窗口隐藏参数；本机仅做文本检索，不执行该脚本，最终判断应结合命令行日志、进程树与用户确认。

## 预期输出与失败分支

- 本机实测覆盖：Python 静态服务加载隔离页面；`Invoke-WebRequest` 保存页面；`Select-String` 检查页面脚本特征；Edge headless `--dump-dom` 渲染页面并观察到自动点击剪贴板写入返回 `NotAllowedError`；PowerShell `Set-Clipboard`/`Get-Clipboard -Raw` 读写测试文本并恢复原值。
- 常见失败包括：非安全上下文或 `file://` 下没有 `navigator.clipboard`；没有用户激活导致 `NotAllowedError`；浏览器策略禁止剪贴板或页面脚本被 CSP 阻止；headless 无界面导致按钮不可见或页面不触发；PowerShell 执行策略/受限语言模式阻止后续命令；用户未打开运行框或未粘贴。
- 成功诱骗依赖页面文案、按钮位置、剪贴板内容与实际用户操作；交互式复现只在授权测试机的隔离桌面进行：打开自写页面，由测试人员手动点击按钮，再用 `Get-Clipboard -Raw` 核对复制内容，不向真实用户展示伪造页面，也不执行剪贴板中的未知命令。
- Win+R/资源管理器路径粘贴属于用户交互链路，本机非交互环境未自动执行；本卡与 [HTML-smuggling.md](HTML-smuggling.md) 的浏览器页面分析、[脚本宿主与安装器.md](脚本宿主与安装器.md) 的脚本宿主检查可组合使用，只记录占位命令和隔离页面。

## 对应检测观测

- 浏览器/代理侧关注伪造验证页面的 HTML 请求、页面标题与脚本特征、是否请求剪贴板权限；终端关注资源管理器/浏览器启动 PowerShell、cmd、mshta 等进程及其命令行参数。
- Windows 侧可关注 PowerShell ScriptBlock/模块日志、进程创建事件、RunMRU 注册表项、用户剪贴板工具或 EDR 剪贴板监控告警；具体事件可用性取决于审计策略与终端版本，本机未在非管理员环境读取安全日志。
- 页面侧检测可关注 `navigator.clipboard.writeText`、伪验证按钮、隐藏/混淆命令文本以及页面自动聚焦行为；不要把正常网站的“复制”按钮或普通剪贴板操作误判为 ClickFix。
- 本机测试只在回环服务与隔离页面内进行，未向真实用户展示；若出现真实域名外连、真实剪贴板敏感内容或未知进程执行，应停止演练并检查来源。

## 来源与许可

- 项目自行补写，MIT 许可；在 Windows 10 Pro 19045（PowerShell 5.1）与 Microsoft Edge 159.0.4402.78 headless 隔离环境中完成本地页面渲染、剪贴板权限与 PowerShell 剪贴板读写测试，未诱导真实用户。
- 浏览器 Clipboard API 与用户激活要求参考 MDN/WHATWG 文档；PowerShell 与 Windows 事件日志行为参考 Microsoft 官方文档；工具按各自许可使用。
- 卡片不包含真实投递地址、真实用户、真实凭据或测试夹具字面值；URL、目录、端口、配置目录、命令文本与检索模式均以占位符表示。
