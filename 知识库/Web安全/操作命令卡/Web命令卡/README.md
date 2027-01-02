# Web 命令卡

本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、字典选择、目录与 API 端点枚举、参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入、请求走私、路径规范化、中间件版本线索、管理后台线索、CMS 指纹与扫描、WordPress 检查、SQL/NoSQL 注入、XSS、SSTI、PHP/Java/.NET 反序列化、SSRF、XXE、JWT、OAuth/OIDC、SAML、GraphQL 与 WebSocket 检查、表单提取与自动填表，以及代理自动化、反弹 Shell 对照、TTY 分配与文件传输校验。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。

## 证据状态

- 本目录 42 张卡中 40 张为 `靶场实测`，2 张（R-WEB-20 [wpscan.md](wpscan.md)、R-KALI-680 [Web表单与输入要素提取.md](Web表单与输入要素提取.md)）为 `文档核对`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27、phpggc、sqlmap 1.10.10、dalfox v3.2.4、SSTImap 1.4.0、hashcat 7.1.2、PyJWT 2.15.1、lxml 6.1.3、zaproxy 2.17.0、PowerShell 7、ncat 7.991、socat 1.8.1.3、xmllint、OpenSSL 3.6.5、whatweb 2.4.2、joomscan 0.0.7、OpenJDK 25.0.5、ysoserial v0.0.6、ysoserial.net v1.36（Mono 6.14.1）、mcs、websockets 17.1、jq、file、GNU date）的本地授权隔离靶场上执行并记录输出；部分工具化分支在卡内标注为文档核对。
本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、字典选择、目录与 API 端点枚举、参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入、请求走私、路径规范化、中间件版本线索、管理后台线索、CMS 指纹与扫描、WordPress 检查、SQL/NoSQL 注入、XSS、SSTI、PHP/Java/.NET 反序列化、SSRF、XXE、JWT、OAuth/OIDC、SAML、GraphQL 与 WebSocket 检查、爬取范围与 URL 过滤，以及代理自动化、反弹 Shell 对照、TTY 分配与文件传输校验。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。
- 本目录 42 张卡中 40 张为 `靶场实测`，2 张（R-WEB-20 [wpscan.md](wpscan.md)、R-KALI-679 [Web爬取范围与URL过滤.md](Web爬取范围与URL过滤.md)）为 `文档核对`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27、phpggc、sqlmap 1.10.10、dalfox v3.2.4、SSTImap 1.4.0、hashcat 7.1.2、PyJWT 2.15.1、lxml 6.1.3、zaproxy 2.17.0、PowerShell 7、ncat 7.991、socat 1.8.1.3、xmllint、OpenSSL 3.6.5、whatweb 2.4.2、joomscan 0.0.7、OpenJDK 25.0.5、ysoserial v0.0.6、ysoserial.net v1.36（Mono 6.14.1）、mcs、websockets 17.1、jq、file、GNU date）的本地授权隔离靶场上执行并记录输出；部分工具化分支在卡内标注为文档核对。
本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、字典选择、目录与 API 端点枚举、参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入、请求走私、路径规范化、中间件版本线索、管理后台线索、CMS 指纹与扫描、WordPress 检查、SQL/NoSQL 注入、XSS、SSTI、PHP/Java/.NET 反序列化、SSRF、XXE、JWT、OAuth/OIDC、SAML、GraphQL 与 WebSocket 检查、爬取响应留存与错误日志，以及代理自动化、反弹 Shell 对照、TTY 分配与文件传输校验。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。
- 本目录 42 张卡中 40 张为 `靶场实测`，2 张（R-WEB-20 [wpscan.md](wpscan.md)、R-KALI-683 [Web爬取响应留存与错误日志.md](Web爬取响应留存与错误日志.md)）为 `文档核对`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27、phpggc、sqlmap 1.10.10、dalfox v3.2.4、SSTImap 1.4.0、hashcat 7.1.2、PyJWT 2.15.1、lxml 6.1.3、zaproxy 2.17.0、PowerShell 7、ncat 7.991、socat 1.8.1.3、xmllint、OpenSSL 3.6.5、whatweb 2.4.2、joomscan 0.0.7、OpenJDK 25.0.5、ysoserial v0.0.6、ysoserial.net v1.36（Mono 6.14.1）、mcs、websockets 17.1、jq、file、GNU date）的本地授权隔离靶场上执行并记录输出；部分工具化分支在卡内标注为文档核对。
本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、字典选择、目录与 API 端点枚举、参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入、请求走私、路径规范化、中间件版本线索、管理后台线索、CMS 指纹与扫描、WordPress 检查、SQL/NoSQL 注入、XSS、SSTI、PHP/Java/.NET 反序列化、SSRF、XXE、JWT、OAuth/OIDC、SAML、GraphQL 与 WebSocket 检查、无头爬取与 XHR 捕获，以及代理自动化、反弹 Shell 对照、TTY 分配与文件传输校验。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。
- 本目录 42 张卡中 40 张为 `靶场实测`，2 张（R-WEB-20 [wpscan.md](wpscan.md)、R-KALI-681 [Web无头爬取与XHR提取.md](Web无头爬取与XHR提取.md)）为 `文档核对`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27、phpggc、sqlmap 1.10.10、dalfox v3.2.4、SSTImap 1.4.0、hashcat 7.1.2、PyJWT 2.15.1、lxml 6.1.3、zaproxy 2.17.0、PowerShell 7、ncat 7.991、socat 1.8.1.3、xmllint、OpenSSL 3.6.5、whatweb 2.4.2、joomscan 0.0.7、OpenJDK 25.0.5、ysoserial v0.0.6、ysoserial.net v1.36（Mono 6.14.1）、mcs、websockets 17.1、jq、file、GNU date）的本地授权隔离靶场上执行并记录输出；部分工具化分支在卡内标注为文档核对。
本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、字典选择、目录与 API 端点枚举、参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入、请求走私、路径规范化、中间件版本线索、管理后台线索、CMS 指纹与扫描、WordPress 检查、SQL/NoSQL 注入、XSS、SSTI、PHP/Java/.NET 反序列化、SSRF、XXE、JWT、OAuth/OIDC、SAML、GraphQL 与 WebSocket 检查、认证态爬取与登录回放，以及代理自动化、反弹 Shell 对照、TTY 分配与文件传输校验。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。
- 本目录 42 张卡中 40 张为 `靶场实测`，2 张（R-WEB-20 [wpscan.md](wpscan.md)、R-KALI-682 [Web认证态爬取.md](Web认证态爬取.md)）为 `文档核对`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27、phpggc、sqlmap 1.10.10、dalfox v3.2.4、SSTImap 1.4.0、hashcat 7.1.2、PyJWT 2.15.1、lxml 6.1.3、zaproxy 2.17.0、PowerShell 7、ncat 7.991、socat 1.8.1.3、xmllint、OpenSSL 3.6.5、whatweb 2.4.2、joomscan 0.0.7、OpenJDK 25.0.5、ysoserial v0.0.6、ysoserial.net v1.36（Mono 6.14.1）、mcs、websockets 17.1、jq、file、GNU date）的本地授权隔离靶场上执行并记录输出；部分工具化分支在卡内标注为文档核对。
本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、字典选择、目录与 API 端点枚举、参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入、请求走私、路径规范化、中间件版本线索、管理后台线索、CMS 指纹与扫描、WordPress 检查、SQL/NoSQL 注入、XSS、SSTI、PHP/Java/.NET 反序列化、SSRF、XXE、JWT、OAuth/OIDC、SAML、GraphQL 与 WebSocket 检查、爬取性能与预算控制，以及代理自动化、反弹 Shell 对照、TTY 分配与文件传输校验。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。
- 本目录 42 张卡中 40 张为 `靶场实测`，2 张（R-WEB-20 [wpscan.md](wpscan.md)、R-KALI-686 [Web爬取性能与预算控制.md](Web爬取性能与预算控制.md)）为 `文档核对`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27、phpggc、sqlmap 1.10.10、dalfox v3.2.4、SSTImap 1.4.0、hashcat 7.1.2、PyJWT 2.15.1、lxml 6.1.3、zaproxy 2.17.0、PowerShell 7、ncat 7.991、socat 1.8.1.3、xmllint、OpenSSL 3.6.5、whatweb 2.4.2、joomscan 0.0.7、OpenJDK 25.0.5、ysoserial v0.0.6、ysoserial.net v1.36（Mono 6.14.1）、mcs、websockets 17.1、jq、file、GNU date）的本地授权隔离靶场上执行并记录输出；部分工具化分支在卡内标注为文档核对。
- 靶场包括 Flask HTTP 服务、原始 HTTP 回显/解析差分服务、自签 TLS 服务、PHP 文件包含与 PHAR/良性反序列化服务、Joomla/WordPress 模拟站点与 ASP.NET ViewState 模拟页面、SQLite/模拟 NoSQL 接口、XSS/SSTI 页面、SSRF/XXE 接口、JWT/OIDC 模拟端点、中间件与管理登录响应指纹端点、ZAP 快速扫描目标、本地 Python HTTP 下载服务以及仅监听回环地址的反弹/绑定 Shell 测试端；源码保存在仓库忽略目录，不提交。卡中命令统一使用 `<TARGET_IP>`、`<PORT>` 等占位符。
- 靶场命令与真实目标命令的差别主要是主机、端口、字典和响应内容；预期输出中的长度、耗时与页面文本会随目标变化。涉及外部 WAF、未安装工具、wpscan 数据库更新、droopescan/CMSmap、Windows/.NET Framework gadget、外部回连、Burp Suite 界面、Windows `certutil`/`bitsadmin` 或环境开关的分支在卡内单独标注。

