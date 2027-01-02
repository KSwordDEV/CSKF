# katana 无头爬取与 XHR 提取（R-KALI-681）

- 服务：Web JS 渲染爬取、XHR/Fetch/Script 捕获与无头浏览器会话 ｜ 端口：80/443（`<TARGET_URL>` 指定的自定义端口同） ｜ 动作：混合/纯无头渲染页面、捕获 XHR 请求、控制页面稳定等待与动作失败上限、隔离浏览器数据 ｜ 工具：`katana`（v1.9.0） ｜ 适用系统与版本：Linux x86-64；katana v1.9.0（tag `v1.9.0`，提交 `886ef331`）；需 Chrome/Chromium ｜ 前提：仅对书面授权目标爬取；`-nos` 关闭 Chrome 沙箱，只可在隔离容器/实验环境；`-cdd` 保存的 Cookie/缓存/历史按敏感材料清理；`-hl/-hh` 为实验特性 ｜ 占位符：`<TARGET_URL>`、`<OUT_JSONL>`、`<CHROME_DATA_DIR>`、`<OUT_FILE>` ｜ 证据状态：文档核对

## 混合爬取与 XHR 捕获

`katana -u <TARGET_URL> -hh -xhr -pls networkidle -mfc 5 -j -o <OUT_JSONL>`
条件：需要执行 JavaScript 后用混合引擎爬取，并捕获 XHR/Fetch/Script 请求时使用；`-xhr` 只在 JSONL 输出中可见。
作用：`-hh` HeadlessHybrid（实验），`-xhr` 把 XHR/Fetch/Script 的 URL/方法/body/headers 写入 `xhr_requests[]`，`-pls networkidle` 等页面网络空闲，`-mfc 5` 连续 5 次动作失败后停止整轮；`-j` 输出 JSONL。`-dwt` 只对 `domcontentloaded` 生效，networkidle 下设置无效。

## 纯无头会话与浏览器数据

`katana -u <TARGET_URL> -hl -sc -nos -cdd <CHROME_DATA_DIR> -silent -o <OUT_FILE>`
条件：需要在隔离实验环境用本机 Chrome 纯无头渲染，并把浏览器数据固定到受控目录时使用；`-nos` 关闭沙箱，禁止在共享/生产宿主使用。
作用：`-hl` 纯无头（实验），`-sc` 使用本机已安装 Chrome，`-nos` 以 `--no-sandbox` 启动，`-cdd` 指定浏览器数据目录（Cookie/缓存/历史会落盘），`-silent` 只输出结果；`-o` 写的是爬取结果 URL，不是 DOM 快照，需要正文/响应时加 `-j`。

## 预期输出与失败分支

- `-xhr` 的捕获实现在混合引擎路径中，不只抓 XHR：`XHR`、`Fetch`、`Script` 三类资源都会进入 `xhr_requests[]`；纯无头 `-hl` 下该字段不保证填充，需用小页验证。
- 任务式的 `-pls networkidle -dwt 5` 中 `-dwt` 被忽略：`DOMWaitTime` 只在 `domcontentloaded` 策略下等待；networkidle 走 `WaitLoad + WaitIdle(2s)`。需要固定 DOM 等待时改用 `-pls domcontentloaded -dwt <秒>`。
- `-dwt` 默认 5 秒，`0` 或负值在浏览器初始化时回退为 5；要缩短等待只能用正数，不能靠 0 关闭。
- `-mfc` 统计连续动作失败（元素不可见、无指针事件、导航失败、动作超时等），成功一次会重置；它不是 HTTP 状态/重试上限，`0` 或负值不触发“连续失败停止”。
- `-hh`/`-hl` 都需要可用的 Chrome/Chromium；`-sc` 使用系统 Chrome，版本与 katana 的 CDP 兼容性需先验证；缺失浏览器时无头模式启动失败。
- `-nos` 关闭 Chrome 沙箱，显著降低浏览器隔离；只应在一次性容器/隔离实验机使用，不要在日常桌面或生产宿主开启。
- `-cdd` 会把 Cookie、缓存、LocalStorage、历史等写入 `<CHROME_DATA_DIR>`；复用目录会带入上次会话状态，建议每批次新建目录并在交付前清理。
- `-xhr` 捕获的 body/headers 可能含令牌、Cookie 与业务数据；JSONL 按敏感材料保护，不要直接提交或共享。
- networkidle 遇到 SSE/WebSocket 等长连接可能一直等不到空闲；此类页面改用 `-pls domcontentloaded` 或 `load`，并加超时/范围限制。
- `-silent` 会隐藏动作失败/停止原因；排障时去掉 `-silent` 或查看日志，不能把“结果少”直接当作页面无链接。

## 对应检测观测

- `-hh/-hl` 会产生浏览器型流量：HTML、JS、CSS、字体、图片与 XHR/Fetch 请求，User-Agent/ClientHello 与普通爬虫不同；服务端可据资源加载顺序识别无头浏览。
- `-xhr` 让平时不直接出现在 HTML 里的 API URL/方法/body 进入输出，服务端日志对应真实 XHR 请求；可能暴露未在导航中出现的接口。
- `-mfc` 触发后整轮在连续失败处停止，后续本应访问的链接不会出现；日志中的 `Too many consecutive failures` 可作为停止证据。
- `-nos`/`-cdd` 只在本地生效：前者不改变服务端流量，后者留下 Cookie/缓存/历史文件；检测侧关注浏览器数据目录的访问与清理。
- 本机：Chrome/Chromium 进程、`<CHROME_DATA_DIR>`、`<OUT_JSONL>`/`<OUT_FILE>` 与 `xhr_requests[]` 都可能含敏感数据，按批次隔离。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 katana，未对真实目标爬取或启动无头浏览器。
- katana v1.9.0（tag `v1.9.0`，提交 `886ef331c50a312f4494e4835aa5acf3614986c4`，MIT）：`cmd/katana/main.go` 的 `-hl/-hh/-xhr/-pls/-dwt/-mfc/-sc/-nos/-cdd` 定义；`pkg/engine/hybrid/crawl.go` 的 XHR/Fetch/Script 捕获与 `xhr_requests`；`pkg/engine/headless/crawler/crawler.go` 的 `MaxFailureCount` 连续失败停止；`pkg/engine/headless/browser/browser.go` 的页面加载策略与 `DOMWaitTime`；`pkg/navigation/response.go` 的 `xhr_requests` 字段；`pkg/types/options.go` 的选项注释。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的目标与隔离实验环境。
