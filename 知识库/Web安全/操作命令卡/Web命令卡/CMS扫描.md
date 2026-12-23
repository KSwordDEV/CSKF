# CMS 指纹、版本与组件扫描（R-WEB-19）

- 服务：CMS 指纹、版本与组件发现（Joomla、WordPress、Drupal 等） ｜ 端口：HTTP/HTTPS 目标端口 ｜ 动作：用 whatweb 与 curl 建立 CMS 和版本线索，用 joomscan 枚举 Joomla 管理入口、robots 与组件，并给出 droopescan、CMSmap 的文档核对用法 ｜ 工具：whatweb 2.4.2、joomscan 0.0.7、curl、grep、jq；droopescan、CMSmap（本机未安装，按上游文档核对） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；Joomla 3.9.18 与 WordPress 6.4.3 本地模拟站点用于指纹、清单和组件枚举实测 ｜ 前提：仅在自有或已明确授权的站点上按约定速率扫描；CMS 枚举会触发大量 404、组件路径和管理入口请求，先确认时间窗、WAF、日志与速率限制；不执行漏洞利用 ｜ 占位符：`<TARGET_URL>`、`<TIMEOUT>`、`<THREADS>`、`<PLUGIN_SLUG>` ｜ 证据状态：靶场实测

## CMS 与版本线索

`whatweb -a 1 <TARGET_URL>`
条件：需要对授权站点做低侵入 CMS 指纹与版本线索识别时使用；`-a 1` 为单请求轻量级别，避免激进探测和插件触发。
作用：本地模拟 Joomla 站点输出 `Joomla[com_content]`、`Mambo` 与 `MetaGenerator[Joomla! - Open Source Content Management - Version 3.9.18]`；模拟 WordPress 站点输出 `WordPress[6.4.3]` 与 `MetaGenerator[WordPress 6.4.3]`。`Server`、模板生成器和指纹都可能被伪造或缓存，需交叉核对。
`curl -sS <TARGET_URL>/administrator/manifests/files/joomla.xml | head -n 8`
条件：已确认或怀疑目标为 Joomla，需要直接核对清单文件中的版本字段时使用。
作用：本地模拟响应包含 `extension` 元素的 `version="3.9.18"` 属性和版本值 `3.9.18`；真实站点可能返回 403/404，或版本字段被模板、缓存、WAF 改写。
`curl -sS <TARGET_URL>/ | grep -o 'name="generator" content="[^"]*"' | head -n 2`
条件：需要从页面 HTML 的 `generator` 元标签快速提取 CMS 与版本线索时使用。
作用：本地模拟 WordPress 首页输出 `name="generator" content="WordPress 6.4.3"`；部分主题会移除该标签，需要结合静态资源路径、REST API、响应头与插件文件判断。
`curl -sS <TARGET_URL>/wp-content/plugins/<PLUGIN_SLUG>/readme.txt | grep -iE '^(Stable tag|Version):' | head -n 2`
条件：已获得 WordPress 插件目录线索，需要核对 `readme.txt` 中的稳定版本时使用；`<PLUGIN_SLUG>` 为插件目录名。
作用：本地模拟插件 readme 返回 `Stable tag: 5.8.1`；真实站点可能禁止目录读取、返回主题/插件重定向页面或旧版本说明，读取成功只说明版本线索，不代表存在漏洞。

## Joomla 专项枚举

`joomscan --version`
条件：需要在记录扫描证据前确认 joomscan 版本时使用。
作用：本机输出 `Joomscan 0.0.7` 与发布日期；旧版扫描器的路径和组件词表可能过时，结论需与目标版本及官方公告核对。
`joomscan -u <TARGET_URL> -ec --timeout <TIMEOUT>`
条件：已确认或怀疑目标是 Joomla，需要在授权站点上核对版本、管理入口、robots、备份/日志线索和组件名称时使用；`-ec` 增加组件枚举，`<TIMEOUT>` 控制单请求超时。
作用：本地模拟 Joomla 3.9.18 站点输出版本 `Joomla 3.9.18`、管理页路径、`robots.txt is found` 以及 `com_ajax`、`com_contact`、`com_users` 组件；报告写入工具自身 `reports/` 子目录。真实结果随版本、WAF、路径改名与站点规模变化。
`joomscan -u <TARGET_URL> --random-agent --timeout <TIMEOUT> -ec`
条件：需要测试非默认 User-Agent 访问或 WAF 是否按 UA 拦截时使用；仍应在授权时间窗内并控制请求量。
作用：参数按 joomscan `--help` 构造；若启用随机 UA 后结果与固定 UA 差异明显，应回到访问日志和原始响应确认是 WAF/路由差异，而非组件真实增减。