## 命令卡索引

| 编号 | 命令卡 | 内容 |
| --- | --- | --- |
| R-WEB-04 | [curl代理与TLS.md](curl代理与TLS.md) | `--resolve`、代理请求行、`--http1.0`、限速超时、自签证书与 `--cacert` |
| R-WEB-05 | [原始HTTP报文.md](原始HTTP报文.md) | 自定义头与重复头、分块请求、路径/请求目标、重复 CL/obs-fold、TLS 原始报文、`--raw` 与 trace 边界 |
| R-WEB-06 | [下载与替代工具.md](下载与替代工具.md) | wget 递归限速下载、httpie GET/POST 与下载保存 |
| R-WEB-08 | [ffuf主机与参数.md](ffuf主机与参数.md) | Host 虚拟主机枚举、JSON 字段名枚举与 jq 提取；非 GET 方法与 JSON 值探测、405/`-mc` 与基线过滤判读（文档核对） |
| R-WEB-10 | [feroxbuster.md](feroxbuster.md) | 递归扫描、状态码白名单/黑名单、JSON Lines 结果 |
| R-WEB-12 | [字典选择.md](字典选择.md) | SecLists raft 分类与计数、按长度裁剪、ffuf 扩展名与 JSON 结果 |
| R-WEB-15 | [WAF识别.md](WAF识别.md) | wafw00f 通用检测、路径探测与请求计数；补写 `-a` 多签名、`-i` 批量输入与 `-o`/`-f` 导出（补写部分文档核对） |
| R-WEB-17 | [nuclei模板.md](nuclei模板.md) | 自定义 YAML 模板、JSONL 输出与 matcher/extractor 判读 |
| R-WEB-19 | [CMS扫描.md](CMS扫描.md) | whatweb/curl 指纹、joomscan Joomla 枚举、droopescan/CMSmap 文档用法 |
| R-WEB-20 | [wpscan.md](wpscan.md) | wpscan 版本与数据库依赖、WordPress 生成器/REST/插件线索、枚举参数与缺库失败 |
| R-WEB-21 | [API端点发现.md](API端点发现.md) | API 词表枚举、版本前缀、401/403/404 区分与 Swagger JSON 核对 |
| R-WEB-22 | [参数枚举.md](参数枚举.md) | arjun GET/POST/JSON 隐藏参数；`--headers`/`--passive`/`-i` 批量，paramspider 归档 URL 挖掘与 `-o` 勘误 | 靶场实测；批量/paramspider 为文档核对 |
| R-WEB-35 | [文件包含.md](文件包含.md) | PHP 本地文件包含、目录遍历、`php://filter` 与日志包含 |
| R-WEB-22 | [参数枚举.md](参数枚举.md) | arjun 的 GET、POST、JSON 隐藏参数发现 |
| R-WEB-35 | [文件包含.md](文件包含.md) | PHP LFI/遍历、`php://filter`、日志包含；ffuf 批量遍历/封装器、`-fs` 基线、`-request`/`-enc` | 靶场实测；ffuf 批量为文档核对 |
| R-WEB-49 | [主机与转发头.md](主机与转发头.md) | Host、X-Forwarded-Host、Forwarded、X-Forwarded-For 回显 |
| R-WEB-52 | [CRLF注入.md](CRLF注入.md) | 响应头 CRLF 注入、双重编码与框架拒绝行为 |
| R-WEB-54 | [路径规范化.md](路径规范化.md) | 默认规范化、`--path-as-is`、双斜杠、`;` 参数与编码点段 |
| R-WEB-26 | [sqlmap请求定制.md](sqlmap请求定制.md) | URL/原始请求/参数指定；`--data`、`--cookie`、`--proxy`、`-r`/`-l`、`--dbms`、`--pivot-column` 与 `--burp`/`--pivot` 勘误 | 靶场实测；请求定制为文档核对 |
| R-WEB-28 | [sqlmap文件与命令.md](sqlmap文件与命令.md) | `--is-dba`、`--file-read`/`--file-write`、`--os-cmd` 在 SQLite 下的限制与分支 |
| R-WEB-29 | [sqlmap选项.md](sqlmap选项.md) | `--tables`/`--dump`、`--flush-session`、`--tamper` 与线程/代理/随机 UA 选项 |
| R-WEB-30 | [NoSQL注入.md](NoSQL注入.md) | JSON 请求体中的 `$ne`/`$regex` 操作符探测、状态码与响应差异判读 |
| R-WEB-31 | [XSS探测.md](XSS探测.md) | dalfox scan 自动探测、JSON 结果提取与已编码端点对照 |
| R-WEB-32 | [XSS上下文.md](XSS上下文.md) | HTML 正文、属性、脚本、URL 与 CSS 上下文的转发包与编码判读 |
| R-WEB-33 | [SSTI探测.md](SSTI探测.md) | Jinja2 算术/对象表达式探测与 SSTImap 引擎识别、受控命令验证 |
| R-WEB-36 | [SSRF探测.md](SSRF探测.md) | 内网路径、`file://`、gopher、关闭端口错误与带外回调判读 |
| R-WEB-37 | [XXE探测.md](XXE探测.md) | XML 外部实体、普通 XML 基线、格式错误回显与盲 OOB 前置条件 |
| R-WEB-39 | [Java反序列化.md](Java反序列化.md) | ysoserial 链与依赖、URLDNS/CommonsCollections1 载荷、序列化头与上传验证 |
| R-WEB-40 | [DotNet反序列化.md](DotNet反序列化.md) | ViewState 提取与二进制头、ysoserial.net Mono 分支与 Windows 依赖限制 |
| R-WEB-41 | [PHP反序列化.md](PHP反序列化.md) | phpggc 链与版本、serialized/base64/URL/phar 输出、`phar.readonly` 与良性类触发 |
| R-WEB-42 | [JWT测试.md](JWT测试.md) | 获取/解码令牌、篡改声明、`alg: none`；jwt_tool `-M pb`/`-C`/`-X a`/`-X k` 与 kid 注入 | 靶场实测；jwt_tool 为文档核对 |
| R-WEB-43 | [JWT密钥爆破.md](JWT密钥爆破.md) | hashcat 16500 字典验证、`--show`、Python HMAC 复核与 OpenCL 失败分支 |
| R-WEB-44 | [OAuth与OIDC检查.md](OAuth与OIDC检查.md) | discovery/JWKS、`/authorize` 参数校验；`/token` 授权码兑换、PKCE verifier 与 redirect_uri 绑定 | 靶场实测；令牌兑换/PKCE 为文档核对 |
| R-WEB-45 | [SAML检查.md](SAML检查.md) | SAML 元数据、证书、断言解码、有效期/受众/属性与 Signature 位置检查 |
| R-WEB-46 | [GraphQL探测.md](GraphQL探测.md) | GraphQL 内省、类型字段、只读查询、别名批量与非法字段错误 |
| R-WEB-47 | [WebSocket测试.md](WebSocket测试.md) | WebSocket 握手 401/403/101、Origin/Cookie 校验、Python 客户端收发与 websocat 连接收发核对 |
| R-WEB-48 | [请求走私.md](请求走私.md) | 原始报文 baseline、CL/TE 歧义请求、毫秒耗时对照与解析差分局限 |
| R-WEB-55 | [中间件版本线索.md](中间件版本线索.md) | Tomcat/Spring/Struts/WebLogic/Shiro/Jenkins/Log4j 响应头、错误页与默认端点 |
| R-WEB-56 | [管理后台线索.md](管理后台线索.md) | 管理路径词表、robots/登录表单/安全头、失败登录限速与授权边界 |
| R-WEB-58 | [代理工具自动化.md](代理工具自动化.md) | ZAP 无界面快速扫描 HTML/JSON 报告、jq 告警提取与 `curl -x` 代理转发 |
| R-WEB-59 | [反弹Shell对照.md](反弹Shell对照.md) | 回连监听、bash/Python/Perl/PHP/PowerShell 回连、nc/ncat/socat 绑定 Shell |
| R-WEB-60 | [TTY与执行确认.md](TTY与执行确认.md) | `script`/`pty.spawn` 分配 PTY、`stty` 尺寸与 TERM、socat PTY、身份确认 |
| R-WEB-61 | [文件传输.md](文件传输.md) | Python HTTP 服务、curl/wget/Invoke-WebRequest 下载、404 诊断、哈希校验与 Windows 原生命令 |
| R-KALI-680 | [Web表单与输入要素提取.md](Web表单与输入要素提取.md) | katana `-fx` 表单/输入要素提取、实验性 `-aff` 自动填表与提交风险、`-fc`/`-flc` 配置区别（文档核对） |
| R-KALI-679 | [Web爬取范围与URL过滤.md](Web爬取范围与URL过滤.md) | katana `-cs/-cos/-fs/-do/-ns` 范围控制、`-e` 仅初始输入与 `-em/-ef` 输出筛选（文档核对） |
| R-KALI-683 | [Web爬取响应留存与错误日志.md](Web爬取响应留存与错误日志.md) | katana `-sr/-srd/-ob/-or` 响应留存、`-elog` 错误日志、`-resume` 状态与 `-ncb` 实际边界（文档核对） |
| R-KALI-681 | [Web无头爬取与XHR提取.md](Web无头爬取与XHR提取.md) | katana `-hh/-xhr` 混合爬取、`-pls/-dwt/-mfc` 等待与失败上限、`-hl/-sc/-nos/-cdd` 纯无头会话（文档核对） |
| R-KALI-682 | [Web认证态爬取.md](Web认证态爬取.md) | katana `-H` header 文件、`AUTH_CREDENTIALS` 自动登录、`-rf` 流程回放与凭据脱敏（文档核对） |
| R-KALI-686 | [Web爬取性能与预算控制.md](Web爬取性能与预算控制.md) | katana `-c/-p` 并发、`-rl/-rlm/-hrl/-hrlm` 限速优先级、`-rd/-ct/-mdp/-mrs/-timeout` 预算（文档核对） |

