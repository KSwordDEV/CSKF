# OSINT 命令卡

本目录收录公开信息调查（OSINT）常用命令卡，覆盖域名、DNS、证书透明度、网页存档、搜索语法、代码托管搜索、测绘平台、专项工具、公开文件、IP/ASN、泄漏查询和邮件头分析。所有命令卡均按“授权范围、最小请求、可复核证据”原则编写；第三方平台 API Key、账号和查询配额需由使用者自行准备。

## 索引

| 编号 | 命令卡 | 主题 | 证据状态 |
| --- | --- | --- | --- |
| R-OSINT-01 | [域名注册](域名注册.md) | WHOIS/RDAP 与 NS 查询 | 靶场实测 |
| R-OSINT-02 | [DNS全景](DNS全景.md) | A/AAAA/MX/TXT/NS/CNAME/SOA 与邮件安全 DNS | 靶场实测 |
| R-OSINT-03 | [证书透明度](证书透明度.md) | crt.sh 查询、SAN 与历史证书核对 | 靶场实测 |
| R-OSINT-04 | [网页存档](网页存档.md) | Wayback CDX、快照对比与差异 | 靶场实测 |
| R-OSINT-05 | [搜索语法](搜索语法.md) | 搜索引擎高级语法与结果保存 | 靶场实测 |
| R-OSINT-06 | [GitHub搜索](GitHub搜索.md) | GitHub 代码搜索 API 与 gh 文档分支 | 靶场实测 |
| R-OSINT-07 | [网络空间测绘](网络空间测绘.md) | Shodan/FOFA/Censys/Quake 结果解析 | 靶场实测 |
| R-OSINT-08 | [urlscan](urlscan.md) | urlscan.io API 查询与结果解析 | 靶场实测 |
| R-OSINT-09 | [SpiderFoot](SpiderFoot.md) | 模块枚举、扫描参数与结果输出 | 文档核对 |
| R-OSINT-10 | [Maltego](Maltego.md) | 安装版本、实体与 Transform 使用边界 | 文档核对 |
| R-OSINT-11 | [recon-ng](recon-ng.md) | 工作区、资源文件与模块化流程 | 文档核对 |
| R-OSINT-12 | [账号探测](账号探测.md) | Sherlock 与 holehe 参数及复核 | 文档核对 |
| R-OSINT-13 | [元数据提取](元数据提取.md) | exiftool/JQ 读取、Office XML、批量筛选与清除副本；Archive::Zip/DOCX/PDF 清理限制 | 靶场实测 |
| R-OSINT-14 | [公开文件](公开文件.md) | 公开目录文件链接、下载、类型与哈希 | 靶场实测 |
| R-OSINT-15 | [IP与ASN](IP与ASN.md) | WHOIS/RDAP IP、ASN、PTR 与归属补充 | 靶场实测 |
| R-OSINT-16 | [泄漏查询](泄漏查询.md) | Pwned Passwords k-anonymity 与 HIBP API | 靶场实测 |
| R-OSINT-17 | [邮件头分析](邮件头分析.md) | 邮件头解析与 SPF/DMARC/DKIM 核对 | 靶场实测 |
| R-KALI-016 | [域名与邮箱基础情报](域名与邮箱基础情报.md) | dmitry `-winsepo <file> <host>`、GHunt 登录/邮箱查询/JSON 输出与凭据清理（文档核对） | 文档核对 |

## 判读要点

- 评分与归属信息只能作为线索：WHOIS/RDAP、CT、DNS、PTR、GeoIP 和测绘平台都有缓存、历史记录、共享主机或地区误差，报告应标注来源和查询时间。
- 对第三方平台查询遵守授权范围、服务条款和速率限制；不要用泄露库结果猜测密码或尝试登录他人账号，账号探测结果需人工打开来源页面确认归属。
- 保存证据时记录原始 URL/端点、HTTP 状态码、响应摘要、查询时间和必要哈希；公开文档中的真实个人数据、API Key、内部路径应脱敏。
- 标为“文档核对”的卡片已验证本地工具版本/帮助或接口结构，但联网模块/平台调用未在本机执行；不要把它们描述为完整实测结果。
- 工具更新可能改变参数或接口路径；执行前先核对当前版本帮助和官方文档，涉及主动扫描、下载或账号探测时先取得明确授权。

## 相关

- [数字取证](../../../README.md)
- [操作命令卡](../../../操作命令卡/README.md)
- [数据契约](../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [DNS全景.md](DNS全景.md)
- [GitHub搜索.md](GitHub搜索.md)
- [IP与ASN.md](IP与ASN.md)
- [Maltego.md](Maltego.md)
- [SpiderFoot.md](SpiderFoot.md)
- [recon-ng.md](recon-ng.md)
- [urlscan.md](urlscan.md)
- [元数据提取.md](元数据提取.md)
- [公开文件.md](公开文件.md)
- [域名与邮箱基础情报.md](域名与邮箱基础情报.md)
- [域名注册.md](域名注册.md)
- [搜索语法.md](搜索语法.md)
- [泄漏查询.md](泄漏查询.md)
- [网络空间测绘.md](网络空间测绘.md)
- [网页存档.md](网页存档.md)
- [证书透明度.md](证书透明度.md)
- [账号探测.md](账号探测.md)
- [邮件头分析.md](邮件头分析.md)

<!-- kb-navigation:end -->
