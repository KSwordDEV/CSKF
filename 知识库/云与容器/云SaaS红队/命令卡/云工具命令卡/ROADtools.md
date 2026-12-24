# ROADtools 令牌认证与 Entra ID 查询（R-CLD2-07）

- 服务：Microsoft Entra ID、Microsoft Graph ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：解析令牌、设备码/令牌文件认证、查询 Graph 与采集 ROADrecon 数据库 ｜ 工具：`roadtx`、`roadrecon` ｜ 适用系统与版本：Python 3.x；ROADtools（核对帮助输出：`roadtx`、`roadrecon`） ｜ 前提：目标租户已授权；令牌或凭据仅用于授权测试；Graph 查询遵循最小权限 ｜ 占位符：`<TOKEN_FILE>`、`<CLIENT_ID>`、`<TENANT_ID>`、`<RESOURCE>`、`<OUTPUT_DB>`、`<GRAPH_URL>`、`<DISPLAY_NAME>` ｜ 证据状态：文档核对

## 令牌解析与设备码认证

`roadtx describe -f <TOKEN_FILE>`
条件：已有 `.roadtools_auth` 或保存的令牌文件，需要确认令牌类型、租户、主体、受众与 scope 时使用。
作用：读取令牌文件并解码 JWT/描述令牌元数据；本地不访问 Graph，已验证可显示 `tid`、`oid`、`appid`、`azp`、`upn`、`scp` 等声明。
`roadrecon auth --device-code -c <CLIENT_ID> -t <TENANT_ID> -f <TOKEN_FILE>`
条件：没有现成刷新令牌，需要通过设备码流程获取授权令牌时使用；`<CLIENT_ID>` 应为租户允许的公共客户端应用。
作用：`--device-code` 启动设备码认证，`-c` 指定客户端 ID，`-t` 指定租户，`-f` 把令牌保存到文件。
`roadtx gettokens --device-code -c <CLIENT_ID> -t <TENANT_ID> -r <RESOURCE> -f <TOKEN_FILE>`
条件：需要为指定资源（如 `https://graph.microsoft.com` 或 `https://graph.windows.net`）获取并保存令牌时使用。
作用：`gettokens` 使用设备码流程请求目标资源令牌；`-r` 覆盖默认资源，`-f` 写入令牌文件。

## 令牌文件与 Graph 查询

`roadtx gettokens --refresh-token file -c <CLIENT_ID> -t <TENANT_ID> -r <RESOURCE> -f <TOKEN_FILE>`
条件：已有 `.roadtools_auth` 刷新令牌，需要换取目标资源访问令牌时使用；`file` 表示从默认令牌文件读取刷新令牌。
作用：用已有刷新令牌换取指定资源令牌并更新 `<TOKEN_FILE>`，避免重复设备码交互。
`roadtx graphrequest -f <TOKEN_FILE> 'https://graph.microsoft.com/v1.0/users?$top=5'`
条件：需要直接查询 Microsoft Graph 并已有包含 Graph 访问令牌的文件时使用；URL 必须写完整 `https://`，否则工具会按源码逻辑自动拼接 `https://graph.microsoft.com` 前缀，无法指向自定义端点。
作用：`-f` 读取令牌文件，向给定 Graph URL 发送 GET 请求并打印 JSON 响应。
`roadtx graphrequest -f <TOKEN_FILE> -m POST -d '{"displayName":"<DISPLAY_NAME>"}' 'https://graph.microsoft.com/v1.0/groups'`
条件：已授权进行 Graph 写操作或需要验证指定对象的 API 行为时使用；写操作应仅在授权范围并确认清理方案后执行。
作用：`-m` 指定 HTTP 方法，`-d` 传入 JSON 数据，向指定 Graph 集合发送请求；成功返回新对象或操作结果。

## ROADrecon 数据采集

`roadrecon gather -d <OUTPUT_DB> -f <TOKEN_FILE> --skip-azure`
条件：需要把 Entra ID 目录对象采集到本地 SQLite 数据库，暂时跳过耗时的 Azure PIM 采集时使用。
作用：`-d` 指定 ROADrecon 数据库文件，`-f` 读取 roadrecon auth 保存的令牌，`--skip-azure` 跳过 Azure PIM 收集。
`roadrecon gather -d <OUTPUT_DB> -f <TOKEN_FILE> --autotoken`
条件：令牌文件包含刷新令牌，需要自动刷新 Graph 访问令牌以完成长时间采集时使用。
作用：`--autotoken` 在采集过程中自动使用刷新令牌申请所需 API 访问令牌。
`roadrecon gather -d <OUTPUT_DB> -f <TOKEN_FILE> --skip-first-phase`
条件：已有第一阶段采集结果，只需补采后续目录对象时使用。
作用：`--skip-first-phase` 跳过已完成的初始采集阶段，减少重复 API 调用。

## 预期输出与失败分支

- `roadtx describe -f <TOKEN_FILE>`：输出令牌结构/声明摘要，包含 `aud`、`tid`、`oid`、`appid`、`azp`、`upn`、`scp` 等（以令牌实际声明为准）；令牌文件不存在或格式错误时返回解析异常。
- 设备码认证：输出验证 URL 与用户代码；未完成交互、客户端无相应权限或租户禁用设备码时返回相应的认证错误（如 `AADSTS*`）。
- `roadtx graphrequest`：成功输出 Graph JSON（如 `value` 数组）；令牌过期或权限不足返回 401/403；URL 写成不含 `https://` 的路径时，工具会按源码逻辑以 `https://graph.microsoft.com` 为基地址，因此连接自定义模拟端点会失败。
- `roadrecon gather`：成功生成本地 SQLite 数据库；`--skip-azure` 跳过 PIM 集合；令牌无 Graph 权限、租户限制或网络中断时出现 API 错误并可能留下不完整数据库。
- 本地隔离验证只对 `roadtx describe` 的解码与各工具 `--help` 完成核对；对 `http://` 模拟端点的 Graph 查询未跑通（工具要求完整 Graph URL），因此整卡标为文档核对。

## 对应检测观测

- Entra ID 登录日志中的设备码登录、交互式认证、应用授权以及 ROADtools/ROADrecon User-Agent 或客户端 ID 对应的访问记录。
- Microsoft Graph 目录读取的集中调用：用户、组、目录角色、应用、服务主体、设备、角色分配等，尤其来自新设备或异常 IP 的批量查询。
- 与 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md) 中的设备码钓鱼、令牌重放与 Graph 枚举条目对照；本地数据库是本地产物，不作为目标侧日志。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 `roadtx gettokens --help`、`roadrecon auth --help`、`roadrecon gather --help` 与 `roadtx describe` 本地令牌解码结果整理；Graph 采集与查询步骤按 ROADtools 文档核对，未在真实租户运行；ROADtools 上游许可以 Dirk-jan Mollema 仓库为准。