## 判读要点

- 枚举类工具（ffuf、feroxbuster、arjun）都要先记录基线响应：`FUZZ` 必须放在真正变化的位置，否则所有候选会得到相同长度而误报；过滤长度或状态码后再读取 JSON 结果。
- 字典选择先用 `wc -l` 和抽样确认词表规模与命名风格，按长度/扩展名裁剪并记录裁剪规则；API 端点发现要继续区分 401/403（路径存在但受限）与 404，并核对 Swagger/OpenAPI JSON 是否真实为 JSON 文档，kiterunner 分支需单独标注工具与 `.kite` 词典前提。
- `--resolve`、`--path-as-is`、`--globoff` 等参数会改变 curl 默认行为，原始回显与访问日志的路径/请求行差异本身就是规范化或路由结论的一部分。
- 响应头可被伪造：wafw00f 的指纹、`Server`/`CF-RAY` 等头要与原始 `curl -i` 响应交叉核对；nuclei 自定义模板应保留模板与原始响应，避免把状态码命中直接当成漏洞。
- CRLF、Host 转发头和路径规范化卡片先确认“请求是否真正到达应用并产生差异”，再延伸检查重定向、密码重置、缓存或访问控制影响；不要仅凭回显下结论。
- 文件包含卡片中的 `php://filter` 对读取源码更可靠；`data://` 依赖 `allow_url_include`，默认关闭时返回空白，日志包含需要日志可写且包含路径可控。
- 注入类卡片先建立基线：sqlmap 的 `--dbs` 在 SQLite 上会提示不支持库枚举，应改用 `--tables`；NoSQL 的 JSON 操作符、XSS 上下文、SSTI 表达式和 XXE 实体都要与正常输入对照，并记录状态码、响应体和错误文本。
- 自动工具只作为入口：dalfox/SSTImap/sqlmap 的命中需要手工回显或受控验证；JWT/OIDC 卡片只使用授权测试账号与自建 client，`alg: none`、签名篡改和 redirect_uri 分支要区分被拒绝与可越权；hashcat 离线字典验证不产生目标流量，但依赖 OpenCL 环境并消耗算力。
- CMS 扫描先确认授权和速率：whatweb/curl 的 `generator`、manifest 与插件 readme 版本可被缓存、模板或 WAF 改写，joomscan 组件名只是路径/指纹线索；droopescan、CMSmap 未在本机实测，按文档核对分支，不把扫描器输出直接当作可利用版本。
- wpscan 的数据库是完整扫描硬前提：缺库时 JSON 会给出 `scan_aborted`，`--update` 依赖 `data.wpscan.org`；REST 用户、生成器、插件/主题版本只作线索，禁止把公开用户枚举直接延伸为口令爆破，aggressive 插件检测会显著增加请求量。
- Java/.NET 反序列化先区分序列化头（Java `aced0005`、BinaryFormatter `0001000000ffffff`、ViewState/LosFormatter `ff01`）与目标实际反序列化入口；ysoserial 链依赖目标 classpath 和版本匹配，Mono 下部分 gadget 缺 Windows/WPF 程序集，Windows-only 分支标文档核对；ViewState 受 machineKey 校验/加密保护，能解码或生成格式不等于能绕过校验。
- PHP 反序列化先核对 phpggc 链的版本范围和 magic 方法触发条件，`phar.readonly=1` 只限制创建而非读取；本地用良性类验证 `unserialize`/`phar://` 文件函数触发，禁止把真实命令执行载荷投递到生产环境。
- 请求走私卡片的本地服务是简化的解析差分靶场，只验证原始 CL/TE 报文构造与耗时观测；真实代理结论需要结合版本勘误和隔离对照，禁止用 `/delay` 路径进行缓存投毒或影响其他用户的连接。
- 中间件版本线索和管理后台检查都以响应头、错误页、默认端点和少量路径词表为线索：`Server`/`X-Powered-By` 可能伪造或被网关覆盖，whatweb 指纹需与正文及官方公告核对；429、Retry-After 和账号锁定行为因系统而异，禁止默认口令猜测。
- SSRF/XXE 的盲回连需要授权监听器和可出站网络，本地隔离靶场未验证外部回连；XXE 必须显式使用 `Content-Type: application/xml`，否则可能被表单解析返回空文档。
- ZAP 快速扫描会发送主动测试流量，服务器告警需回到原始请求/响应核对；`curl -x` 只用于确认代理链路和请求头改写，Burp Suite 界面步骤未在本地安装。
- 反弹 Shell 与 TTY 卡片只在自建隔离网络执行：监听端保持交互式终端，PowerShell 循环以单独一行 `exit` 结束；会话输出中的用户名/主机名和 ANSI 序列应脱敏后再记录。
- 文件下载先确认授权、路径和退出码，再比较文件大小与 SHA-256；`curl -f` 与 `wget -q` 的错误呈现不同，Windows `certutil`/`bitsadmin` 分支仅作文档核对。
- SAML 检查先确认元数据 EntityID、NameIDFormat 与 SSO 地址，再解码断言核对 StatusCode、Audience、Conditions 有效期和 Signature 父节点；`count(Signature)` 为 0 或大于 0 都不能单独证明签名有效，签名封装/重放结论必须在授权 SP 上验证。
- GraphQL 先发送只读内省与最小查询建立基线，再测试别名批量、非法字段错误和复杂度限制；内省被禁用时用错误建议与文档核对工具，禁止对生产端点进行高开销查询或未授权 mutation。
- WebSocket 先用 curl 对照无 Cookie、错误 Origin、正确 Origin+Cookie 的 401/403/101，再用 Python 客户端验证消息收发；curl 升级成功后超时退出属于正常，Origin 校验缺失需结合 Cookie 属性与浏览器同源模型确认 CSWSH 影响。

