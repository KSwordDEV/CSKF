# postMessage 与前端消息通道配置检查

适用系统与版本：现代浏览器（HTML Living Standard `Window.postMessage`）、Electron 桌面端（Chromium/Electron 若干大版本，以现场版本为准）、前端构建产物（JavaScript/TypeScript） ｜ 权限与前提：只读访问前端源码、构建产物与 Electron 主进程/预加载配置；日志观测依赖已部署的前端遥测或桌面端审计；不执行未授权跨窗口消息、不修改应用代码或 CSP ｜ 完整命令：见下节，覆盖 `postMessage`/`message` 监听器静态检索、origin 校验与目标 origin 白名单核对、消息类型白名单与敏感数据调用点、Electron `webPreferences` 与导航拦截基线 ｜ 预期输出或字段样例：`addEventListener('message', ...)` 调用点及相邻 `event.origin`/`event.source` 校验、`targetWindow.postMessage(payload, targetOrigin)` 的 `targetOrigin` 取值、Electron `nodeIntegration`/`contextIsolation`/`sandbox` 与 `setWindowOpenHandler`/`will-navigate` 配置 ｜ 失败或空结果判据：代码压缩/混淆后检索命中不完整，需回到源码或 sourcemap 核对；无前端消息日志时不能凭空判定无异常调用；仅检查 `event.origin` 不代表校验正确（`*`/字符串包含/大小写与端口差异需逐条核对） ｜ 对应事件与日志字段：浏览器端遥测/控制台日志 `<FRONTEND_LOG_PATH>`、Electron 主进程日志 `<DESKTOP_LOG_PATH>`；字段 `event.origin`、`event.data.type`、`event.source`、`targetOrigin`、`channel`、`sourceUrl`、`frameUrl`、CSP `frame-ancestors`；无通用标准事件 ID，写卡时核对应用埋点字段名 ｜ 来源与许可：HTML Living Standard `postMessage` 与 Window消息安全、MDN `Window.postMessage`/`MessageEvent`、Electron Security Tutorial 与 `webPreferences` 文档、OWASP WSTG Client-Side Testing；库内自写 MIT；取得 2026-12-24；仅用于授权代码与隔离验证 ｜ 证据状态：文档核对

## 适用系统与版本

- `postMessage` 是跨窗口/跨 iframe 消息通道，浏览器按 `targetOrigin` 限制投递目标，接收方须自行校验 `event.origin`（及必要时 `event.source`）；接收端使用 `*` 监听或仅做子串匹配会把消息暴露给任意来源窗口。
- 发送端 `targetOrigin` 为 `*` 时，消息内容可被任意来源窗口接收；若载荷含令牌、会话标识、用户资料或内部状态，属于配置风险。
- 消息类型白名单：接收端应显式校验 `event.data` 的结构与 `type` 枚举，避免在 `switch`/反序列化分支中把消息内容直接交给 DOM 写入、导航、`eval`、IPC 或特权接口。
- Electron 桌面端额外关注 `nodeIntegration`、`contextIsolation`、`sandbox`、`webSecurity`、`allowRunningInsecureContent` 与 `will-navigate`/`setWindowOpenHandler`；预加载桥接（预加载脚本暴露给渲染进程的 API）若转发 `message` 事件，必须校验来源与参数类型。
- CORS 是 HTTP 资源读取边界，与 `postMessage` 的消息投递边界不同；CORS 配置参见 [CORS与跨域消息](../../Web安全/CORS与跨域消息/README.md) 与 B-WEB-09（本卡不重复 CORS 检查）。

## 权限与前提

- 只读读取源码、构建产物、CSP 头与 Electron 配置文件；不运行未知前端脚本，不向真实用户会话注入消息。
- 静态检索只给候选点，须人工阅读相邻校验逻辑；打包后的代码可能改写变量名或常量，优先在源码仓库检索。
- 日志观测依赖应用自身埋点或桌面端审计框架：记录消息来源 origin、类型、目标 origin 与拒绝原因，且对载荷做脱敏（不记录令牌、Cookie 或个人数据）。
- 隔离验证用例仅在授权测试环境执行，使用自有测试页面与占位域名，不对第三方站点投递消息。
- 占位符 `<SRC_DIR>`、`<BUILD_DIR>`、`<FRONTEND_LOG_PATH>`、`<DESKTOP_LOG_PATH>`、`<ALLOWED_ORIGIN>`、`<DOMAIN>`、`<LOG_PATH>` 按现场替换。

## 完整命令

