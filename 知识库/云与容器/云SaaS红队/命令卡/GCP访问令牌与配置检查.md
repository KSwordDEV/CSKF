# GCP 访问令牌与配置检查（R-CLD-03）

- 服务：gcloud / GCP 配置
- 端口：443/tcp（或本地模拟端点）
- 动作：查看 gcloud 账户状态、以文件令牌调用 API、设置当前项目并核对配置
- 工具：`gcloud`
- 适用系统与版本：Google Cloud SDK 500+；靶场实测 596.0.1
- 前提：本地有 gcloud 配置；持有可用访问令牌或用户凭据；仅访问授权项目
- 占位符：`<TOKEN_FILE>`、`<PROJECT_ID>`、`<API_ENDPOINT>`、`<CONFIG_NAME>`
- 证据状态：靶场实测

## 账户与令牌

```bash
gcloud auth list
```
条件：确认当前配置下是否有已认证账号时使用。
作用：auth list 列出 credentialed accounts 与当前激活账号。

```bash
gcloud --access-token-file=<TOKEN_FILE> auth print-access-token
```
条件：已从其他渠道获得访问令牌并写入文件时，用于核对令牌是否可被 gcloud 使用。
作用：--access-token-file 指定令牌文件，print-access-token 打印当前访问令牌；该方式不会生成 credentialed account。

## 项目与配置

```bash
gcloud config set project <PROJECT_ID>
```
条件：需要把当前配置的默认项目指向目标项目时使用。
作用：config set 修改当前配置的 `core/project` 属性。

```bash
gcloud config list
```
条件：核对当前配置的 project 与禁用遥测等设置时使用。
作用：打印当前生效的 configuration 与属性列表。

```bash
gcloud --configuration=<CONFIG_NAME> config set api_endpoint_overrides/storage <API_ENDPOINT>
```
条件：连接自有模拟/私有 Storage 端点时使用；公有 GCP 不需要覆盖端点。
作用：--configuration 指定独立配置避免污染默认配置，api_endpoint_overrides/storage 覆盖 Storage API 基础地址。

## 预期输出与失败分支

- 无认证账号：`No credentialed accounts.` 后跟 `To login, run:`。
- 打印令牌：输出单行访问令牌字符串；令牌文件不存在时报错 `Unable to read file`。
- 设置项目：`Updated property [core/project].`；`config list` 显示 `[core] project = <PROJECT_ID>` 与 `Your active configuration is: [default]`。
- 使用 `--access-token-file` 后再次执行 `gcloud auth list` 仍显示 `No credentialed accounts.`（令牌文件不等同于已登录账户）。
- 网络/权限错误：`ERROR: (gcloud...) ...` 且 `rc=1`。

## 对应检测观测

- GCP Cloud Audit Logs 的身份与项目访问，以及令牌 User-Agent/调用来源。
- gcloud 配置与访问令牌审批异常，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 跨项目/跨服务账号调用，见 [Kubernetes 攻击面检测映射](../../容器与云原生/Kubernetes攻击面/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Google Cloud SDK 596.0.1 靶场实测及 `gcloud help`。
