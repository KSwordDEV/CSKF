# Azure 资源与权限枚举（R-CLD-03）

- 服务：Azure Resource Manager（ARM）与 Microsoft.Authorization
- 端口：443/tcp（或自定义 ARM 端点）
- 动作：枚举资源组、虚拟机、角色分配与当前身份的有效权限
- 工具：`az`
- 适用系统与版本：Azure CLI 2.50+；靶场实测 2.91.0
- 前提：已登录 Azure（用户或托管身份）；具备相应订阅的 read 权限
- 占位符：`<SUBSCRIPTION_ID>`、`<CA_BUNDLE>`
- 证据状态：靶场实测

## 资源组与虚拟机

```bash
az group list -o table
```
条件：枚举当前订阅下资源组与区域时使用。
作用：group list 返回资源组数组，-o table 显示 Name、Location、Status。

```bash
az vm list -o table
```
条件：枚举订阅内虚拟机名称、资源组与位置时使用。
作用：vm list 查询 Microsoft.Compute/virtualMachines，-o table 表格显示。

```bash
az vm list --query '[].{name:name, rg:resourceGroup, location:location}' -o tsv
```
条件：需要脚本化提取 VM 名/资源组/位置三列时使用。
作用：--query 用 JMESPath 重命名投影字段，-o tsv 输出制表符分隔值。

## 角色分配与有效权限

```bash
az role assignment list -o table
```
条件：确认当前订阅/资源组范围的 RBAC 角色分配时使用。
作用：role assignment list 查询 roleAssignments（并解析 roleDefinitions），-o table 显示结果。

```bash
az rest --method get --url 'https://management.azure.com/subscriptions/<SUBSCRIPTION_ID>/providers/Microsoft.Authorization/permissions?api-version=2022-04-01' --resource https://management.azure.com/
```
条件：需要查看当前登录身份在该订阅上的合并有效权限（actions/notActions）时使用；模拟端点替换 URL 主机。
作用：--method get 发 GET，--url 指定 Microsoft.Authorization/permissions 端点，--resource 指定获取令牌的受众。

## 预期输出与失败分支

- 资源组表：`Name | Location | Status`，如 `<资源组> | eastus | Succeeded`。
- 虚拟机表：`Name | ResourceGroup | Location`，或 tsv 三列值。
- 权限 JSON：`{"value":[{"actions":["*/read"],"dataActions":[],"notActions":[],"notDataActions":[]}]}`（只读角色的常见结果）。
- `az vm list` 对自签端点报 `[SSL: CERTIFICATE_VERIFY_FAILED]`，加 `REQUESTS_CA_BUNDLE=<CA_BUNDLE>`；也可能出现 `InsecureRequestWarning`。
- 权限不足：`AuthorizationFailed` / `403`；未登录：`Please run 'az login' to setup account.`。

## 对应检测观测

- Azure Activity Log 中资源组、VM、角色分配与 permissions 查询的调用者与频率。
- 使用托管身份或低权限账户做广泛读取，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 权限枚举与后续提权链，见 [云身份与资源权限检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Azure CLI 2.91.0 靶场实测及 `az group --help`、`az role assignment --help`、`az rest --help`。
