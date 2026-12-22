# Azure 托管身份登录（R-CLD-03）

- 服务：Azure CLI / Entra ID（Azure AD）
- 端口：443/tcp（或自定义 ARM/AD 端点）
- 动作：检查登录状态、为模拟/私有云注册端点并用托管身份登录
- 工具：`az`
- 适用系统与版本：Azure CLI 2.50+；靶场实测 2.91.0
- 前提：在 Azure VM/带托管身份的环境或已配置私有 ARM 端点；公有云无需 `az cloud register`
- 占位符：`<CLOUD_NAME>`、`<ARM_ENDPOINT>`、`<AD_ENDPOINT>`、`<CA_BUNDLE>`
- 证据状态：靶场实测

## 登录状态

```bash
az account show
```
条件：开始前确认当前订阅与登录状态时使用。
作用：account show 显示当前订阅；未登录时为错误提示。

## 私有云与模拟端点配置

```bash
az cloud register -n <CLOUD_NAME> --endpoint-resource-manager <ARM_ENDPOINT> --endpoint-active-directory <AD_ENDPOINT>
```
条件：目标不是公有 Azure，而是自有/模拟 ARM 与 Entra 端点时使用。
作用：-n 指定云名称，--endpoint-resource-manager 指定 ARM 地址，--endpoint-active-directory 指定身份端点。

```bash
az cloud set -n <CLOUD_NAME>
```
条件：已注册自定义云后切换到该云环境时使用。
作用：-n 选择当前活跃的 Azure 云。

```bash
az cloud show -n <CLOUD_NAME> --query 'endpoints.resourceManager' -o tsv
```
条件：核对注册后的 ARM 端点是否生效时使用。
作用：--query 取 endpoints.resourceManager 字段，-o tsv 只输出裸值。

## 托管身份登录与验证

```bash
az login --identity
```
条件：运行在带系统/用户分配托管身份的 Azure 资源内时使用；需要 IMDS 可达。
作用：--identity 使用托管身份（MSI）登录，不要求交互式浏览器。

```bash
az login --identity -o table
```
条件：需要紧凑查看登录结果与订阅状态时使用。
作用：--identity 同上，-o table 以表格输出 EnvironmentName、Name、State、TenantId 等。

```bash
az account show -o json
```
条件：确认登录身份类型与订阅详情时使用。
作用：-o json 输出 account 对象；托管身份登录时 `user.name` 为 `systemAssignedIdentity`。

## 预期输出与失败分支

- 未登录：`ERROR: Please run 'az login' to setup account.`。
- 注册云：`rc=0`，提示 `WARNING: Use 'az login' to log in to this cloud.` 等。
- 登录成功：表格中 `EnvironmentName` 为自定义云名、`State` 为 `Enabled`；`az account show` 含 `environmentName`、`id`、`name`、`tenantId`，`user.name` 为 `systemAssignedIdentity`。
- 自签/私有端点证书不受信：`ERROR: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate`；用 `REQUESTS_CA_BUNDLE=<CA_BUNDLE>` 指向 CA 证书后重试。
- 无托管身份：`az login --identity` 报 `Failed to connect to MSI endpoint` / `400`；检查 IMDS 是否可达。

## 对应检测观测

- Entra ID 登录日志中的托管身份/服务主体登录与 ARM 调用。
- 异常来源使用 managed identity 获取令牌，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 自定义云端点与代理/中间人场景的端点变化，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Azure CLI 2.91.0 靶场实测及 `az cloud --help`、`az login --help`。
