# Express 安全部署

[返回服务端框架](../README.md)

本机新增保存 Express 官方《Production Best Practices: Security》完整正文 1 篇。先读输入与重定向边界，再看响应头、会话存储、Cookie 和依赖维护。它是部署检查文章，不是每个配置都已验证的 Express 5 配方。

## 阅读重点

| 原文章节 | 实施时需要确认 |
| --- | --- |
| Don’t use deprecated or vulnerable versions / Use TLS | 核对实际 Express、Node.js 和 TLS 终止组件版本；文档网页没有给出本机运行版本。 |
| Do not trust user input / Prevent open redirects | 重定向目标的协议、主机和业务允许范围分别确定。原文示例的 `host` 比较只是其示例条件，不自动覆盖应用接受的全部 URL 语义。 |
| Use Helmet | 按实际 Helmet 版本核对默认头，并用正常页面、资源加载和嵌入场景验证策略；不能只凭依赖已安装认定生效。 |
| Reduce fingerprinting | 隐藏 `X-Powered-By` 或自定义错误页只能减少一部分信息；仍需处理输入、权限和错误响应。 |
| Use cookies securely | `express-session` 默认内存存储不适合生产。`cookie-session` 把会话数据放在客户端，不能把可读数据当作保密数据。Cookie 名称、发送范围与安全属性分别检查。 |
| Prevent brute-force attacks against authorization / Ensure your dependencies are secure | 认证限制同时考虑账号和来源维度，结合实际代理链判断来源；保留依赖清单、审计结果和修复版本，而不是只记录命令执行过。 |

## 示例里的版本与部署条件

- 页面保留 Express 2.x/3.x 历史说明、旧模块名称及安全检查工具链接，不据此推荐旧版本。文档没有固定到某个补丁版本。
- `trust proxy=1` 依赖实际网络路径和最后一跳代理的头部覆盖策略。多入口、不同跳数路径须另核，参考[按已知代理地址设置 trust proxy](../../代理与请求解析/Express%205：按已知代理地址设置%20trust%20proxy.md)。
- 会话示例中的 `s3Cur3`、`key1`、`key2` 是上游演示常量，不是生产配置。保留原样用于理解原文，不把它们复制为部署秘密。
- Cookie 的 `domain`、`path` 控制发送范围，不应当作业务授权边界；`HttpOnly` 限制脚本读取 Cookie，不能代替输出编码或阻止所有脚本发起的操作。`SameSite` 与 CSRF 条件另见[常规 Web 漏洞与变体](../../常见漏洞与变体/README.md)。

本机静态核对了正文 16 个标题、40 个段落和 17 个代码块。代码逐字、缩进、空行和次序与原 HTML 的行容器及页面复制数据均相符；明确的 7 个隐藏标签页分支已离线展开，分别标注包管理器、CommonJS 或 ESM。正文表格 0、`img` 0，不计新增原图。

## 本机全文

本机入口为 `知识库/Web安全/服务端框架/Express安全部署/本地阅读/README.md`，包含原始 HTML、静态阅读稿、来源和图片清单。许可细项待核，全文不随公开仓库分发。原 HTML 可能含远程资源及脚本，只保留作原件，不直接打开执行。

本次没有安装依赖、启动应用、连接 TLS、执行审计命令或运行文中的示例。

## 出处

- 上游：[Express — Production Best Practices: Security](https://expressjs.com/en/advanced/best-practice-security/)；原输入为同路径的 `.html` 地址，由站点正常重定向至上述地址。
- 取得时间：2026-12-20 15:39:50 UTC。HTTP `Last-Modified` 为 2026-12-16，不当作文章发表日期或软件版本。
- 发布者：Express 官方文档；具体作者、网页固定版本和全文许可待核。原件、阅读稿校验值保留在本机来源说明。
- 本页中文导读由本项目编写，MIT；第三方全文不因此改用 MIT。
