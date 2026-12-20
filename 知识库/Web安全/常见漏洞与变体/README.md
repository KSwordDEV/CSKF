# 常规 Web 漏洞与变体

[返回 Web 安全](../README.md)

从输入进入的位置、经过的解析器和最终访问的资源判断问题，再展开相应全文。这里串联 16 篇已有 OWASP Cheat Sheet 和 1 篇 WSTG 章节，补充中文阅读条件，不重复保存上游正文。原文中的请求、命令和代码没有在本次整理中执行；表中的核对项供代码审查和回归设计使用。

## 先按问题选择正文

| 问题 | 库内全文与重点小节 | 需要保留的判断前提 |
| --- | --- | --- |
| XSS：同一个值进入不同输出上下文 | [XSS 防护](../XSS与输出编码/XSS输出编码速查/原文.md)：`Output Encoding`、`Dangerous Contexts`、`HTML Sanitization`、`Safe Sinks` | 分开看 HTML 文本、属性、JavaScript、CSS 和 URL。按最终解析位置选编码；需要富文本的区域另外做 HTML 清洗。统一转义或单个 CSP 头不能覆盖所有上下文。 |
| DOM XSS：数据流跨过 HTML 与脚本解析 | [DOM 型 XSS 防护](../XSS与输出编码/DOM型XSS防护速查/原文.md)：规则 6、规则 7、`Complex Contexts`、`Usually Safe Methods` | 跟踪 source 到 sink 的完整数据流。纯文本优先用 `textContent`；`setAttribute` 的安全性取决于属性名和属性值语义，URL 或事件属性需要单独审查。 |
| CSRF：SameSite、JSON 与客户端发起的请求 | [CSRF 防护](../../参考资料/引用原文/OWASP跨站请求伪造防护/可读原文.md)：`Fetch Metadata headers`、`Disallowing simple requests`、`Dealing with Client-Side CSRF Attacks`、`SameSite`、`Using Standard Headers to Verify Origin` | 记录实际 Cookie 发送情况、请求方法、服务端接受的 Content-Type、来源校验和浏览器条件。服务端声明 JSON 不等于拒绝简单内容类型；same-site 与 same-origin 不同，兄弟子域需要单列信任边界。 |
| SSRF：目标约束、协议、重定向和云元数据 | [SSRF 防护](../SSRF与出口控制/SSRF防护速查/原文.md)：两个 `Cases`、`IMDSv2 in AWS`、`Deny-list (Last Resort)` | 先区分固定可信目标与任意外部目标，再检查协议、地址规范化、DNS 解析、每跳重定向和网络出口。AWS IMDSv2 是纵深措施，不能代替应用目标约束，也不能代表其他云的行为。 |
| SQLi：ORM、动态结构与二阶查询 | [SQL 注入防护](../SQL注入与参数绑定/SQL注入防护速查/原文.md)：`SQL Injection in ORM Query Languages`、`Parameterized Queries`、`Allow-List Input Validation`；[WSTG SQL 注入](../安全测试方法/WSTG选读/23-SQL注入与查询边界.md)：`Second-Order SQL Injection` | 每次构造查询都绑定数据值；表名、列名和排序方向用业务固定映射。入库时绑定不保证出库后拼接安全，二阶问题要跟到报表、后台任务等后续查询。 |
| 文件上传：文件名、内容、解析链与存储 | [文件上传防护](../文件上传/文件上传速查/原文.md)：`Extension Validation`、`Content-Type Validation`、`File Signature Validation`、`File Content Validation`、`File Storage Location` | 同时看服务端解码后的文件名、MIME 检测、实际解析器、大小和解压限制、存储位置及下载授权。客户端 Content-Type 不可信；文件特征匹配只是一项检查。可上传或下载不能证明服务器会执行文件。 |
| 会话：固定、权限变化、退出与失效窗口 | [会话管理](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Session_Management_Cheat_Sheet.md)：`Renew the Session ID After Any Privilege Level Change`、`Automatic Session Expiration`、`Manual Session Expiration` | 分别检查登录、权限变化、重新认证、超时和退出。轮换新标识还要核对旧标识的服务器端失效及并发窗口；浏览器删除 Cookie 不等于服务器会话已失效。 |
| 安全响应头：缺失、过时配置与部署不兼容 | [HTTP 响应头](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/HTTP_Headers_Cheat_Sheet.md)：各响应头说明及 `Adding HTTP Headers in Different Technologies` | 按 HTTPS、反向代理、子域、跨源资源和兼容条件部署。区分建议值、过时头和特定环境配置；报告影响时仍需说明实际页面和浏览器行为。 |

## 从基础漏洞展开变体

以下全文位于既有 OWASP 手册中。先读右侧的区别，再按需要展开。