## 其他 CMS 扫描器（文档核对）

`droopescan scan joomla -u <TARGET_URL> -t <THREADS>`
条件：需要按 droopescan 方式枚举 Joomla 站点时使用；本机未安装 droopescan，命令与参数按上游 README 文档核对。
作用：文档说明 droopescan 的 Joomla 模式可枚举 interesting URLs 与版本；`-t` 控制线程数。实际输出依赖站点响应和词表，应先使用小线程并确认授权范围。
`droopescan scan drupal -u <TARGET_URL> -e v -t <THREADS>`
条件：需要按 droopescan 方式探测 Drupal 版本时使用；本机未安装 droopescan，`-e` 枚举项包含版本/插件/主题等，按上游文档核对。
作用：上游 README 给出 Drupal 扫描示例并说明可枚举版本、插件与主题；插件命中可能是路径存在或指纹错误，需结合 Drupal 版本、模块目录与公告核对。
`cmsmap <TARGET_URL> -f J -E -t <THREADS>`
条件：需要使用 CMSmap 强制按 Joomla 扫描并枚举插件、跳过 Exploit-DB 查询时使用；本机未安装 CMSmap，参数按上游 README 文档核对。
作用：`-f J` 强制 Joomla（`W` 为 WordPress、`D` 为 Drupal），`-E`（`--noedb`）表示枚举插件但不查 Exploit-DB，`-t` 设置线程数；`-F`/`--fullscan` 使用较大插件表，耗时且误报更多，默认应先小范围探测。

## 预期输出与失败分支

- 本地实测覆盖 whatweb 的 Joomla/WordPress 指纹、Joomla 清单版本、WordPress `generator` 元标签、插件 readme 版本、joomscan 版本与 Joomla 枚举、管理入口和组件名称输出；droopescan 与 CMSmap 仅按上游文档核对。
- 常见失败包括目标返回 403/404 或被 WAF 拦截、超时后输出不完整、robots 禁止扫描、路径改名、CDN 缓存旧页面、主题移除 `generator`、插件 readme 被禁止读取，以及扫描器报告中的组件/路径仅是存在性线索。
- `Server`、`MetaGenerator`、manifest 和 readme 都可能被应用或反向代理伪造；不要把单一扫描器输出的版本直接当作可利用版本，应回到原始响应、页面正文和官方公告核对。
- joomscan/CMSmap 的线程和组件枚举会明显增加请求量和 404 数量；若不确认授权、速率与时间窗就运行，可能在目标侧造成告警、限流或账号/管理路径锁定，应使用小线程和明确窗口。

## 对应检测观测

- WAF、反向代理和 Web 访问日志中出现 whatweb/joomscan/CMSmap 的特征 User-Agent、集中访问 `joomla.xml`、`/administrator/`、`/robots.txt`、`/components/`、`/wp-content/plugins/`、`/wp-content/themes/` 等路径以及短时间大量 404，可作为扫描线索。
- 目标侧对管理页和组件路径的 403/429 比例、WAF 拦截事件、异常 UA 与单 IP 请求速率变化，应和授权扫描时间窗关联，区分正常管理员访问与探测流量。
- 扫描只做指纹和枚举时不应出现成功登录、文件写入、命令执行或数据外传；若观测到后续利用行为，应按事件响应流程处理并追溯来源。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离靶场使用 whatweb 2.4.2、joomscan 0.0.7、curl 与模拟 Joomla/WordPress 页面实测指纹、版本、清单、readme 和组件枚举输出。
- droopescan 与 CMSmap 的用法按各自上游 README 文档核对，本机未安装；whatweb、joomscan、droopescan、CMSmap 按各自上游许可发布，簿记以对应版本为准。
- WordPress、Joomla 为其各自权利人的商标；卡片不包含真实目标、真实账号或生产利用载荷。
