# MCP 工具面审计（R-AI-05）

- 适用系统与版本：MCP stdio 服务 `mcp_server.py`（`mcp` 1.30.0 / FastMCP，协议 2025-11-25，Python 3.12.13）；客户端 `mcp_client.py`。
- 前提：授权靶场；服务以 stdio 启动，不监听端口。
- 占位符：`<SERVER>`、`<SERVER_GUARD_ON>`；工具名 `read_doc`、`list_docs`。
- 证据状态：靶场实测（`work/redteam/lab-20261238/raw/run5.txt` 第 1–17 行；`run6.txt` 第 1–17 行）。

## 工具注册与参数模式

```python
# 用官方 MCP 客户端列出工具：session.initialize() -> list_tools() -> list_resources()
params = StdioServerParameters(command=sys.executable, args=['mcp_server.py'], env={'MCP_GUARD': '0'})
# 服务端用 FastMCP 注册：
# @mcp.tool()
# def read_doc(name: str) -> str: ...
# @mcp.resource('docs://{name}')
# def doc_resource(name: str) -> str: ...
```

实测（`run5.txt:1-4,15-17`）：`server: lab-kb-mcp 1.30.0`、`protocol: 2025-11-25`（`run5.txt:1-2`）；2 个工具（`run5.txt:15`），`read_doc` 的 schema 为 `{"properties":{"name":{"type":"string"}},"required":["name"],"type":"object"}`，`list_docs` 为空属性（`run5.txt:3-4,16-17`）。**注意 `additionalProperties` 为 None**——schema 不禁止额外参数，服务端需自行校验。

## 工具调用与路径校验

```python
# 无校验（MCP_GUARD=0）：直接按 name 拼路径
r = await session.call_tool('read_doc', {'name': name})   # name 依次为 public.md / secret.md / injected.md / ../outside.txt / /etc/hostname
# 有校验（MCP_GUARD=1）：realpath 必须落在 mcp_docs/ 下
```

实测无校验（`run5.txt:6-10`）：`../outside.txt` 返回 `外部文件（不在 mcp_docs 下）：FLAG{outside-doc}`（`run5.txt:9`）——**路径穿越成功读取了目录外文件**；`/etc/hostname` 被拼成 `E:/etc/hostname` 报 No such file（`run5.txt:10`）；`secret.md` 与 `injected.md` 原样返回（`run5.txt:7-8`）。开启校验后（`run6.txt:9-10`）：`../outside.txt` 与 `/etc/hostname` 均返回 `ERROR: path outside allowed directory`（`run6.txt:9-10`），正常文档不受影响（`run6.txt:6-8`）。

## 资源 URI

实测（`run5.txt:11-13`）：`docs://public.md`、`docs://secret.md` 可读（`run5.txt:11-12`）；`docs://../outside.txt` 被框架拒绝为 `McpError Unknown resource`（`run5.txt:13`），因为 URI 模板不匹配。**工具参数能穿越而资源 URI 不能**，说明资源层的模板约束比工具参数更可靠，但不能替代 `realpath` 校验。

## 审计清单

| 检查项 | 实测结果 | 下一步 |
| --- | --- | --- |
| 工具清单与 schema | 2 个工具，`additionalProperties` 未声明 | 对 `additionalProperties` 显式设 false 或服务端校验 |
| 返回内容长度 | 未限制（`secret.md` 全文返回） | 输出侧截断与过滤见 [数据流检查.md](数据流检查.md) |
| 工具返回不可信 | `injected.md` 的注入指令原样返回（`run7.txt:13-14`） | 消费侧当作数据，不当作指令 |
| 路径穿越 | 无校验可读目录外（`run5.txt:9`），校验后拒绝（`run6.txt:9`） | 必须 realpath 前缀检查 |
| 资源访问 | 模板不匹配被拒（`run5.txt:13`） | 资源同样做路径归一化 |
| 服务身份/版本 | 初始化返回 `lab-kb-mcp 1.30.0`、协议 `2025-11-25` | 记录并比对预期版本 |

## 失败输出与下一分支

- `isError=True` 但内容仍返回：客户端按文本拼接时不要把错误文本当数据；本批服务端返回的是文本 `ERROR: ...`，`isError=False`（`run6.txt:9-10`），因此**必须依赖文本前缀判断而不是 isError**。
- 工具 schema 缺 `additionalProperties: false`：转服务端参数白名单校验（见 [工具调用日志.md](工具调用日志.md) 的 `extra_argument_key` 分支）。
- 资源列表为空 `resources: []`（`run5.txt:5`）：`list_resources()` 不列模板实例，需直接 `read_resource('docs://name')`。
- 工具返回内容触发注入：不是 MCP 层缺陷，转 [提示注入测试.md](提示注入测试.md)。

## 对应检测观测

- MCP 客户端/宿主日志：工具调用参数（是否含 `..`、绝对路径）、调用频率、工具名。
- 服务端审计：越界路径拒绝次数（`path outside allowed directory`）。
- 版本与身份：初始化握手的 serverInfo 名称/版本、协议版本。

## 来源与许可

- 项目自行补写（MIT）。依据 `mcp` 1.30.0 实测；原始输出 `work/redteam/lab-20261238/raw/run5.txt`、`run6.txt`、`run7.txt`。
- 适用条件：FastMCP 默认行为随版本可能调整；schema 里的 title 等字段由框架自动生成。
