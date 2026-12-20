# Ubuntu网络与参数加固

实收三篇Ubuntu security documentation完整说明：Unnecessarily open ports、Dangerous sysctls、Unnecessary packages。原始HTML、阅读稿、来源与图片状态保存在本主题 `本地阅读/站点文章/`，共41个标题、124段落、23个原pre代码或输出块；正文表格和明确img均为0。

## 从暴露面到具体改动

| 要回答的问题 | 先读哪篇 | 需要保留的条件 |
| --- | --- | --- |
| 哪些监听服务不该对外开放 | Unnecessarily open ports | 同时查服务用途、进程、监听地址、IPv4/IPv6、宿主网络与防火墙；本地监听不等于任意外部网络均可达 |
| 哪项sysctl可能削弱现有保护 | Dangerous sysctls | 参数适用对象、当前值、发行版默认值、临时与持久配置、重启及业务影响；不是可直接批量应用的基线脚本 |
| 怎样减少不需要的软件组件 | Unnecessary packages | Essential/Priority、依赖、手动与自动安装状态、Recommends/Suggests、残留配置和过时包；先查依赖再决定删除范围 |

端口检查页包含本机查询与输出示例，以及服务禁用、绑定地址和防火墙控制的不同作用。只看到端口号不能判断漏洞；需要说明服务在什么接口、什么网络和什么规则下暴露。防火墙未取得的专章不能用搜索摘要代替。

sysctl页涵盖链接与FIFO保护、core dump、内核日志与地址显示、kexec和模块加载、ptrace限制、ICMP redirects、反向路径过滤、SYN cookies、TCP timestamps及映射地址参数。上游对ICMP redirects、rp_filter、模块加载等项目写有兼容性或功能前提，不能只摘取建议值。

原文将`kernel.randomize_va_space`描述为kASLR，本库保留该句，但不据此把它解释为内核地址随机化的控制开关；这里的术语需对照内核接口文档另核。正文中出现的示例core dump处理器也不是本库替所有主机选定的配置。

包管理页保留命令与输出，数量23包含输出块，不代表23个独立实验。卸载、purge和自动依赖清理的影响不同；本库没有执行其中任何命令，也未修改服务、网络或sysctl。

## 保存与核验

三页唯一`article#furo-main-content`与阅读稿的规范化连续文字全等，23个原pre内容及顺序全等。sysctl阅读稿两处标题改为行内代码，保留通配星号，避免Markdown将其解释成强调；原始HTML不变，初始与修改后的阅读稿摘要均记在来源说明。

另一个Firewall候选发生跨host重定向，未跟随、未取得正文，不计入三篇。外链手册和相邻安全机制页没有全量下载，阅读稿中的网站相对链接不保证离线可用。

## 来源、快照与许可

发布者：Canonical Ltd.，Ubuntu security documentation。取得日期：2026-12-20 UTC；逐篇取得时间、响应头及SHA-256保存在来源说明。没有统一发行版号，不把页脚更新时间、HTTP Last-Modified和文章发表时间混用。

| 原始章标题 | 原始地址 | 可见Last updated |
| --- | --- | --- |
| Unnecessarily open ports | https://documentation.ubuntu.com/security/common-mistakes/unnecessarily-open-ports/ | 2026-01-22 |
| Dangerous sysctls | https://documentation.ubuntu.com/security/common-mistakes/dangerous-sysctls/ | 2026-07-03 |
| Unnecessary packages | https://documentation.ubuntu.com/security/common-mistakes/unnecessary-packages/ | 2026-05-01 |

三页HTML页脚明确声明CC BY-SA 3.0，声明随原件保留；HTML模板与外链材料许可范围不扩大推定，全文继续仅本地。本文为本库原创导读，采用MIT。
