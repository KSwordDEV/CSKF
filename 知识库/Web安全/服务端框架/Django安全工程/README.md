# Django 6.0安全工程

实收六篇Django 6.0官方完整章节，覆盖安全总览、CSRF机制与接入、clickjacking、Middleware和部署清单。原始HTML、阅读稿与逐篇来源位于本主题 `本地阅读/站点文章/`，共25个代码块，正文明确img、缺图与表格均为0。库内旧版入门及设置参考保留，不计作本批新增。

## 六章怎么用

| 当前问题 | 本地文章标题 | 需要带入的项目事实 |
| --- | --- | --- |
| 框架负责哪些防护，应用还需补什么 | Security in Django | 模板输出上下文、数据库参数、Host来源、上传存储与网络边界；总览也指出Django本身不负责登录节流 |
| 表单或AJAX请求被CSRF拒绝 | Cross Site Request Forgery protection；How to use Django’s CSRF protection | Cookie与令牌来源、Origin/Referer、HTTPS、缓存及中间件顺序；不能仅凭请求有token判断链路正确 |
| 页面不应被第三方iframe嵌入 | Clickjacking Protection | 哪些页面需要嵌入、全局中间件、视图例外、其他响应头与浏览器支持 |
| TLS在反向代理终止 | Middleware；Security in Django | 哪台设备终止TLS、是否清除不可信转发头、Django如何判断HTTPS |
| 上线前排查敏感配置与错误页面 | Deployment checklist | 密钥保存、DEBUG、ALLOWED_HOSTS、数据库及缓存可达性、静态和上传文件、日志与错误报告 |
| 启用6.0的CSP能力 | Middleware，再查其上游CSP专章链接 | 实际资源来源、内联内容、报告端点及浏览器支持；本批没有取得CSP专章 |

Middleware按官方整章保留，包含SecurityMiddleware、HSTS、Referrer-Policy、COOP、clickjacking以及6.0的CSP和处理顺序。缓存、会话等相邻组件会改变最终行为，不能只抽一条设置而忽略顺序条件。

模板自动转义不覆盖任意HTML上下文；直接拼接SQL、直接读取未验证的Host、错误信任反向代理头，仍需应用和部署配置处理。上传阈值与请求体上限也不是同一个控制点，应结合ASGI/WSGI、外层服务器、落盘目录和上传内容的服务域名查阅。

## 保存范围

页面实际版本选择器与导航均为6.0；这是持续更新的文档分支，不表示固定补丁版或本机安装版本。逐篇来源说明保存原始响应、取得时间及SHA-256。正文其他章节和站外链接没有整站镜像；原始HTML可能包含脚本及远程资源，仅作原件，不直接作为离线网页打开。

25个代码块按原文内容、缩进和顺序保存。没有启动Django、执行部署检查、加载中间件配置或请求实验目标；防护效果是上游说明，项目实际响应头、CSRF行为和代理边界尚未实测。

## 来源与版权状态

发布者及页面版权归属：Django Software Foundation and individual contributors。取得日期：2026-12-20 UTC；逐篇作者与发表日期未单列，HTTP日期和页脚年份不代替发表时间。

| 原始章标题 | 原始地址 |
| --- | --- |
| Security in Django | https://docs.djangoproject.com/en/6.0/topics/security/ |
| Cross Site Request Forgery protection | https://docs.djangoproject.com/en/6.0/ref/csrf/ |
| How to use Django’s CSRF protection | https://docs.djangoproject.com/en/6.0/howto/csrf/ |
| Clickjacking Protection | https://docs.djangoproject.com/en/6.0/ref/clickjacking/ |
| Middleware | https://docs.djangoproject.com/en/6.0/ref/middleware/ |
| Deployment checklist | https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/ |

文档再分发条件尚未完成核实，第三方全文继续仅本地。本文为本库原创导读，采用MIT。
