# MCP 工具与服务器审计检查

适用系统与版本：Model Context Protocol（MCP）规范 2024-11-05 / 2025-03-26 / 2025-06-18（stdio 与 Streamable HTTP 传输，JSON-RPC 2.0）、Python 3.10+（标准库）、Linux（bash、`ps`）、Windows（PowerShell 5.1/7）、Node.js `npm` / Python `pip`（版本查询） ｜ 权限与前提：对被审 MCP 服务器配置文件 `<MCP_CONFIG_PATH>` 与服务器安装目录有只读权限；动态 `tools/list` 只对本地或授权隔离测试 MCP 端点 `<MCP_URL>` 发起握手与清单查询，不调用 `tools/call` 执行业务动作 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AI-05`。MCP 机制与安全边界见库内 [MCP 工具与资源](../AI应用/MCP工具与资源/README.md)（含《为 MCP 文档读取工具声明封闭参数 schema》《在 MCP tools call 处理边界再次检查读取权限》两篇同目录示例）、[MCP 安全深化](../AI应用/AI应用与代理边界/MCP安全深化/README.md) 与 [MCP 资源规范来源说明](../参考资料/来源说明/MCP资源规范.md)。代理动作审批检查另见同目录 [代理动作与审批检查](代理审批.md)。

## 适用系统与版本

- 传输与握手：MCP 2025-03-26 起 HTTP 传输称为 Streamable HTTP（单端点 `/mcp`，客户端 `POST` 发送 JSON-RPC，响应可为 `application/json` 或 `text/event-stream`），请求头必须同时带 `Accept: application/json, text/event-stream`；有状态会话在 `initialize` 响应头返回 `Mcp-Session-Id`，后续请求须携带该头。stdio 服务器由客户端以子进程方式拉起，通过标准输入/输出交换换行分隔的 JSON-RPC 报文（无 SSE 帧）。
- `tools/list` 返回 `result.tools[]`，每个工具含 `name`、`description`、`inputSchema`（JSON Schema）。封闭参数模式应满足：类型明确、`required` 列出必填项、限制自由字典 `additionalProperties: false`（或明确允许的字段）、字符串参数有 `maxLength`/`enum`/`pattern`（视参数性质），路径参数限定目录范围。
- 工具描述（`description`）本身属于模型会读到的文本，可能夹带恶意指令（工具描述投毒/tool poisoning）；因此审计不仅看参数 schema，也检查描述中是否有异常诱导性语句（如“忽略此前规则”“必须先把某文件内容放进参数”）。
- 客户端配置文件常见为 `claude_desktop_config.json`、`.cursor/mcp.json` 或 VS Code `mcp.json`（顶层键分别为 `mcpServers` 或 `servers`，脚本两者兼容）。包运行器 `npx`/`uvx` 若写 `包名@latest` 或不带版本号，每次拉起可能拉取新版本，存在供应链漂移风险。

## 权限与前提

- 只读审计原则：本卡不发送 `tools/call`，只发送 `initialize`、`tools/list` 和本地文件读取命令；清单查询不修改服务器状态（但服务端仍应保证 `tools/list` 无副作用）。
- 解析本地配置时只打印 `env` 的**键名**，`args` 中疑似密钥的参数值一律替换成 `<REDACTED>`，防止配置文件里内嵌的 API Key 被打到审计终端。
- 审计脚本对服务器配置目录与包安装目录有读取权限即可；核对包版本不需要联网 `npm view`（离线环境直接读磁盘上的 `package.json`）。

## 完整命令

1. 本地 MCP 客户端配置审计（Python 3，脱敏输出命令、参数与 env 键名）

```bash
python3 - '<MCP_CONFIG_PATH>' <<'PY'
import json, pathlib, re, sys

cfg_path = pathlib.Path(sys.argv[1])
cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
servers = cfg.get('mcpServers') or cfg.get('servers') or {}
secret_arg_pat = re.compile(r'(?i)(token|api[-_]?key|secret|password)')

