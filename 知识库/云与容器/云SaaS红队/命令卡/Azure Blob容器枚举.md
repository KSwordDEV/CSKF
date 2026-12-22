# Azure Blob 容器枚举（R-CLD-04）

- 服务：Azure Blob Storage
- 端口：443/tcp（或本地模拟端点 `<BLOB_ENDPOINT>`）
- 动作：列出存储账号下容器、容器内 Blob，判读私有容器拒绝
- 工具：`az`
- 适用系统与版本：Azure CLI 2.50+；靶场实测 2.91.0
- 前提：持有存储账号名与账号密钥（或已登录且具备数据面权限）
- 占位符：`<ACCOUNT_NAME>`、`<ACCOUNT_KEY>`、`<CONTAINER_NAME>`、`<DENIED_CONTAINER>`、`<BLOB_ENDPOINT>`
- 证据状态：靶场实测

## 容器与 Blob 枚举

```bash
az storage container list --account-name <ACCOUNT_NAME> --account-key '<ACCOUNT_KEY>' --blob-endpoint https://<ACCOUNT_NAME>.blob.core.windows.net --output json
```
条件：使用账号密钥访问 Blob 数据面并列出容器时使用；模拟端点时把 --blob-endpoint 改为 `<BLOB_ENDPOINT>`。
作用：--account-name 指定存储账号，--account-key 提供共享密钥，--blob-endpoint 指定数据面端点，--output json 输出结构化结果。

```bash
az storage blob list -c <CONTAINER_NAME> --account-name <ACCOUNT_NAME> --account-key '<ACCOUNT_KEY>' --blob-endpoint https://<ACCOUNT_NAME>.blob.core.windows.net --output json
```
条件：列出指定容器内 Blob 的名称、长度与属性时使用。
作用：-c 指定容器，其余参数同上，blob list 返回容器内对象数组。

```bash
az storage blob list -c <DENIED_CONTAINER> --account-name <ACCOUNT_NAME> --account-key '<ACCOUNT_KEY>' --blob-endpoint https://<ACCOUNT_NAME>.blob.core.windows.net --output json
```
条件：验证无权限容器/受限网络规则下的失败回显时使用。
作用：同上但指向无权限容器，用于观察拒绝错误。

## 预期输出与失败分支

- 容器列表 JSON：数组元素含 `"name"`、`"properties"`（含 `lastModified`、`lease` 等）。
- Blob 列表 JSON：数组元素含 `"name"`、`"container"`、`"content"` 等属性。
- 拒绝容器：`ERROR:` 后提示 `The request may be blocked by network rules of storage account. Please check network rule set using 'az storage account show ...'`，`rc=1`。
- 账号密钥错误：`AuthenticationFailed` / `Server failed to authenticate the request`；端点错误：连接超时或 DNS 失败。
- 请求日志可确认实际调用为 `GET /<account>/...?restype=container&comp=list`（容器层）与 `/` 的 `comp=list`（账号层）。

## 对应检测观测

- Azure Storage 诊断日志（StorageBlobLogs）中的 ListContainers/ListBlobs 与 SAS/密钥使用。
- 异常账号密钥使用与数据面枚举，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 网络层对 Blob 端点的访问与拒绝，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Azure CLI 2.91.0 与本地 Blob 模拟端点靶场实测及 `az storage blob --help`。