```bash
# 1) 静态检索：发送端 postMessage 与接收端 message 监听候选点
rg -n "postMessage\s*\(|addEventListener\(\s*['\"]message['\"]|onmessage\s*=" <SRC_DIR> --glob '!*.min.js' | head -80

# 2) 核查 targetOrigin 与 event.origin 的写法（重点标记 "*"、子串匹配与缺失校验）
rg -n "postMessage\s*\([^)]*,\s*['\"]\*['\"]|event\.origin|e\.origin|msg\.origin" <SRC_DIR> --glob '!*.min.js' | head -80

# 3) 消息类型与敏感数据调用点：定位 type 分支、DOM 写入与跳转/存储/IPC 调用
rg -n "event\.data|e\.data|msg\.data" <SRC_DIR> --glob '!*.min.js' | head -80
rg -n "innerHTML|outerHTML|document\.write|location\.href|window\.open|localStorage|sessionStorage|ipcRenderer" <SRC_DIR> --glob '!*.min.js' | head -80

# 4) CSP 与响应头基线（只读请求自有测试入口或查看网关/构建配置）
curl -sSI "https://<DOMAIN>/" | grep -iE 'content-security-policy|frame-ancestors|x-frame-options' || true
rg -n "frame-ancestors|frame-src|child-src|sandbox" <BUILD_DIR> --glob '*.{html,json,conf}' | head -40

# 5) Electron 配置基线：主进程与预加载脚本中的 webPreferences 与导航钩子
rg -n "nodeIntegration|contextIsolation|sandbox|webSecurity|allowRunningInsecureContent|will-navigate|setWindowOpenHandler|ipcMain\.handle|ipcRenderer" <SRC_DIR> --glob '*.{js,ts,mjs,cjs}' | head -80
```

```powershell
# Windows 前端/桌面端遥测日志：按来源 origin 与消息类型聚合，查看拒绝记录
$log = '<FRONTEND_LOG_PATH>'
Get-Content -LiteralPath $log -Encoding UTF8 |
  Where-Object { $_ -match 'postMessage|message-channel|origin-rejected' } |
  Select-String -Pattern 'origin=(?<origin>[^ ]+)|type=(?<type>[^ ]+)|action=(?<action>\S+)' |
  Select-Object -First 40 |
  ForEach-Object { '{0} | {1} | {2}' -f $_.Matches.Groups['origin'].Value, $_.Matches.Groups['type'].Value, $_.Matches.Groups['action'].Value }
```

参数就地说明：`rg -n` 输出匹配行号，`--glob '!*.min.js'` 跳过压缩产物；第二条聚焦 `*` 目标 origin 与 `event.origin` 校验写法；第三条定位消息数据进入 DOM/导航/存储/IPC 的位置；`curl -sSI` 只发 HEAD 请求查看响应头；PowerShell 只读按行筛选并提取 `origin`/`type`/`action` 字段，实际应用埋点字段名以 `<FRONTEND_LOG_PATH>` 格式核对。

## 预期输出或字段样例

- 静态检索输出（合成路径与代码行）：

```text
src/embed/widget.ts:42:  targetWin.postMessage({ type: 'AUTH_RESULT', token: '<TOKEN>' }, '*')
src/embed/host.ts:18:    window.addEventListener('message', (event) => {
src/embed/host.ts:19:      if (event.origin.includes('<ALLOWED_ORIGIN>')) { handle(event.data) }
```

判读：发送端 `targetOrigin='*'` 且载荷含凭据字段、接收端用 `includes` 做 origin 校验，均为配置基线偏离（例如 `https://<ALLOWED_ORIGIN>.evil.example` 可通过子串匹配）。应使用精确全等或已批准的 origin 集合，并校验 `event.source` 与 `event.data.type`。
- Electron 配置样例（合成）：`nodeIntegration: true`、`contextIsolation: false`、`sandbox: false` 同时出现，且预加载脚本直接透传 `message` 到 `ipcRenderer`，属于需要收紧的基线。
- 遥测日志样例（合成字段，不含真实数据）：

```text
origin=https://<ALLOWED_ORIGIN> type=AUTH_RESULT action=origin-rejected sourceUrl=https://<DOMAIN>/app
```

## 失败或空结果判据

