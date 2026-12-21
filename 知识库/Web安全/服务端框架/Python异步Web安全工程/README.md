# FastAPI 与 aiohttp：跨域、输出与代理边界

[返回服务端框架](../README.md)

新增 **4 篇完整官方文档**：FastAPI 的 CORS、Response Model、Behind a Proxy，以及 aiohttp 的 Web Server Advanced。FastAPI 使用 ASGI；aiohttp 章按其自身的 asyncio Web 服务器模型阅读，两者的启动参数和中间件不能直接互换。本文补充安全阅读条件，完整英文原文、代码和原图保存在本机。

## 按问题选择章节

| 问题 | 已收正文与小节 | 需要核对的边界 |
| --- | --- | --- |
| 前端跨源调用 API | FastAPI / CORS：Origin、Use CORSMiddleware、Preflight、Simple requests | Origin 包含协议、主机和端口；预检放行、实际请求处理与响应可读是不同阶段。凭据模式须结合浏览器行为与明确的来源策略。 |
| API 意外返回内部字段 | FastAPI / Response Model：Add an output model、Data Filtering、Disable Response Model | 使用不含内部字段的输出模型；同时声明返回类型与 `response_model` 时，后者优先。不能把关闭模型或直接构造响应的路径当成同样经过模型过滤。 |
| HTTPS 终结在代理，重定向协议或前缀错误 | FastAPI / Behind a Proxy：Forwarded Headers、root_path、Docs UI | 核对接入代理的真实地址、转发头处理和剥离前缀规则；`root_path` 表达部署前缀，不承担来源认证或访问授权。 |
| aiohttp 代理头、静态文件和请求体重复读取 | Web Server Advanced：Deploying behind a Proxy、Static file handling、Request Body Stream Consumption | 默认不采信转发头；静态目录边界和流读取方式分别核对，不能用中间件名称推断其行为。 |
| 客户端断开后业务只完成一半 | aiohttp / Peer disconnection、Cleanup Context、Graceful shutdown | 明确是否开启处理任务取消，哪些写入需作为一个受保护操作完成，以及停机时如何等待和清理。 |

本机全文入口：`知识库/Web安全/服务端框架/Python异步Web安全工程/本地阅读/README.md`。公开检出只有本页导读，不含被忽略的全文和原图。

## CORS：保留原文矛盾，实施时明确允许项

CORS 章的应用示例同时设置 `allow_credentials=True`、`allow_methods=["*"]`、`allow_headers=["*"]`；后文参数说明却要求凭据模式下 `allow_origins`、`allow_methods` 和 `allow_headers` 全部显式列出。原文两处说法不一致，本库保留原件及代码，尚未针对具体 FastAPI／Starlette 版本验证。实施时列出业务实际使用的来源、方法和请求头，并核对安装依赖的行为，不把该示例视为已经验证的生产配置。

原文把带 `Origin` 与 `Access-Control-Request-Method` 的 `OPTIONS` 作为预检处理；实际请求仍会经过应用。浏览器未允许脚本读取响应，不证明服务端没有处理或改变状态。Cookie 接口的 CSRF 控制、接口身份认证和对象授权仍要各自检查。机制全文可继续读已有的 [OWASP CORS 速查](../../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/CORS_Security_Cheat_Sheet.md)与[常规 Web 漏洞入口](../../常见漏洞与变体/README.md)。

## 响应模型：输出字段、路由分支与接口文档一起审查

将输入、数据库内部对象和对外输出分开建模。输出模型不声明密码、摘要、内部权限标记等不应返回的字段；身份和对象权限检查决定读者能否取得这条记录，输出模型决定选中的记录如何序列化，两项都需要成立。

`response_model` 接收类型而非运行后的实例。它与函数返回类型同时存在时优先；`response_model=None` 则关闭该路由的响应模型。直接返回 `Response` 或其子类的路径应单独审查内容和头部，不能仅因同一路由附近存在模型就假定全部返回分支已过滤。

`response_model_exclude_unset` 区分“调用方未设置”与“显式设置为默认值”；后者仍可能被输出。`response_model_exclude_none`、`exclude_defaults` 和字段允许／排除集合也有各自语义，不是敏感字段识别器。原文另指出：用 `response_model_include`／`exclude` 临时裁剪时，OpenAPI 仍描述完整模型；需要稳定公开契约时优先使用独立输出模型。

本批保留的两张 Swagger UI 原图分别展示输入／输出 Schema 与请求／响应字段差异。它们是上游截图，不是本机调用证据。既有 [FastAPI 错误响应说明](../FastAPI：覆盖请求验证错误时不回传原始输入.md)继续复用，不计新增正文。

## 代理：信任地址、转发字段和路径前缀分开配置

