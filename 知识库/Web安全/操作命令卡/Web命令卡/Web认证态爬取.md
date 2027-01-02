# katana 认证态爬取（R-KALI-682）

- 服务：Web 认证态爬取、会话注入与登录流程回放 ｜ 端口：80/443（`<TARGET_URL>` 指定的自定义端口同） ｜ 动作：用 header 文件注入 Cookie/Bearer、按环境变量自动登录、回放 DevTools Recorder 流程并保持授权会话爬取 ｜ 工具：`katana`（v1.9.0） ｜ 适用系统与版本：Linux x86-64；katana v1.9.0（tag `v1.9.0`，提交 `886ef331`）；`-al/-rf` 需 Chrome/Chromium ｜ 前提：仅用授权测试账号/一次性会话；凭据走受限文件或环境变量，禁止写在命令行或入库；`-rf` 仅纯无头，流程文件可能含令牌 ｜ 占位符：`<TARGET_URL>`、`<DOMAIN>`、`<HEADER_FILE>`、`<OUT_FILE>`、`<USER>`、`<PASS>`、`<FLOW_JSON>`、`<OUT_JSONL>`、`<COOKIE>` ｜ 证据状态：文档核对

## Header 文件注入

`katana -u <TARGET_URL> -H <HEADER_FILE> -cs 'https?://<DOMAIN>/.*' -silent -o <OUT_FILE>`
条件：已有授权的会话 Cookie/Bearer，需要保持登录态爬取同域页面时使用；`<HEADER_FILE>` 每行一个 `Name: value`，权限设为仅本人可读。
作用：`-H` 把自定义头注入所有请求；文件形式避免把 Cookie/Token 暴露在 argv、进程列表和 shell 历史；`-cs` 把跟进范围锚定在授权域；跨范围的 redirect 会移除自定义头，降低凭据外泄面。

## 自动登录与流程回放

`AUTH_CREDENTIALS='<USER>:<PASS>' katana -u <TARGET_URL> -hl -rf <FLOW_JSON> -j -o <OUT_JSONL>`
条件：授权测试账号、需要回放 DevTools Recorder 流程完成登录后再爬取时使用；`-rf` 只支持纯无头，`-hh` 会被自动关闭。
作用：`AUTH_CREDENTIALS` 以 `username:password` 形式提供凭据，避免 `-al` 明文进命令行；`-rf` 在爬取前回放流程（必须含绝对 http(s) 导航步骤和至少一个后续动作），流程内的凭据占位符由环境变量填充；`-j` 输出 JSONL。

## 预期输出与失败分支

- `-H 'Cookie: <COOKIE>'` 或 `-al '<USER>:<PASS>'` 写在命令行会把凭据留在 shell 历史、进程列表和终端日志；应使用 `<HEADER_FILE>`（0600）或 `AUTH_CREDENTIALS` 环境变量，并在会话结束后清理。
- `-H` 对所有请求生效；如果 `-cs` 写成 `.*<DOMAIN>.*`，带域名的外部 URL（如查询串引用）也可能匹配。使用 `https?://<DOMAIN>/.*` 锚定；不要把“跨域 redirect 会移除自定义头”当成唯一防线。
- `<HEADER_FILE>` 按行解析 `Name: value`；空行/缺冒号/重复头的行为需先在小页验证，文件权限过宽会泄露 Cookie。
- `AUTH_CREDENTIALS` 必须包含冒号，解析在第一个冒号处分割：用户名不能含冒号，密码可以含冒号；格式错误会直接报 `auth credentials must be in username:password format`。
- 设置 `AUTH_CREDENTIALS` 或 `-al` 会自动切到无头模式；`-rf` 与 `-hh` 同用会禁用 `-hh`，流程文件不存在、缺少绝对导航步或没有后续动作都会启动失败。
- 自动登录会在识别到的登录表单上填值并提交，可能触发锁定、验证码或风控；只用测试账号，限制尝试次数，出现 401/423/验证码立即停止。
- 流程文件（DevTools Recorder JSON）可能含 Cookie、令牌、用户名和操作步骤；按敏感材料保护，不要提交仓库或共享。
- JSONL/输出可能包含请求头中的 Cookie/Bearer 与响应正文；`-H` 不会自动脱敏，交付前需过滤，必要时用 `-ob`/字段筛选减少正文。
- 会话过期后爬取会退化为匿名，表现为 401/302 跳登录页或页面内容变少；需要重新注入有效会话，不要误判为站点无内容。
- `-silent` 会隐藏自动登录/流程回放的提示；排障时去掉 `-silent` 查看登录是否成功。

## 对应检测观测

- 服务端会看到登录请求（POST/GET）、随后的会话 Cookie 复用与认证态页面访问；自动登录可能产生重复登录、失败重试或验证码触发。
- `-rf` 回放会产生固定顺序的导航/点击/输入动作，和普通爬虫的链接跟随不同；可结合时间窗与来源关联。
- `-H` 注入的 Cookie/Bearer 在请求头中重复出现；跨域 redirect 若移除自定义头，第三方请求不会带凭据，可作为范围核对点。
- 本机：`<HEADER_FILE>`、`<FLOW_JSON>`、`<OUT_FILE>`/`<OUT_JSONL>` 与浏览器数据目录都可能含凭据；检测侧关注文件访问、拷贝与清理。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 katana，未使用真实账号或会话。
- katana v1.9.0（tag `v1.9.0`，提交 `886ef331c50a312f4494e4835aa5acf3614986c4`，MIT）：`cmd/katana/main.go` 的 `-H/-al/-rf` 定义与 `AUTH_CREDENTIALS` 回退；`internal/runner/options.go` 的凭据格式/无头切换/流程文件校验；`pkg/engine/headless/headless.go` 的凭据拆分与流程加载；`pkg/engine/headless/crawler/crawler.go` 的自动登录与流程回放；`pkg/types/options.go` 的 `ParseCustomHeaders`；`pkg/engine/common/redirect_headers_test.go` 的跨范围头移除行为。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的测试账号与隔离靶场。