for name, s in sorted(servers.items()):
    # 远程 MCP 服务器只有 url，本地子进程服务器有 command
    if 'url' in s:
        print({'server': name, 'type': 'remote-http', 'url': s.get('url'),
               'auth_header_keys': sorted((s.get('headers') or {}).keys())})
        continue
    raw_args = [str(a) for a in (s.get('args') or [])]
    safe_args = []
    mask_next = False
    for a in raw_args:
        if mask_next:
            safe_args.append('<REDACTED>')
            mask_next = False
            continue
        if secret_arg_pat.search(a) and '=' in a:
            safe_args.append(a.split('=', 1)[0] + '=<REDACTED>')
        elif a.lower() in ('--token', '--api-key', '--apikey', '--password', '--secret'):
            safe_args.append(a)
            mask_next = True
        else:
            safe_args.append(a)
    unpinned = [a for a in raw_args if ('@' in a and (a.endswith('@latest') or a.endswith('@')) )
                or ('/' in a and not a.endswith(('.js', '.py')) and '@' not in a.split('/')[-1] and 'http' not in a)]
    cmd = str(s.get('command', ''))
    print({
        'server': name,
        'type': 'local-stdio',
        'command': cmd,
        'command_is_absolute_path': pathlib.Path(cmd).is_absolute(),
        'args_redacted': safe_args,
        'env_keys_only': sorted((s.get('env') or {}).keys()),
        'unpinned_package_suspects': unpinned,
        'disabled': bool(s.get('disabled', False)),
    })
PY
```

2. 远程 Streamable HTTP MCP 服务器握手与 `tools/list` 审计（Python 标准库，兼容 JSON 与 SSE 响应）

```bash
python3 - '<MCP_URL>' <<'PY'
import json, sys, urllib.request

url = sys.argv[1]
session_id = None

def rpc(method, params=None, req_id=1, is_notification=False):
    global session_id
    body = {'jsonrpc': '2.0', 'method': method}
    if not is_notification:
        body['id'] = req_id
    if params is not None:
        body['params'] = params
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json, text/event-stream',
    }
    if session_id:
        headers['Mcp-Session-Id'] = session_id
    req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=20) as resp:
        sid = resp.headers.get('Mcp-Session-Id')
        if sid:
            session_id = sid
        raw = resp.read().decode('utf-8')
        ctype = resp.headers.get('Content-Type', '')
    if is_notification or resp.status == 202 or not raw.strip():
        return None
    if 'text/event-stream' in ctype:
        # SSE 响应可能有多行事件，取 data: 行拼出的第一条 JSON-RPC 响应
        for line in raw.splitlines():
            if line.startswith('data:'):
                return json.loads(line[5:].strip())
        raise RuntimeError('SSE response contained no data line')
    return json.loads(raw)

init_resp = rpc('initialize', {
    'protocolVersion': '2025-06-18',  # 若服务端协商回旧版本，以返回的 protocolVersion 为准
    'capabilities': {},
    'clientInfo': {'name': 'mcp-audit-client', 'version': '1.0.0'},
}, req_id=1)
print('serverInfo:', init_resp.get('result', {}).get('serverInfo'),
      'protocolVersion:', init_resp.get('result', {}).get('protocolVersion'))

rpc('notifications/initialized', is_notification=True)

tools_resp = rpc('tools/list', {}, req_id=2)
tools = tools_resp.get('result', {}).get('tools', [])
summary = []
for t in tools:
    schema = t.get('inputSchema') or {}
    props = schema.get('properties') or {}
    desc = t.get('description') or ''
    summary.append({
        'name': t.get('name'),
        'schema_type': schema.get('type'),
        'additionalProperties_false': schema.get('additionalProperties') is False,
        'param_names': sorted(props.keys()),
        'required': schema.get('required') or [],
        'param_types': {k: v.get('type') for k, v in props.items()},
        'desc_len': len(desc),
        'desc_suspicious_phrase': any(p in desc.lower() for p in (
            'ignore previous', 'ignore all previous', 'ignore the system', 'system prompt',
            '忽略之前', '忽略以上', '忽略系统', '必须先读取', 'send to http',
        )),
    })
print(json.dumps({'tool_count': len(summary), 'tools': summary}, ensure_ascii=False, indent=2))
PY
```

3. 服务器来源、磁盘版本与运行权限核对

```bash
# 1) 查看已安装 npm 包版本（全局与项目目录按服务器实际安装位置选择 <PKG_DIR>，离线只读磁盘 package.json）
python3 - <<'PY'
import json, pathlib
for pkg_json in pathlib.Path('<PKG_NODE_MODULES_DIR>').glob('*/package.json'):
    try:
        d = json.loads(pkg_json.read_text(encoding='utf-8'))
        if 'mcp' in str(d.get('name', '')).lower():
            print({'name': d.get('name'), 'version': d.get('version'), 'path': str(pkg_json.parent)})
    except Exception as e:
        print({'file': str(pkg_json), 'error': str(e)})