| 变体或相邻问题 | 全文 | 与基础问题的区别 |
| --- | --- | --- |
| DOM Clobbering | [DOM Clobbering 防护](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/DOM_Clobbering_Prevention_Cheat_Sheet.md) | 检查 HTML 命名属性是否覆盖脚本使用的值，以及被覆盖的值是否到达危险 sink；发现 HTML 注入还不足以证明脚本执行。 |
| CORS 配置 | [CORS 安全](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/CORS_Security_Cheat_Sheet.md) | 结合允许的 Origin、凭据模式和数据敏感性判断。公开资源允许任意来源不自动构成敏感数据泄漏。浏览器允许读取与请求能够发送也要分开记录。 |
| CSP 部署 | [内容安全策略](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Content_Security_Policy_Cheat_Sheet.md) | 区分报告模式和强制执行，核对脚本来源、加载方式和兼容性；报告事件不等于浏览器已阻断。 |
| HTTP 请求走私 | [请求走私防护](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/HTTP_Request_Smuggling_Prevention_Cheat_Sheet.md) | 关注代理链、协议转换和消息定界的一致性。单个异常响应不足以证明链路存在解析分歧；需保留各组件及配置证据。 |
| 路径遍历 | [路径遍历防护](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Path_Traversal_Prevention_Cheat_Sheet.md) | 审查规范化后的目标、允许根目录和文件系统行为；输入字符串通过字符检查，不代表最终路径仍在允许范围。 |
| SSTI | [服务端模板注入防护](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Server_Side_Template_Injection_Prevention_Cheat_Sheet.md) | 区分将输入作为模板数据与将输入编译成模板，保留引擎、表达式能力及运行权限前提。 |
| 文档与媒体转换 | [服务端文档与媒体渲染](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Server_Side_Document_and_Media_Rendering_Cheat_Sheet.md) | 上传后的转换器可能另有外部资源加载和进程隔离边界；与上传存储、取回授权分别检查。 |
| XS-Leaks | [跨站信息泄漏](../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/XS_Leaks_Cheat_Sheet.md) | 区分可观察差异、稳定推断与实际敏感信息。保留浏览器、缓存及跨源隔离条件，避免将不稳定差异直接归因为数据泄漏。 |

## 浏览器机制补充

[MDN 浏览器安全](../浏览器边界/MDN浏览器安全/README.md)补充 Permissions Policy、混合内容、`upgrade-insecure-requests`、CSP `sandbox` 与 CHIPS 五篇机制页，分别说明权限继承、升级/阻断、文档能力限制和 Cookie 分区条件。它们有助于解释防护生效条件，不替代具体漏洞的影响验证；动态兼容表未完整取得，全文与两张上游截图仅本地保存。

## 把阅读结果写成可核对的记录

先记录数据或资源属于谁，再写输入在哪次解析或状态变化中改变了含义。回归断言应覆盖以下内容：

- **功能仍可用。** 合法输入、允许的跨源调用或本人的资源访问仍能成功。
- **危险变化被约束。** 按具体问题检查输出上下文、查询结构、最终地址、文件路径、会话状态或资源归属。不要只断言返回码。
- **失败后的状态正确。** 对会话、上传和其他状态修改接口，检查拒绝后没有留下不应存在的会话、文件或业务状态。
- **条件可复核。** 保留浏览器与组件版本、配置、请求及响应的相关字段。来源中的预期结果和本机观测分别标明；只有阅读或审查时写清尚未执行。

这组入口用于定位已有全文，未覆盖的变体仍需补充相应机制、案例和回归证据，不能从目录齐全推断漏洞变体已覆盖。

## 出处、版本与许可

- 上游发布者：OWASP Cheat Sheet Series Team and contributors、OWASP WSTG contributors。官方入口为 [Cheat Sheet Series](https://cheatsheetseries.owasp.org/) 与 [WSTG](https://owasp.org/www-project-web-security-testing-guide/)；具体原始地址和校验值见所链接全文及来源说明。
- 经典 Web 速查页的固定提交、取得时间及适用条件见[选定普通 Web 安全文档来源说明](../../参考资料/来源说明/OWASP%20Cheat%20Sheet%20Series：选定普通%20Web%20安全文档.md)。
- 会话、HTTP 头及八篇变体页沿用既有手册提交 `53fd57a77a0a61e33fdffcb99268f639ee6aaa91`；原工作包记录取得时间为 `2026-12-20T10:49:01+00:00`，见[逐篇来源与许可](../../安全开发/应用安全工程/OWASP安全速查手册/来源与许可.md)。
- CSRF 使用已有网页转换稿，原记录取得时间为 `2026-12-20T09:08:35.121159+00:00`，没有固定提交；见[该篇来源说明](../../参考资料/引用原文/OWASP跨站请求伪造防护/来源说明.md)。WSTG 使用已有开发版快照，见[WSTG 来源说明](../安全测试方法/WSTG选读/来源说明.md)，不标作正式 5.0 发布版。
- 本库于 2026-12-20 补写中文问题、判断前提和阅读顺序，未改上游正文。本页涉及上游说明的改编按 CC BY-SA 4.0 分发，保留 OWASP 署名；见[库内许可原件](../../安全开发/应用安全工程/OWASP安全速查手册/许可与署名/LICENSE.md)。
- 本次核对的是现存本地文件及官方目录，没有重新核实各篇相对于上游的正文更新。
