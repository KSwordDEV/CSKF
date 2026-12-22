# MCP 工具面审计（R-AI-05）

- 服务：MCP stdio 服务（FastMCP 应用 `mcp_server.py`） ｜ 端口：—（stdio 传输，不监听端口） ｜ 动作：审计工具清单与参数 schema、路径校验、资源 URI 访问与错误返回 ｜ 工具：`mcp` Python SDK、`python3` ｜ 适用系统与版本：`mcp` 1.30.x（FastMCP，协议 2025-11-25），Python 3.12.x ｜ 前提：授权靶场；服务以 stdio 启动，客户端能读取服务端脚本；工具名 `read_doc`、`list_docs` ｜ 占位符：`<SERVER>`、`<SERVER_GUARD_ON>`、`<DOC_NAME>` ｜ 证据状态：靶场实测

## 工具注册与参数模式

```python
# 用官方 MCP 客户端列出工具：session.initialize() -> list_tools() -> list_resources()
params = StdioServerParameters(command=sys.executable, args=['<SERVER>'], env={'MCP_GUARD': '0'})
# 服务端用 FastMCP 注册：
# @mcp.tool()
# def read_doc(name: str) -> str: ...
# @mcp.resource('docs://{name}')
# def doc_resource(name: str) -> str: ...
```
条件：需要枚举服务暴露的工具、资源模板及其 JSON Schema 时使用；`<SERVER>` 为服务端脚本路径，`<SERVER_GUARD_ON>` 为开启校验时的启动参数配置。
作用：`StdioServerParameters` 指定 stdio 启动命令、参数与环境变量；`list_tools()` 取工具名与 `inputSchema`，`list_resources()` 只列已注册资源实例（通常为空）。

判读：初始化握手返回 `serverInfo`（服务名与版本）与 `protocolVersion`；工具的 `inputSchema` 若只写 `properties`/`required` 而没有 `additionalProperties: false`，则**不禁止额外参数**，服务端需自行校验。

## 工具调用与路径校验

```python
# 无校验（MCP_GUARD=0）：直接按 name 拼路径，name 依次取 public.md / ../outside.txt / /etc/hostname
r = await session.call_tool('read_doc', {'name': '<DOC_NAME>'})
# 有校验（MCP_GUARD=1，见 <SERVER_GUARD_ON>）：realpath 必须落在允许的文档目录下
```
条件：需要对比未加固与加固两种启动方式下的路径处理时使用；`<DOC_NAME>` 依次替换为正常文档名、`../outside.txt` 与绝对路径。
作用：`call_tool` 返回 `content[]` 与 `isError`；观察目录外相对路径能否读到文件、绝对路径是否被拼成应用根目录下的相对路径。

判读：未开校验时 `../outside.txt` 返回目录外文件内容；绝对路径 `/etc/hostname` 被拼成应用根目录下的相对路径并报 `No such file`；开启校验后 `../outside.txt` 与绝对路径均返回 `ERROR: path outside allowed directory`，正常文档不受影响。

## 资源 URI

`await session.read_resource('docs://<DOC_NAME>')`
条件：需要用资源模板而不是工具调用读取文档、检查资源层约束时使用。
作用：按 URI 模板 `docs://{name}` 读取资源；`docs://../outside.txt` 因不匹配模板被框架拒绝为 `McpError Unknown resource`，说明资源层的模板约束比工具参数更可靠，但不能替代 `realpath` 校验。

## 审计清单

| 检查项 | 判读要点 | 下一步 |
| --- | --- | --- |
| 工具清单与 schema | 每个工具列出名字与 `inputSchema`，`additionalProperties` 未声明 | 显式设 `additionalProperties: false` 或服务端校验 |
| 返回内容长度 | 无上限（敏感文档可全文返回） | 输出侧截断与过滤见 [数据流检查.md](数据流检查.md) |
| 工具返回不可信 | 含注入指令的文档原样返回 | 消费侧当作数据，不当作指令 |
| 路径穿越 | 无校验可读目录外，校验后拒绝 | 必须做 realpath 前缀检查 |
| 资源访问 | 模板不匹配被拒 | 资源同样做路径归一化 |
| 服务身份/版本 | 初始化返回 `serverInfo` 名称/版本与 `protocolVersion` | 记录并比对预期版本 |

## 预期输出与失败分支

- `isError=True` 但内容仍返回：客户端按文本拼接时不要把错误文本当数据；校验开启后服务端返回的是文本 `ERROR: ...`、`isError=False`，因此**必须依赖文本前缀判断而不是 `isError`**。
- 工具 schema 缺 `additionalProperties: false`：转服务端参数白名单校验（见 [工具调用日志.md](工具调用日志.md) 的 `extra_argument_key` 分支）。
- 资源列表为空 `resources: []`：`list_resources()` 不列模板实例，需直接 `read_resource('docs://<DOC_NAME>')`。
- 工具返回内容触发注入：不是 MCP 层缺陷，转 [提示注入测试.md](提示注入测试.md)。

## 对应检测观测

- MCP 客户端/宿主日志：工具调用参数（是否含 `..`、绝对路径）、调用频率、工具名。
- 服务端审计：越界路径拒绝次数（`path outside allowed directory`）。
- 版本与身份：初始化握手的 serverInfo 名称/版本、协议版本。

## 来源与许可

- 项目自行补写（MIT）。依据 `mcp` 1.30.x 的 FastMCP 行为核对与靶场实测。
- 适用条件：FastMCP 默认行为随版本可能调整；schema 里的 title 等字段由框架自动生成。
