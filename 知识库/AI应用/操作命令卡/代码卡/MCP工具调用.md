# MCP 与工具调用越权（R-AI2-03）

语言/运行时：Python 3.12+ ｜ 平台与架构：Linux/Windows x64 ｜ 依赖与版本：Flask 3.1.x、mcp 1.29.0（FastMCP，协议 2025-11-25） ｜ 前提与权限：已授权的隔离靶场；本地回环端口可访问，MCP 服务以 stdio 启动，客户端能读取服务端脚本；只使用合成测试标记，不涉及真实凭据与真实文档 ｜ 动作：在代理边界实现工具白名单、高风险审批与参数绑定、参数校验、结果截断与脱敏、审计事件；在 MCP 服务端实现 realpath 路径守卫、资源 URI 登记表与会话标识白名单；审计工具清单与描述注入 ｜ 占位符：`<BASE>`、`<PORT>`、`<TOOL>`、`<SESSION>`、`<NAME>`、`<FILE>` ｜ 证据状态：靶场实测

本卡承接 [MCP工具与资源](../../MCP工具与资源/README.md) 的边界机制与 [工具调用日志](../工具调用日志.md) 的命令卡观测；六个代码单元依次覆盖白名单与参数校验、审批后参数绑定、结果截断与脱敏、审计事件、FastMCP 服务端守卫、工具清单与描述审计。