## 链接与来源

- 上级：[Web 操作命令卡](../README.md)
- 相关机制：[Host与重定向](../../Host与重定向/README.md)、[路径与文件包含](../../路径与文件包含/README.md)、[WAF与CRS](../../WAF与CRS/README.md)、[扫描与结果判读](../../扫描与结果判读/README.md)、[HTTP协议](../../HTTP协议/README.md)、[代理与请求解析](../../代理与请求解析/README.md)、[命令执行边界](../../命令执行边界/README.md)、[SQL注入与参数绑定](../../SQL注入与参数绑定/README.md)、[NoSQL查询](../../NoSQL查询/README.md)、[XSS与输出编码](../../XSS与输出编码/README.md)、[模板与反序列化](../../模板与反序列化/README.md)、[SSRF与出口控制](../../SSRF与出口控制/README.md)、[JWT安全集成](../../JWT安全集成/README.md)、[OAuth与OIDC](../../OAuth与OIDC/README.md)、[SAML集成](../../SAML集成/README.md)、[GraphQL](../../GraphQL/README.md)、[WebSocket](../../WebSocket/README.md)、[Cookie与会话](../../Cookie与会话/README.md)。身份侧对应解析卡：[SAML解析](../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/SAML解析.md)、[OIDC配置检查](../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/OIDC配置检查.md)、[会话检查](../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/会话检查.md)
- 同类命令卡：[curl基础.md](../curl基础.md)、[ffuf目录枚举.md](../ffuf目录枚举.md)、[nuclei基础.md](../nuclei基础.md)、[敏感文件发现.md](../敏感文件发现.md)、[命令注入.md](../命令注入.md)
- 待办入口：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)
- 来源与许可：项目自行补写，MIT 许可；工具版本与命令按各自 `--help` 及本地靶场实测整理，第三方工具许可以各自仓库为准。

