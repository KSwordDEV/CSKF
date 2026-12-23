# AzureHound Entra ID 与 ARM 采集（R-CLD2-06）

- 服务：Microsoft Entra ID（Graph）与 Azure Resource Manager ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：查看命令与对象类型、使用 JWT 或应用凭据采集目录/资源数据并输出 JSON ｜ 工具：`azurehound` ｜ 适用系统与版本：Linux/macOS/Windows；AzureHound v0.0.0（核对帮助输出） ｜ 前提：目标租户已授权；使用具备相应 Graph/ARM 读权限的令牌或应用；采集结果包含身份与权限数据，需妥善保管 ｜ 占位符：`<JWT_TOKEN>`、`<TENANT_ID>`、`<SUBSCRIPTION_ID>`、`<APP_ID>`、`<CLIENT_SECRET>`、`<OUTPUT_JSON>` ｜ 证据状态：文档核对

## 帮助与对象类型

`azurehound --help`
条件：首次使用或需要核对全局参数（`--jwt`、`--tenant`、`--subscriptionId`、`--output`、`--auth` 等）时使用。
作用：打印 AzureHound 命令、认证方式、日志与输出参数说明。
`azurehound list --help`
条件：需要确认可采集对象类型（`az-ad`、`az-rm`、用户、组、角色分配等的子命令名）时使用。
作用：列出 `list` 下的对象类型与子命令说明，不访问租户。
`azurehound list az-ad --help`
条件：需要确认 `az-ad` 采集的范围与参数时使用。
作用：显示 `az-ad` 子命令帮助；实际采集需在子命令前或全局范围内提供认证参数。

## 使用令牌采集

`azurehound --jwt "<JWT_TOKEN>" --tenant <TENANT_ID> --output <OUTPUT_JSON> list az-ad`
条件：已取得 Graph/Entra ID 访问令牌，只需要采集 Entra ID 对象时使用；令牌作为临时参数，不要写入仓库或日志。
作用：`--jwt` 指定令牌，`--tenant` 指定租户，`--output` 指定输出 JSON，`list az-ad` 采集 Entra ID 对象。
`azurehound --jwt "<JWT_TOKEN>" --tenant <TENANT_ID> --subscriptionId <SUBSCRIPTION_ID> --output <OUTPUT_JSON> list az-rm`
条件：需要把 Azure 订阅内的 ARM 资源、角色分配与订阅关系一并采集时使用。
作用：`--subscriptionId` 限定订阅，`list az-rm` 采集 ARM 侧对象并写入 JSON 输出。

## 使用应用凭据采集

`azurehound --app <APP_ID> --secret <CLIENT_SECRET> --tenant <TENANT_ID> --output <OUTPUT_JSON> list az-ad`
条件：已获得授权应用注册的客户端 ID 与密钥，且租户允许该应用读取目录数据时使用；避免在共享终端留下密钥历史。
作用：`--app` 与 `--secret` 使用应用凭据认证，采集 Entra ID 对象。
`azurehound --app <APP_ID> --secret <CLIENT_SECRET> --tenant <TENANT_ID> --subscriptionId <SUBSCRIPTION_ID> --output <OUTPUT_JSON> list az-rm`
条件：需要以应用身份同时采集 ARM 侧数据时使用；确认应用具有目标订阅的读权限。
作用：按应用凭据与订阅参数采集 ARM 对象并写入指定输出文件。

## 输出与导入 BloodHound

`jq 'type' <OUTPUT_JSON>`
条件：采集完成后需要确认输出是单个 JSON 对象还是 JSON Lines 时使用。
作用：`type` 返回 `object` 或 `array` 等，便于选择正确的导入方式。
`azurehound list --help`
条件：需要核对 BloodHound CE 导入所需的输出格式与对象类型说明时使用。
作用：帮助中列出 `list` 支持的资源类型；将 `<OUTPUT_JSON>` 按 AzureHound 与 BloodHound CE 的 Azure 导入流程导入，导入前确认文件范围与权限。

## 预期输出与失败分支

- 帮助命令：打印 usage、全局参数与 `list` 子命令列表；`--output` 指定采集 JSON 路径。
- 本地隔离验证仅确认了 `--help` 与参数解析；使用测试 JWT 调用模拟端点时，AzureHound 在发起请求前即报 `failed to create new Azure client: unable to authenticate. no valid token provided`；加入 `appid/azp` 与占位签名后出现 `NoAppIdInToken` 或 `Signing key is invalid.`，添加 `--auth` 指向本地端点仍未完成采集。因此本卡标为文档核对，采集输出需在真实授权租户复核。
- 常见失败：令牌缺失/过期、应用缺少 Graph 或 ARM API 权限、租户 ID 与令牌 `tid` 不一致、网络无法访问 Graph/ARM、`--output` 路径不可写。
- 输出 JSON 可能包含用户、应用、服务主体、角色分配与租户结构；属于敏感数据，提交或共享前必须脱敏。

## 对应检测观测

- Entra ID 登录日志与审计日志中的应用登录、目录读取（用户、组、角色、应用、服务主体、设备等）与同意授予记录。
- Azure Activity Log 中的订阅/资源组/资源读取与角色分配查询，结合 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md) 判断异常枚举。
- 大规模目录同步或从异常 IP/应用发起的 Graph 读取，可参考 [云身份与 OAuth 滥用机制与源码拆解](../../../容器与云原生/云身份与OAuth滥用/机制与源码拆解.md) 中的令牌与 Graph 调用链。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 AzureHound 帮助输出与公开使用说明整理；本地仅在隔离模拟端点核对帮助与认证失败分支，实际采集命令未在真实租户运行；AzureHound 上游许可以 SpecterOps 仓库为准。
