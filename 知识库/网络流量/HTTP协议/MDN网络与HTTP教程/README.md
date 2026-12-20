# Web请求与浏览器安全前提

MDN Web Docs contributors 编写的原有 32 篇英文全文均保留。下面先列 7 篇直接用于 Web 安全学习的文章；其他已入库文章放在后面作为参考。中文标题与导航用于选读，原文正文、代码和图件保留。出处、固定提交、许可和原始 SHA-256 见 [来源说明](来源说明.md)。

| 阅读顺序 | 安全用途 |
| --- | --- |
| [同源策略](22-同源策略.md) | 区分跨源读取、写入、嵌入和存储的边界；原文包含 CSRF 防护前提。 |
| [跨源资源共享](23-跨源资源共享.md) | 核对 Origin、预检、凭据与服务端允许读取响应的条件。 |
| [OPTIONS 方法](29-OPTIONS方法.md) | 对照 CORS 预检请求和允许方法、标头的响应示例。 |
| [Cookie](13-Cookie.md) | 理解会话 Cookie、Secure、HttpOnly、SameSite、作用域和前缀。 |
| [Set-Cookie 标头](31-Set-Cookie标头.md) | 查 Cookie 安全属性的语法、限制和浏览器接受条件。 |
| [请求方法的安全语义](10-HTTP请求方法.md) | 核对 safe、幂等与副作用，配合跨站请求和 SameSite 规则阅读。 |
| [Cache-Control 标头](30-Cache-Control标头.md) | 核对敏感响应的 no-store、private 等缓存指令，避免误解共享缓存边界。 |

没有新增独立的安全响应头教程；安全主线从已有标头页选用 Set-Cookie 与 Cache-Control。MDN 源码中的链接宏可读出参数，规范与浏览器兼容性表的构建指令未展开。本地没有的参考链接指回 MDN 官网。
 
## 原有参考文章

以下 25 篇已入库文章继续保留。今后不再新增普通计算机基础与 HTTP 百科材料。

- 联网与浏览器：[互联网如何工作](01-互联网如何工作.md)、[域名](02-什么是域名.md)、[URL](03-什么是URL.md)、[浏览网页](04-浏览网页.md)。
- HTTP 基础：[概览](05-HTTP概览.md)、[消息](06-HTTP消息.md)、[发展](07-HTTP发展.md)、[典型会话](08-典型HTTP会话.md)、[连接管理](09-HTTP连接管理.md)、[标头索引](11-HTTP标头.md)、[状态码](12-HTTP状态码.md)。
- 缓存与响应：[HTTP 缓存](14-HTTP缓存.md)、[条件请求](15-条件请求.md)、[内容协商](16-内容协商.md)、[重定向](17-重定向.md)、[范围请求](18-范围请求.md)、[MIME 类型](19-MIME类型.md)、[常见 MIME 类型](20-常见MIME类型.md)。
- 转发：[代理服务器与隧道](21-代理服务器与隧道.md)、[Host 标头](32-Host标头.md)。
- 方法参考：[GET](24-GET方法.md)、[POST](25-POST方法.md)、[HEAD](26-HEAD方法.md)、[PUT](27-PUT方法.md)、[DELETE](28-DELETE方法.md)。

<!-- kb-navigation:start -->

- [图件/](图件/README.md)
- [01-互联网如何工作.md](01-互联网如何工作.md)
- [02-什么是域名.md](02-什么是域名.md)
- [03-什么是URL.md](03-什么是URL.md)
- [04-浏览网页.md](04-浏览网页.md)
- [05-HTTP概览.md](05-HTTP概览.md)
- [06-HTTP消息.md](06-HTTP消息.md)
- [07-HTTP发展.md](07-HTTP发展.md)
- [08-典型HTTP会话.md](08-典型HTTP会话.md)
- [09-HTTP连接管理.md](09-HTTP连接管理.md)
- [10-HTTP请求方法.md](10-HTTP请求方法.md)
- [11-HTTP标头.md](11-HTTP标头.md)
- [12-HTTP状态码.md](12-HTTP状态码.md)
- [13-Cookie.md](13-Cookie.md)
- [14-HTTP缓存.md](14-HTTP缓存.md)
- [15-条件请求.md](15-条件请求.md)
- [16-内容协商.md](16-内容协商.md)
- [17-重定向.md](17-重定向.md)
- [18-范围请求.md](18-范围请求.md)
- [19-MIME类型.md](19-MIME类型.md)
- [20-常见MIME类型.md](20-常见MIME类型.md)
- [21-代理服务器与隧道.md](21-代理服务器与隧道.md)
- [22-同源策略.md](22-同源策略.md)
- [23-跨源资源共享.md](23-跨源资源共享.md)
- [24-GET方法.md](24-GET方法.md)
- [25-POST方法.md](25-POST方法.md)
- [26-HEAD方法.md](26-HEAD方法.md)
- [27-PUT方法.md](27-PUT方法.md)
- [28-DELETE方法.md](28-DELETE方法.md)
- [29-OPTIONS方法.md](29-OPTIONS方法.md)
- [30-Cache-Control标头.md](30-Cache-Control标头.md)
- [31-Set-Cookie标头.md](31-Set-Cookie标头.md)
- [32-Host标头.md](32-Host标头.md)
- [LICENSE.md](LICENSE.md)
- [来源说明.md](来源说明.md)

<!-- kb-navigation:end -->