- `rg` 无输出：源码未使用 `postMessage`/`message`，或文件被打包混淆、位于未包含的目录；先在构建产物与依赖目录复核，再下结论。
- 命中大量压缩文件：加 `--glob '!*.min.js'` 并回到源码仓库；若在第三方 SDK 中发现候选点，记录依赖版本并核对上游说明。
- 仅见 `event.origin` 校验但写法为 `includes`/`startsWith`/正则未锚定/`*`：视为未通过基线，不按“已校验”计数。
- 前端/桌面端日志为空：埋点未部署或日志未采集；不能把空日志解释为无异常消息，需先核对采集开关与留存。
- `curl` 未返回 CSP 头：CSP 可能由 CDN/网关注入、仅对 HTML 页面生效或尚未部署；核对真实页面响应与网关配置。
- Electron 字段缺失：`webPreferences` 可能在间接封装或打包配置中设置；按实际 Electron 版本核对默认值变化（较新版本默认 `contextIsolation: true`、`sandbox: true`，仍应显式配置）。

## 对应事件与日志字段

- 浏览器端：本类交互无统一标准事件 ID（写卡时核对）；前端遥测常见自定义字段 `event.origin`、`event.source`、`event.data.type`、`targetOrigin`、`frameUrl`、`sourceUrl`、`result`（accepted/rejected）、`reason`；CSP 违规可通过 `SecurityPolicyViolationEvent`/浏览器控制台与 CSP 报告端点观测，字段含 `violatedDirective`、`blockedURI`、`effectiveDirective`、`documentURI`。
- Electron 桌面端：主进程与预加载日志常见 `webContents` 标识、`frameUrl`、`channel`、`event.origin`、IPC 通道名与校验结果；`will-navigate`/`setWindowOpenHandler` 拒绝记录用于核对导航边界；具体事件名与字段取决于桌面端埋点实现，写卡时核对。
- 日志位置占位：`<FRONTEND_LOG_PATH>`、`<DESKTOP_LOG_PATH>`、`<LOG_PATH>` 与替代调试日志；跨域时间对齐见 [跨源对齐](../../检测响应/检测工程与证据/字段与事件/跨源对齐.md)。

## 检测规则方向与误报对照

- 规则方向：
  - 配置基线：`postMessage` 发送端 `targetOrigin` 为 `'*'` 且载荷包含认证/令牌/敏感状态字段；接收端缺少 `event.origin` 精确校验或缺少 `event.source` 校验。
  - 运行时观测：同一来源短时间内大量 `origin-rejected`，或出现不在已批准 origin 集合中的来源投递高风险 `type`；消息 `type` 不在白名单枚举内；消息触发导航、DOM HTML 写入或特权 IPC。
  - Electron 组合：渲染进程来源异常 + 高权限 `webPreferences`（`nodeIntegration: true`/`contextIsolation: false`）+ 预加载桥接暴露敏感 IPC。
  - 关联：与 CSP 违规、异常外链导航、控制台错误和页面脚本加载记录按时间窗对齐。
- 误报来源：合法第三方嵌入组件（支付、地图、单点登录回调）需要特定 origin 对；开发/预发环境使用 localhost 或通配 origin；同源 iframe 通信；埋点上报失败导致的 rejection 计数偏高。
- 调优：维护「页面 → 允许通信的 origin 集合 → 允许的消息 type 白名单」三元组；按环境区分开发与生产基线；对载荷只记类型、长度与哈希，不记录明文；将静态检出的高危调用点与运行时拒绝趋势结合排序，避免仅凭 `*` 数量定性。

## 来源与许可

- 来源：WHATWG HTML Living Standard，`Window.postMessage` 与跨源消息安全章节（<https://html.spec.whatwg.org/multipage/web-messaging.html>）；MDN `Window.postMessage`、`MessageEvent`（<https://developer.mozilla.org/en-US/docs/Web/API/Window/postMessage>）；Electron Security Tutorial 与 `webPreferences` 文档（<https://www.electronjs.org/docs/latest/tutorial/security>）；OWASP Web Security Testing Guide 客户端测试章节（<https://owasp.org/www-project-web-security-testing-guide/>）。
- 版本：按 2024–2026 年公开文档整理；Electron `webPreferences` 默认值与 CSP 支持随版本变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读检索命令，MIT 许可；上游标准与文档按各自许可（WHATWG 文档、MDN CC BY-SA、Electron MIT 等）使用，未复制原文。
- 适用条件：仅用于授权代码库、自有测试页面与隔离桌面客户端；不向第三方站点投递消息、不修改应用代码或 CSP、不记录消息载荷中的凭据与个人数据。

## 证据状态

文档核对。命令、字段与配置基线依据标准与官方文档整理，未在真实浏览器、Electron 应用或靶场执行验证，示例输出为合成值；写自动检测规则前需在目标版本核对埋点字段与响应头。