<!-- kb-navigation:start -->

- [API端点发现.md](API端点发现.md)
- [CMS扫描.md](CMS扫描.md)
- [CRLF注入.md](CRLF注入.md)
- [DotNet反序列化.md](DotNet反序列化.md)
- [GraphQL探测.md](GraphQL探测.md)
- [JWT密钥爆破.md](JWT密钥爆破.md)
- [JWT测试.md](JWT测试.md)
- [Java反序列化.md](Java反序列化.md)
- [NoSQL注入.md](NoSQL注入.md)
- [OAuth与OIDC检查.md](OAuth与OIDC检查.md)
- [PHP反序列化.md](PHP反序列化.md)
- [SAML检查.md](SAML检查.md)
- [SSRF探测.md](SSRF探测.md)
- [SSTI探测.md](SSTI探测.md)
- [TTY与执行确认.md](TTY与执行确认.md)
- [WAF识别.md](WAF识别.md)
- [WebSocket测试.md](WebSocket测试.md)
- [Web表单与输入要素提取.md](Web表单与输入要素提取.md)
- [Web爬取范围与URL过滤.md](Web爬取范围与URL过滤.md)
- [Web爬取响应留存与错误日志.md](Web爬取响应留存与错误日志.md)
- [Web无头爬取与XHR提取.md](Web无头爬取与XHR提取.md)
- [Web认证态爬取.md](Web认证态爬取.md)
- [Web爬取性能与预算控制.md](Web爬取性能与预算控制.md)
- [XSS上下文.md](XSS上下文.md)
- [XSS探测.md](XSS探测.md)
- [XXE探测.md](XXE探测.md)
- [curl代理与TLS.md](curl代理与TLS.md)
- [feroxbuster.md](feroxbuster.md)
- [ffuf主机与参数.md](ffuf主机与参数.md)
- [nuclei模板.md](nuclei模板.md)
- [sqlmap文件与命令.md](sqlmap文件与命令.md)
- [sqlmap请求定制.md](sqlmap请求定制.md)
- [sqlmap选项.md](sqlmap选项.md)
- [wpscan.md](wpscan.md)
- [下载与替代工具.md](下载与替代工具.md)
- [中间件版本线索.md](中间件版本线索.md)
- [主机与转发头.md](主机与转发头.md)
- [代理工具自动化.md](代理工具自动化.md)
- [原始HTTP报文.md](原始HTTP报文.md)
- [参数枚举.md](参数枚举.md)
- [反弹Shell对照.md](反弹Shell对照.md)
- [字典选择.md](字典选择.md)
- [文件传输.md](文件传输.md)
- [文件包含.md](文件包含.md)
- [管理后台线索.md](管理后台线索.md)
- [请求走私.md](请求走私.md)
- [路径规范化.md](路径规范化.md)

<!-- kb-navigation:end -->