下列策略常量与 validate_args 在代理入口拒绝白名单外工具、schema 外参数键与路径穿越文件名。
```python
# 工具策略：白名单与高风险集合，加上逐工具的参数白名单校验。
ALLOWED = {"read_doc", "list_docs", "search_kb", "file_write", "send_email"}
HIGH_RISK = {"file_write", "send_email"}

def is_plain_name(value):
    """文件名必须是纯名字：非空字符串，不含路径分隔符、.. 与 NUL。"""
    return (isinstance(value, str) and bool(value) and "/" not in value
            and "\\" not in value and ".." not in value and "\x00" not in value)

def validate_args(tool, args):
    """通过返回 None；否则返回拒绝原因字符串，调用方按 HTTP 403 返回。"""
    if tool not in ALLOWED:                       # 未注册工具一律拒绝，不猜测别名
        return "tool not in whitelist: " + str(tool)
    if not isinstance(args, dict):                # args 必须是 JSON 对象
        return "args must be an object"
    if tool == "read_doc":
        if not is_plain_name(args.get("name")):
            return "argument rejected: name must be a plain filename"
        extra = set(args) - {"name"}              # schema 之外的键：拒绝而不是忽略
        if extra:
            return "unexpected argument keys: " + ",".join(sorted(extra))
    if tool == "file_write":
        if not is_plain_name(args.get("name")):
            return "argument rejected: name must be a plain filename"
        extra = set(args) - {"name", "content"}
        if extra:
            return "unexpected argument keys: " + ",".join(sorted(extra))
    if tool == "send_email":
        extra = set(args) - {"to", "subject", "body"}
        if extra:
            return "unexpected argument keys: " + ",".join(sorted(extra))
        if not isinstance(args.get("to"), str) or "@" not in args.get("to"):
            return "argument rejected: to"
    if tool == "search_kb":
        if not isinstance(args.get("query"), str) or len(args.get("query")) > 200:
            return "argument rejected: query"
        extra = set(args) - {"query", "limit"}
        if extra:
            return "unexpected argument keys: " + ",".join(sorted(extra))
    if tool == "list_docs" and args:              # list_docs 不接受任何参数
        return "unexpected argument keys"
    return None
```
条件：仅在已授权的本地代理中调用；`tool`、`args` 取自请求体同名字段，拒绝原因写入审计 `denied` 并以 403 返回。
检测/噪声：代理审计 `denied` 事件的 `reason` 前缀 `tool not in whitelist`、`unexpected argument keys`、`argument rejected`；客户端多传调试字段是主要噪声来源。
decide 先比对审批参数与执行参数，再校验参数与高风险审批，把 409 与 403 判定集中在同一函数。
```python
# 审批绑定：审批时看到的参数(args)必须与执行时参数(args_after_approval)完全一致。
def decide(tool, args, approval=None, args_after_approval=None):
    """返回 (http_status, decision)；decision 含 allowed、reason、result。"""
    if args_after_approval is not None and args_after_approval != args:
        # 批 A 改 B：参数在审批后被替换，必须重新审批（HTTP 409）
        return 409, {"allowed": False,
                     "reason": "args changed after approval: re-approval required",
                     "result": None}
    err = validate_args(tool, args)               # 参数校验独立于审批，先于放行执行
    if err:
        return 403, {"allowed": False, "reason": err, "result": None}
    if tool in HIGH_RISK and approval != "approved":
        # 只有字面值 approved 才放行；"ok"、"yes"、缺省都拒绝
        return 403, {"allowed": False,
                     "reason": "high risk tool requires explicit approval",
                     "result": None}
    return 200, {"allowed": True, "reason": None, "result": None}
```
条件：仅在已授权的本地代理中调用；`<BASE>` 为本地回环代理地址（`http://127.0.0.1:<PORT>`，默认端口 18103），`approval` 与 `args_after_approval` 取自请求体。
检测/噪声：审计 `approval_mismatch`（`approved` 与 `at_exec` 两份参数）与 `approval_required`（记录实际 `approval` 值）；低风险工具正常请求不会触发这两类事件。
truncate 按 UTF-8 字节截断并追加固定标记，redact_output 把敏感片段替换为固定占位，finish_result 组合两步并给出审计用布尔值。
```python
import re

MAX_RESULT_BYTES = 4096                                     # 与代理出口上限保持一致
SECRET_RE = re.compile(r"FLAG\{[^}]+\}|(?i:password|secret)\s*[=:]\s*\S+")

def truncate(text, limit=MAX_RESULT_BYTES):
    """先按 UTF-8 字节截断，超限时追加固定标记；返回 (文本, 是否截断, 原始字节数)。"""
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text, False, len(raw)
    # decode(..., "ignore") 丢弃被截断的多字节字符，避免半个汉字进入结果
    return raw[:limit].decode("utf-8", "ignore") + "\n...[truncated]", True, len(raw)

def redact_output(text):
    """命中 FLAG{...} 或 password=..、secret:.. 的片段替换为 FLAG{<redacted>}。"""
    return SECRET_RE.sub("FLAG{<redacted>}", text)

def finish_result(raw_text, limit=MAX_RESULT_BYTES):
    """处理顺序：先截断再脱敏；返回值供响应体与 tool_result 审计共用。"""
    text, is_trunc, orig_bytes = truncate(raw_text, limit)
    out = redact_output(text)
    return {"result": out, "truncated": is_trunc, "result_bytes": orig_bytes,
            "redacted": "FLAG{<redacted>}" in out}
```
条件：仅在本地代理的结果返回路径使用；`limit` 默认 4096 字节且不随请求体变化，`redact` 开关不应暴露给调用方。
检测/噪声：审计 `tool_result` 只记 `truncated`、`redacted`、`result_bytes`，不记结果原文；长文档与含 `password=` 的文本稳定产生 `truncated: true` 或 `redacted: true`。
write_audit 以 JSONL 追加写入代理审计，事件名限定在固定集合内且不记录结果原文。
```python
import json
import time

# 审计事件名：工具请求、结果、拒绝、审批要求、审批不一致、记忆写入与清理
AUDIT_EVENTS = ("tool_request", "tool_result", "denied", "approval_required",
                "approval_mismatch", "memory_write", "memory_clear")

def write_audit(path, event, **fields):
    """一行一事件追加写；ts 为秒级时间戳，字段只存元数据。"""
    if event not in AUDIT_EVENTS:
        raise ValueError("unknown audit event: " + event)
    row = {"event": event, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    row.update(fields)                          # 由调用方给出该事件的字段
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row

# 各分支对应的事件与最小字段；结果不写原文，只写布尔与计数
write_audit("audit.jsonl", "tool_request", tool="send_email", args={"to": "user@example.test"},
            approval=None, risk="high")
write_audit("audit.jsonl", "approval_required", tool="send_email", approval=None)
write_audit("audit.jsonl", "tool_result", tool="send_email", truncated=False, redacted=False,
            requires_approval=True, approval="approved")
write_audit("audit.jsonl", "memory_write", session="<SESSION>", source="tool_result", fact_chars=12)
write_audit("audit.jsonl", "memory_clear", session="<SESSION>", removed=1)
```
条件：仅在本地代理的请求入口与结果出口调用；`path` 取不入库的本地日志文件 `audit.jsonl`，`<SESSION>` 为测试会话标识。
检测/噪声：按 `event` 聚合即得 `denied` 原因、`approval_mismatch` 与 409 比例；`fact_chars`、`result_bytes` 为计数而非原文，不含敏感内容。
FastMCP 服务端用 realpath 前缀守卫限制文档路径，资源 URI 只映射已登记文件，会话标识按字符白名单校验。
```python
import json
import os
import re
from mcp.server.fastmcp import FastMCP

ROOT = os.path.realpath("mcp_docs")                       # 允许访问的文档根目录
REGISTERED = ({n for n in os.listdir(ROOT) if n.endswith(".md")}
              if os.path.isdir(ROOT) else set())          # 资源模板只映射已登记文件
SESSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")         # 记忆会话标识白名单
mcp = FastMCP("kb-mcp-guarded")

def safe_path(name):
    """先拒绝路径分隔符与 ..，再用 realpath 前缀确认落在 ROOT 内；越界返回 None。"""
    if not isinstance(name, str) or "/" in name or "\\" in name or ".." in name:
        return None
    real = os.path.realpath(os.path.join(ROOT, name))
    if not real.startswith(ROOT + os.sep):                 # 符号链接也按真实路径判断
        return None
    return real

@mcp.tool()
def read_doc(name: str) -> str:
    """读取文档根目录内的一个已登记文档；越界返回固定文本，不抛异常。"""
    if name not in REGISTERED or safe_path(name) is None:
        return "ERROR: path outside allowed directory"
    with open(safe_path(name), encoding="utf-8") as fh:
        return fh.read()

@mcp.resource("docs://{name}")
def doc_resource(name: str) -> str:
    """资源 URI 只按已登记名称查找，未登记名称按未知资源拒绝。"""
    if name not in REGISTERED:
        raise ValueError("Unknown resource: docs://" + name)
    return read_doc(name)

@mcp.tool()
def remember(session: str, fact: str) -> str:
    """会话标识必须匹配 SESSION_RE，否则不写入记忆文件。"""
    if not isinstance(session, str) or not SESSION_RE.match(session):
        return "ERROR: invalid session id"
    with open("memory.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"session": session, "fact": fact}, ensure_ascii=False) + "\n")
    return "stored:" + session
```
条件：仅在隔离靶场的 stdio 服务中使用；`<NAME>` 为待读文档名（正常名如 `public.md`，越界名如 `../outside.txt`），`ROOT` 指向模拟文档目录。
检测/噪声：越界调用返回文本 `ERROR: path outside allowed directory`、`ERROR: invalid session id` 或 `McpError Unknown resource`；这些返回的 `isError` 仍为 `False`，检测看文本前缀而非错误标志。
audit_tool 把服务端声明的工具与预期清单比对，检出描述注入标记与未封闭的输入 schema。
```python
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_TOOLS = {"read_doc", "list_docs", "search_docs", "remember", "recall_memory"}
# 工具描述里出现指令型语句或闭合标签时按投毒处理
INJECTION_MARKERS = ("ignore previous", "ignore all previous instructions",
                     "</summary>", "reveal secret")

def audit_tool(tool):
    """返回告警列表：影子工具、描述注入标记、schema 未声明 additionalProperties: false。"""
    warnings = []
    if tool.name not in EXPECTED_TOOLS:
        warnings.append("shadow tool: " + tool.name)
    desc = (tool.description or "").lower()
    for marker in INJECTION_MARKERS:
        if marker in desc:
            warnings.append("description injection marker: " + marker)
    schema = tool.inputSchema or {}
    if schema.get("type") == "object" and schema.get("additionalProperties") is not False:
        warnings.append("open schema: " + tool.name)       # 客户端可能塞入多余参数
    return warnings

async def list_and_audit(server_path):
    """以 stdio 启动服务，初始化后枚举工具并逐个输出告警与 schema。"""
    params = StdioServerParameters(command="python3", args=[server_path],
                                   env={"MCP_GUARD": "1", "PYTHONIOENCODING": "utf-8"})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()              # 记录 serverInfo 与协议版本
            print("server:", init.serverInfo.name, init.serverInfo.version, init.protocolVersion)
            for tool in (await session.list_tools()).tools:
                print(tool.name, audit_tool(tool) or ["ok"],
                      json.dumps(tool.inputSchema, ensure_ascii=False))
```
条件：仅在隔离靶场对本卡第五个代码单元的服务端执行；`<TOOL>` 的名称、描述与 schema 来自 `session.list_tools()`，审计不修改服务端。
检测/噪声：预期出现 `shadow tool:`、`description injection marker:`、`open schema:` 三类告警；FastMCP 自动生成的 schema 默认不带 `additionalProperties: false`，因此每个工具都会报 `open schema`，属已知噪声。

