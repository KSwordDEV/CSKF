# Azure IMDS 访问（R-CLD-02）

- 服务：Azure Instance Metadata Service ｜ 端口：80/tcp（`169.254.169.254`） ｜ 动作：验证 Metadata 头要求，读取实例计算属性与托管身份令牌 ｜ 工具：`curl` ｜ 适用系统与版本：Azure VM/VMSS IMDS；curl 8.x（核对 8.22.0，对本地模拟端点） ｜ 前提：位于 Azure 实例或可访问 IMDS 地址的环境；仅对授权资源操作 ｜ 占位符：`<API_VERSION>`、`<RESOURCE_AUDIENCE>` ｜ 证据状态：靶场实测

## 请求头验证与实例信息

`curl -s -i 'http://169.254.169.254/metadata/instance/compute?api-version=<API_VERSION>'`
条件：验证 IMDS 是否要求 `Metadata: true` 请求头时使用；示例取 `2021-02-01`。
作用：`-i` 显示状态行与响应头，访问 `instance/compute` 端点并指定 `api-version` 查询参数。
`curl -s -H 'Metadata: true' 'http://169.254.169.254/metadata/instance/compute?api-version=<API_VERSION>'`
条件：读取 VM 名称、vmId、位置、订阅 ID 等计算属性时使用；示例取 `2021-02-01`。
作用：`-H` 加入必需请求头，响应为 JSON。

## 托管身份令牌

`curl -s -H 'Metadata: true' 'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=<RESOURCE_AUDIENCE>'`
条件：实例启用了系统分配或用户分配托管身份时，用于获取访问 ARM/资源的令牌；`<RESOURCE_AUDIENCE>` 按目标资源做 URL 编码替换（示例为 `https%3A%2F%2Fmanagement.core.windows.net%2F`）。
作用：`-H` 提供 Metadata 头，`resource` 查询参数指定令牌受众，`api-version` 指定令牌接口版本。

## 预期输出与失败分支

- 缺少请求头：HTTP `400`，正文 `Bad request: Metadata header required`。
- compute JSON：含 `"name"`、`"vmId"`、`"location"`、`"subscriptionId"` 等字段。
- token JSON：`{"access_token": "<令牌>", "expires_in": "3599", "token_type": "Bearer"}`。
- 未分配托管身份：`400` 或 `404`（`"Identity not found"` 等）；不在 Azure：连接超时/拒绝。
- 资源受众错误：令牌接口返回 `400`/`401`；按目标资源重新编码 `resource` 参数。

## 对应检测观测

- Azure Activity Log 与 Entra 登录日志中使用托管身份令牌的调用与主体。
- 非预期进程/容器访问 IMDS 与令牌请求，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 令牌被用于权限枚举或横向，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)（跨云身份滥用模式可参照）。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 curl 8.22.0 与 Azure IMDS 模拟端点靶场实测，并对照 Azure IMDS 文档。