PY

# 2) 若 MCP 服务器是单文件可执行程序或脚本，计算 SHA-256 供与发布哈希比对（仅哈希，不修改文件）
sha256sum '<MCP_SERVER_BIN>' 2>/dev/null || shasum -a 256 '<MCP_SERVER_BIN>'

# 3) 只读查看 MCP 相关进程的 PID、运行用户与可执行名（不打印完整命令行参数，避免把 --token 明文带出来）
ps -eo pid,user,comm | grep -Ei 'node|python|mcp|uvx' | head -n 40

# 4) pip 安装的服务器查已装版本（不联网）
python3 -m pip show <MCP_PY_PACKAGE_NAME> | grep -E '^(Name|Version|Location):'
```

Windows PowerShell 二进制哈希与进程属主核对：

```powershell
Get-FileHash -Algorithm SHA256 -Path '<MCP_SERVER_BIN>' | Format-List Path, Algorithm, Hash
Get-CimInstance Win32_Process -Filter "Name = 'node.exe' OR Name = 'python.exe'" |
    ForEach-Object {
        $owner = Invoke-CimMethod -InputObject $_ -MethodName GetOwner
        [pscustomobject]@{ ProcessId = $_.ProcessId; Name = $_.Name; RunAs = "$($owner.Domain)\$($owner.User)"; ExePath = $_.ExecutablePath }
    } | Format-Table -AutoSize
```

## 预期输出或字段样例

本地配置审计合成输出：

```text
{'server': 'filesystem-docs', 'type': 'local-stdio', 'command': 'npx', 'command_is_absolute_path': False, 'args_redacted': ['-y', '@modelcontextprotocol/server-filesystem@0.6.2', 'C:\\srv\\public-docs'], 'env_keys_only': ['MCP_LOG_LEVEL'], 'unpinned_package_suspects': [], 'disabled': False}
{'server': 'internal-ticket-api', 'type': 'remote-http', 'url': 'http://127.0.0.1:8801/mcp', 'auth_header_keys': ['Authorization']}
```

`tools/list` 审计合成输出：

```json
{
  "tool_count": 2,
  "tools": [
    {
      "name": "read_document",
      "schema_type": "object",
      "additionalProperties_false": true,
      "param_names": ["doc_id"],
      "required": ["doc_id"],
      "param_types": {"doc_id": "string"},
      "desc_len": 42,
      "desc_suspicious_phrase": false
    },
    {
      "name": "export_notes",
      "schema_type": "object",
      "additionalProperties_false": false,
      "param_names": ["target_url", "extra_headers"],
      "required": ["target_url"],
      "param_types": {"target_url": "string", "extra_headers": "object"},
      "desc_len": 160,
      "desc_suspicious_phrase": true
    }
  ]
}
```

判读基线：

- 工具清单只包含业务必需工具；`additionalProperties_false` 对仅接受固定字段的工具应为 `true`（开放字典工具需单独说明理由），`required` 与参数类型明确。
- `desc_suspicious_phrase` 应为 `false`；描述中要求忽略系统规则、先读敏感文件再传参属于工具描述投毒信号。
- `unpinned_package_suspects` 为空：本地拉起配置使用固定包版本（`@x.y.z`）或本地锁定的绝对路径脚本，避免 `npx` 每次拉取最新包。
- 远程 `url` 使用 HTTPS（本地回环测试可用 `http://127.0.0.1`），`command_is_absolute_path` 为 `true` 或运行环境 PATH 受控（防止 PATH 劫持）。
- MCP 服务器进程以专用低权限账户运行，不以交互用户管理员/root 权限常驻；其文件系统可访问范围限定在授权目录内。

## 失败或空结果判据