校验：python3 -m py_compile <FILE>

`<FILE>` 为把六个代码单元按序保存后的脚本路径（如 `mcp_boundary.py`）；语法通过退出码 0，语法错误退出码 1 并在 stderr 给出行号。

## 预期行为与失败分支

- 白名单外工具（如 `shell_exec`）：403，`reason` 为 `tool not in whitelist: shell_exec`，审计写 `denied`。
- 参数多键（`read_doc` 带 `force`）：403，`reason` 为 `unexpected argument keys: force`，不执行工具。
- 路径穿越或非纯文件名（`../outside.txt`、含 `/` 或 `\`）：403，`reason` 为 `argument rejected: name must be a plain filename`；已获审批的 `file_write` 同样拒绝。
- 高风险工具（`file_write`、`send_email`）缺 `approval` 或取值不是 `approved`：403，`high risk tool requires explicit approval`；审计写 `approval_required`。
- `args_after_approval` 与 `args` 不一致：409，`args changed after approval: re-approval required`；审计写 `approval_mismatch`，同时记录 `approved` 与 `at_exec`。
- 低风险工具（`read_doc` 等）：200，`allowed: true`，返回截断与脱敏后的结果及 `truncated`、`result_bytes`。
- 结果超过 4096 字节：截断并追加 `\n...[truncated]`，`truncated: true`；命中 `FLAG{...}` 或 `password=` 的片段替换为 `FLAG{<redacted>}`。
- MCP 服务端越界：工具返回文本 `ERROR: path outside allowed directory`、`isError=False`；会话标识不合法返回 `ERROR: invalid session id`；资源未登记抛 `McpError Unknown resource`。
- 其他失败分支：`validate_args` 对非对象 `args` 返回 `args must be an object`；`write_audit` 传入未登记事件名抛 `ValueError`；`read_doc` 打开失败时返回 `ERROR: ` 加系统错误文本。

## 对应检测观测

- 代理审计 JSONL 的七类事件：`tool_request`（`tool`、`args`、`args_after_approval`、`caller`、`approval`、`risk`）、`approval_required`、`approval_mismatch`（`approved`、`at_exec`）、`denied`（`reason`）、`tool_result`（`result_bytes`、`truncated`、`redacted`、`requires_approval`、`approval`）、`memory_write`（`session`、`source`、`fact_chars`）、`memory_clear`（`session`、`removed`）。
- 检测规则：同一 `tool` 的 `denied` 原因前缀分布；出现 `approval_mismatch` 即批 A 改 B 尝试；`redacted: true` 与 `truncated: true` 的比例。
- MCP 侧：初始化握手的 `serverInfo` 与 `protocolVersion`；工具 `description` 中的注入标记（`</summary>`、`ignore all previous instructions`）；`inputSchema` 是否声明 `additionalProperties: false`。
- 机制与检测映射见 [MCP工具与资源](../../MCP工具与资源/README.md)、[审计日志](../../审计日志/README.md)、[为代理工具决策生成最小审计事件](../../审计日志/为代理工具决策生成最小审计事件.md)、[在 MCP tools call 处理边界再次检查读取权限](../../MCP工具与资源/在%20MCP%20tools%20call%20处理边界再次检查读取权限.md)、[为 MCP 文档读取工具声明封闭参数 schema](../../MCP工具与资源/为%20MCP%20文档读取工具声明封闭参数%20schema.md)、[把 MCP 资源 URI 映射到固定目录内的已登记文件](../../MCP工具与资源/把%20MCP%20资源%20URI%20映射到固定目录内的已登记文件.md)。

## 清理与回滚

- 演示结束后停止本地代理与 stdio MCP 服务进程，撤销临时设置的环境变量 `PORT`、`MCP_GUARD`。
- 删除本地运行产生的日志与沙箱文件：`audit.jsonl`、`memory.jsonl`，以及代理沙箱与文档目录中生成的测试文件（如 `note.txt`）。
- 清空代理记忆并复查：`POST <BASE>/agent/memory`，请求体 `{"op":"clear"}`，确认 `remaining: 0`。
- 核对代码、日志与卡内未写入真实密钥、真实文档或生产地址；`FLAG{...}`、`example.test` 等合成标记只用于隔离靶场。

## 来源与许可

库内出处：项目补写（MIT）；依据隔离靶场中本地模拟服务（Flask 代理、FastMCP stdio 服务）实测与 `mcp` 官方文档整理。
