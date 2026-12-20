# Flask 与 Werkzeug：上传、请求资源和代理信任

[返回服务端框架](../README.md)

新增 **4 篇安全工程教程章、2 篇手册参考**，复用已有 Flask Security Considerations 1 篇。新增页面标题标 **3.1.x**，`stable` 为可变地址；复用章版本为 **Flask 3.1.2**，两者不能混作同一补丁版。

## 按问题读正文

| 问题 | 本机已收章节 | 实施时核对 |
| --- | --- | --- |
| 文件上传和保存 | Flask / Uploading Files | 文件名处理、存储位置、响应方式、总请求上限及访问授权分别检查；扩展名允许列表不能证明内容可信。 |
| 请求占用内存和解析资源 | Werkzeug / Dealing with Request Data | 总请求字节、非文件表单字段大小和 multipart 部件数是不同上限；读取 `get_data()` 会把完整数据放入内存。 |
| 应用位于反向代理之后 | Flask / Tell Flask it is Behind a Proxy | 先画出实际代理链，确定每种转发头由谁覆盖或追加，再设置计数。 |
| 转发头具体改哪些字段 | Werkzeug / X-Forwarded-For Proxy Fix | 逐项查看 `x_for`、`x_proto`、`x_host`、`x_prefix`，不能把一种头的跳数套给所有头。 |
| nginx 与 WSGI 的连接 | Flask / nginx | 原例仅展示 HTTP 反向代理连接，`listen 80`、`server_name _` 和本机监听地址不是完整生产安全配置。 |
| 开发服务器的使用边界 | Werkzeug / Serving WSGI Applications | 开发服务器、重载器、交互调试器和临时证书不能当作生产基线。 |

本机全文入口：`知识库/Web安全/服务端框架/Pallets安全工程/本地阅读/README.md`。每篇保留英文全文、原始 HTML、转换稿及来源；没有用中文导读替代上游正文。

## 转义、Cookie 和 Host：直接复用已有安全章

[Flask Security Considerations 原文](../../../参考资料/引用原文/Flask的Web安全/原文.rst)已包含 Resource Use、XSS、CSRF、JSON、安全响应头、Cookie 和 Host 校验，本批不重复下载或计数。

- Jinja 自动转义不覆盖所有 URL 与属性语义；属性保留引号，用户输入不能仅因包装成“安全 HTML”就成为可信数据。上传 HTML 的返回方式也影响最终输出边界。
- `Secure`、`HttpOnly`、`SameSite` 分别约束传输、脚本读取与跨站发送。它们不能互相替代，也不等于完成 CSRF 防护。
- Flask 3.1.2 原章建议用 `TRUSTED_HOSTS` 限制允许的 Host。外部 URL 生成与代理转发主机的信任须一起检查，不能只配置 ProxyFix。

## 资源限制与部署条件

Uploading Files 示例的 `MAX_CONTENT_LENGTH = 16 * 1000 * 1000` 使用十进制字节，不是 16 MiB。原章提示开发服务器可能表现为连接重置，而不是客户端收到 413；实际响应还受 HTTP/WSGI 层影响。

Dealing with Request Data 分开说明总请求体上限 `max_content_length`、非文件字段内存上限 `max_form_memory_size`（原章标默认 500 kB）和部件数 `max_form_parts`（原章标默认 1000）。核对实际依赖及服务器配置，不用单项上限代替其他项。直接读取 `wsgi.input` 或混用解析入口还需连同原章条件阅读。

ProxyFix 的 `x_for` 修改 `REMOTE_ADDR`，`x_proto` 修改 `wsgi.url_scheme`，`x_host` 会影响 `HTTP_HOST`、`SERVER_NAME`、`SERVER_PORT`，`x_prefix` 修改 `SCRIPT_NAME`。每种头分别配置信任数量。原始字段保存在 `werkzeug.proxy_fix.orig` 供检查，但保留旧值不能证明转发头可信。

Serving WSGI Applications 保留完整 API 参考。交互调试器不应对公网暴露；TLS 参数说明不意味着开发服务适合生产。证书生成小节含 1024 位 RSA、SHA-1 的历史命令，原件保留但不作为当前工程建议，也未执行。证书使用遵从当前组织策略与受维护的 CA/TLS 实现。

## 归档状态

独立复核通过：新增 6 篇共 **28 个标题、166 段正文、21 个代码块**；代码的缩进、空行、末尾 LF 和顺序相同。37 个显式锚点、1 个表格的 4 个单元格、原文/阅读稿摘要及 77 个本地链接通过。没有正文标签页分支；正文图件 0、缺图 0，没有图像解码对象。

官方两份 BSD-3-Clause 许可页已保存，既有复用章的版本化许可亦已核对。完整 HTML 与阅读稿仍按本批范围保留本地，公开仓库交付导读；版权、条件和免责声明见本机许可原件。未运行上传、超大请求、调试器、代理配置或服务部署实验。

## 出处

- Flask：[Uploading Files](https://flask.palletsprojects.com/en/stable/patterns/fileuploads/)、[Tell Flask it is Behind a Proxy](https://flask.palletsprojects.com/en/stable/deploying/proxy_fix/)、[nginx](https://flask.palletsprojects.com/en/stable/deploying/nginx/)。
- Werkzeug：[Dealing with Request Data](https://werkzeug.palletsprojects.com/en/stable/request_data/)、[X-Forwarded-For Proxy Fix](https://werkzeug.palletsprojects.com/en/stable/middleware/proxy_fix/)、[Serving WSGI Applications](https://werkzeug.palletsprojects.com/en/stable/serving/)。
- 发布者：Pallets 官方文档；2026-12-20 UTC 取得。新页面标 3.1.x，精确补丁版与固定提交未核；各篇本机来源说明保留精确时间、摘要和许可依据。
- 本页中文说明为本项目补写，MIT；第三方原文保持各自许可。