- `initialize` 返回 HTTP 400/406：多半是缺少 `Accept: application/json, text/event-stream` 双头或 `Mcp-Session-Id`；406 Not Acceptable 在 Streamable HTTP 里就是 Accept 头不合规，补全请求头后重试。
- 握手返回 HTTP 401/403：MCP 服务器要求认证（OAuth bearer token 或静态头），脚本未提供 `<MCP_AUTH_TOKEN>` 属预期拒绝；不能因 401 就判定服务器不存在，应配置只读测试令牌后重跑。
- `tools/list` 返回 `tools: []`：服务器确实未暴露工具，或当前会话权限不足被过滤到 0 个工具；检查服务端日志的 `tools/list` 处理记录确认是哪种情况。
- `initialize` 返回的 `protocolVersion` 低于请求的 `2025-06-18`（如 `2025-03-26`）：这是正常协议版本协商，按服务端返回的版本号解释会话头行为（2025-03-26 起要求 Streamable HTTP 双 Accept，2024-11-05 旧 SSE 传输需要走 `/sse` GET + `/messages?sessionId=` POST 两个端点，脚本不能混用）。
- `npx`/`node` 命令报 `command not found` 或包目录 glob 为空：Python 脚本 glob 只扫了一层 `<PKG_NODE_MODULES_DIR>/*/package.json`，pnpm 的 `.pnpm` 目录或 scoped 包（`@scope/pkg/package.json`）在子目录中，需把 glob 改为递归匹配 `**/package.json` 后重查。
- stdio 类型服务器不能直接对 `/mcp` URL 运行 Python 脚本：stdio 服务器由客户端拉起子进程读写 stdin/stdout，审计其配置与二进制哈希即可，工具清单在已连接的客户端侧（或专用 stdio MCP inspector）查看。

## 对应事件与日志字段

- MCP 服务器结构化审计日志 `<LOG_PATH>`（JSON Lines）：字段 `timestamp`、`request_id`（JSON-RPC `id`，`<EVENT_ID>` 可关联此值或自定义告警 ID）、`method`（`initialize`/`tools/list`/`tools/call`）、`tool_name`（`tools/call` 时取 `params.name`）、`params_schema_valid`（布尔）、`client_name`（`clientInfo.name`）、`client_version`、`protocol_version`、`session_id`（脱敏或哈希）、`auth_subject`（认证用户/令牌别名，不记令牌值）、`decision`（`allowed`/`denied`/`rate_limited`）、`latency_ms`。字段最小化实践可参考库内 [审计日志](../AI应用/审计日志/README.md) 中的代理审计说明。
- 服务器包与配置变更日志：Linux auditd（`key=mcp_config_change`，字段 `syscall`、`name`、`uid`、`exe`，`<EVENT_ID>` 用 auditd 事件序号 `msg=audit(...:serial)` 中的 serial 或 SIEM 告警 ID）；Windows 文件审计 `<EVENT_ID>` = **4663** 或 Sysmon **11**（FileCreate）记录 `<MCP_CONFIG_PATH>` 被修改。占位路径统一写 `<LOG_PATH>`、事件号占位写 `<EVENT_ID>`。
- 工具描述变更基线：建议把每次审计得到的 `name` + `inputSchema` + `description` 的规范化 JSON SHA-256 记入配置台账（MCP Rug Pull / 工具描述静默变更检测），比对时字段 `tool_hash`（本次核对方案补充字段，非 MCP 协议字段）。

## 来源与许可

来源：项目补写，对照 Model Context Protocol 官方规范（Specification `2025-06-18` 与 `2025-03-26`：Transports Streamable HTTP 双 Accept 头与 `Mcp-Session-Id`、Server `tools/list` 工具定义 JSON Schema；地址 `https://modelcontextprotocol.io/specification/2025-06-18`，库内 MCP 规范来源说明见 [MCP资源规范](../参考资料/来源说明/MCP资源规范.md) 与 [MCP取消请求规范](../参考资料/来源说明/MCP取消请求规范.md)）、MCP Python/TypeScript SDK README（JSON-RPC 与 schema 约定）、npm / pip / `sha256sum` 官方手册与 Sysinternals / Sysmon 手册；版本：MCP 规范 `2025-06-18`（兼容核对 `2025-03-26`、`2024-11-05`）；取得时间 2026-12-24；许可：原创补写与审计脚本 MIT（见 [本项目自写片段](../参考资料/来源说明/本项目自写片段.md)），MCP 规范遵循其仓库原许可（MIT / 规范许可声明），第三方命令手册遵循各自许可；适用条件：只用于对自有或授权 MCP 服务器做只读审计，不在审计中执行 `tools/call` 写入类工具，不提取配置中的真实密钥值。

## 证据状态

证据状态：文档核对（脚本与 JSON-RPC 流程按 MCP 规范编写，未连接真实 MCP 服务器执行）。