FastAPI 代理章使用 `--forwarded-allow-ips="*"` 演示信任所有连接来源，前提是应用仅接受可信代理连接。实际部署应限定可信接入地址，并由代理覆盖来自外部的不可信转发头；保留后端直连通道会改变这个前提。原文同时讨论转发头信任和 `--proxy-headers` 开关，不能把任一参数当成另一项配置已经正确的证据；具体识别哪些头取决于实际服务器与版本。

`root_path` 与代理的前缀剥离配套，用于生成公开路径和 OpenAPI 服务器地址。原章说明 `FastAPI()` 的 `root_path` 参数在其所述版本中已弃用，并提到 **0.145.0 及更早版本**的旧写法，改用服务器 `--root-path`。这是取得时网页的版本说明，不能外推到所有历史安装；上线前以实际 FastAPI CLI、服务器和依赖版本核对。示意 JSON 含注释和省略部分，不能直接当作严格 JSON 配置文件。

OpenAPI `servers` 若包含测试与生产环境，文档 UI 会向选中的服务器发请求。三个代理章原图展示：后端直连时 schema 加载失败、代理前缀正确时正常加载、额外服务器选择。两份代理时序／拓扑图以原始 Mermaid 定义保留，未借网页脚本生成图片或执行部署。

## aiohttp：流消耗、目录边界与取消时序

- **代理字段。** aiohttp 原章默认不采信 `Forwarded`／`X-Forwarded-*`，原因是客户端也能提交这些头。应用须结合实际代理配置，用受控中间件修改 `scheme`、`host`、`remote` 等字段；原文提到的第三方辅助库未在本批安装或验收。
- **静态文件。** 原章指出 `follow_symlinks=True` 允许跟随指向静态根目录之外的符号链接，属于显式扩大目录边界；仅跟随根目录内部链接不需要开启它。原件中的开启示例与紧邻警告一并保留。
- **请求体。** 高层 `read()`、`text()`、`json()`、`post()` 有内部缓存，而直接读 `request.content` 不具备同样的缓存语义。日志中间件先读流再交给下游时，要记录实际读取方式；缓存某次读取也不代表可以不受限地记录敏感请求体。
- **断开与写入。** 开启 `handler_cancellation` 后，客户端断开可能在 `await`／`async with` 处取消处理任务。原章的 Redis、PostgreSQL 示例展示分段保护仍可能只完成一部分；将相关写入放进同一受保护协程有助于安排取消边界，但不自动提供跨数据库事务或持久化保证。
- **清理与错误。** `cleanup_ctx` 将初始化和清理配对；后台任务仍需跟踪、等待和处理异常。自定义错误页和调试工具各有独立小节，不能将开发工具示例直接视为生产配置。

## 归档与出处

四章最终独立核验 **2,514 项断言通过**，确认 **81 个标题、423 个 HTML 段落、97 个 pre 代码／命令／输出／图定义块**。其中95块文本严格一致，两个Mermaid块仅补闭合围栏所需的末尾换行；三个AI skill安装提示不计为安全示例。5张PNG的摘要、字节与完整解码通过；101个显式锚点和正文108个本地引用有效，正文表格0、明确隐藏节点0。折叠说明已静态展开；不声称复现网页交互或外部样式。已收章间链接本地化，未收章节保留绝对出处。

- FastAPI 官方：[CORS](https://fastapi.tiangolo.com/tutorial/cors/)、[Response Model](https://fastapi.tiangolo.com/tutorial/response-model/)、[Behind a Proxy](https://fastapi.tiangolo.com/advanced/behind-a-proxy/)。页面未给固定源码提交或可适用于全章的补丁版；采用取得时网页快照。既有 [FastAPI MIT 许可原件](../../../参考资料/引用原文/许可依据/FastAPI项目许可/来源说明.md)复用，未重新请求；不将其自动扩认为页面中所有第三方元素的许可。
- aiohttp 官方：[Web Server Advanced](https://docs.aiohttp.org/en/stable/web_advanced.html)。页面标题标 **aiohttp 3.14.5**，`stable` 地址可变，不当作本机版本；该文档完整再分发许可未独立核实，全文仅本地。
- 取得时间：2026-12-21 UTC，各篇精确时间、HTTP 信息、原件及派生稿 SHA-256 均保存在本机来源说明中。未运行上游命令、安装提示、服务、数据库写入或网络实验。
- Starlette 三个候选在地址／DNS 校验阶段被拒绝，正文实收 0，不推断为 WAF、登录或限流；未换入口重取。FastAPI 查询参数、错误处理、OWASP 速查等既有全文只作复用。
- 本页中文说明由本项目补写，MIT；第三方原文及图件保留各自许可。本批完整 HTML、转换稿和图件保持本地，公开导读不替代原文。
