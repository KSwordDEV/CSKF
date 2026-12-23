# Terraform 计划、状态与输出只读查看（R-CLD2-09）

- 服务：Terraform 本地状态与计划文件、云 Provider 元数据 ｜ 端口：本地文件/无网络（Provider 初始化可能访问 443/tcp） ｜ 动作：校验配置、查看状态与资源属性、读取输出和 plan JSON、识别敏感值 ｜ 工具：`terraform`、`jq` ｜ 适用系统与版本：Terraform v1.6.3-dev（核对 `terraform version`）；jq 1.6+ ｜ 前提：在已授权工作目录运行；只读命令不应执行 `apply`；使用 `terraform_data` 等内置资源可离线验证，真实云 Provider 需要已初始化插件 ｜ 占位符：`<WORK_DIR>`、`<RESOURCE_ADDRESS>`、`<OUTPUT_NAME>`、`<PLAN_FILE>` ｜ 证据状态：靶场实测

## 配置与状态

`terraform -chdir=<WORK_DIR> validate`
条件：需要确认配置语法与变量/Provider 引用在只读检查阶段无错误时使用；不会修改远端资源。
作用：`-chdir` 切换工作目录，`validate` 校验配置语法与基础引用。
`terraform -chdir=<WORK_DIR> state list`
条件：需要列出当前 state 中的资源地址、确认管理对象范围时使用。
作用：`state list` 只读取状态文件并打印资源地址，如 `terraform_data.demo`。
`terraform -chdir=<WORK_DIR> state show <RESOURCE_ADDRESS>`
条件：需要查看某资源的属性值（包括可能写入状态的敏感信息）时使用。
作用：`state show` 输出指定资源地址的当前状态属性；输出可能含密钥，需按敏感数据处置。
`terraform -chdir=<WORK_DIR> state pull`
条件：需要把远端或本地状态导出为 JSON 以离线审计资源清单时使用；不要覆盖本地状态。
作用：`state pull` 输出当前 state JSON 到标准输出，可重定向到受控文件。

## 输出与敏感值

`terraform -chdir=<WORK_DIR> output -json`
条件：需要一次读取所有输出值，并区分普通输出与 `sensitive` 标记时使用。
作用：`output -json` 返回输出名到 `{value, sensitive, type}` 的 JSON；普通输出值为普通字符串，敏感输出值被标记 `"sensitive": true`。
`terraform -chdir=<WORK_DIR> output <OUTPUT_NAME>`
条件：只需要查看单个普通输出的值时使用。
作用：`output <OUTPUT_NAME>` 打印输出值；若输出被标记为 sensitive，终端显示 `<sensitive>`，需要显式参数才会展示明文（展示前确认授权与脱敏要求）。
`terraform -chdir=<WORK_DIR> show -json <PLAN_FILE> | jq '.planned_values.outputs'`
条件：已有 plan 文件，需要离线查看计划阶段输出值与资源变更时使用。
作用：`show -json` 把二进制 plan 转为 JSON，`jq` 投影 `planned_values.outputs`；本地验证确认 `show -json <PLAN_FILE>` 可正常解析。

## 计划与资源视图

`terraform -chdir=<WORK_DIR> plan -out=<PLAN_FILE>`
条件：需要先生成可审阅的计划文件、之后再导出 JSON 分析时使用；可能执行 Provider 的只读刷新请求，先确认目标授权。
作用：`plan` 计算资源变更并保存到 `<PLAN_FILE>`，不会应用变更。
`terraform -chdir=<WORK_DIR> show -json <PLAN_FILE> | jq '.resource_changes[] | {address, actions: .change.actions}'`
条件：需要查看计划中每个资源的地址与动作（`no-op`/`create`/`update`/`delete`）时使用。
作用：从 plan JSON 提取 `resource_changes`，用于在应用前审核资源改动范围。
`terraform -chdir=<WORK_DIR> state show <RESOURCE_ADDRESS> | jq 'keys'`
条件：需要快速了解某资源状态对象的字段集合，而不直接输出敏感值时使用。
作用：通过 `jq 'keys'` 只列出顶层属性名，降低终端泄露值的风险。

## 预期输出与失败分支

- `validate`：配置有效时返回 `Success! The configuration is valid.`；缺少 Provider 或语法错误时返回错误定位与退出码非 0。
- `state list`：列出资源地址；本地验证返回 `terraform_data.demo`；无状态时返回 `No state file was found!` 或空列表。
- `state show`：打印属性表；资源地址不存在时返回 `No instance found for the given address!`。
- `output -json`：返回包含普通输出（`sensitive`: false）与敏感输出（`sensitive`: true）的对象；对敏感输出直接执行 `output <OUTPUT_NAME>` 时终端显示 `<sensitive>`。
- `show -json <PLAN_FILE>`：输出 `format_version`、`planned_values`、`resource_changes` 等字段；plan 文件损坏或版本不兼容时报错。
- 状态文件访问失败：本地 state 被锁定时出现 `Error acquiring the state lock`；远程 backend 凭据不足时报后端认证错误；`<WORK_DIR>` 未执行 `terraform init` 时可能提示缺少 provider。

## 对应检测观测

- 对 Terraform state backend 的读取（如 S3/DynamoDB、Terraform Cloud/Enterprise API）及 CI 日志中 state/plan 输出，见 [OpenTofu 状态与计划执行检测映射](../../../IaC与配置生命周期/OpenTofu状态与计划执行/检测映射.md)。
- 计划或输出包含云凭据、连接串或私钥时，后续可能被用于身份滥用，见 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- `plan` 触发的云 API 只读刷新请求可在 CloudTrail/Cloud Audit Logs/Activity Log 中观测；不要把本地 `terraform` 进程日志当作目标侧证据。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Terraform v1.6.3-dev 与隔离 `terraform_data` 样例实测整理，状态与 plan 输出格式以本机版本为准；Terraform 上游许可以 HashiCorp 仓库为准。
