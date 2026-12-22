# GCS 存储桶枚举与访问判读（R-CLD-04）

- 服务：Google Cloud Storage
- 端口：443/tcp（或本地模拟端点）
- 动作：列出存储桶与对象，判读无权限桶的错误回显
- 工具：`gcloud`（gcloud storage）
- 适用系统与版本：Google Cloud SDK 500+；靶场实测 596.0.1
- 前提：已认证（用户或服务账号令牌）；具备目标项目/storage 读取权限
- 占位符：`<PROJECT_ID>`、`<BUCKET_NAME>`、`<DENIED_BUCKET>`
- 证据状态：靶场实测

## 存储桶与对象枚举

```bash
gcloud storage buckets list --project <PROJECT_ID> --format='table(name,location,storageClass)'
```
条件：需要确认项目内可见存储桶及位置/存储类别时使用。
作用：--project 指定项目，--format 只输出 name/location/storageClass 三列表格。

```bash
gcloud storage ls gs://<BUCKET_NAME>
```
条件：列出桶顶层对象与前缀时使用。
作用：ls 接受 gs:// 路径，列出对象名（含子目录形式的路径）。

```bash
gcloud storage ls gs://<BUCKET_NAME>/**
```
条件：需要递归列出桶内所有对象时使用。
作用：`/**` 通配符递归展开对象路径。

## 预期输出与失败分支

```text
NAME        LOCATION  STORAGE_CLASS
<bucket>    US
```
- 无权限桶：`ERROR: (gcloud.storage.ls) [None] does not have permission to access b instance [<DENIED_BUCKET>] (or it may not exist): Access Denied.`，`rc=1`。
- 成功列表：每行 `gs://<桶>/<对象>`，`rc=0`。
- 项目未设置：命令提示指定 `--project`；未认证：提示先执行 `gcloud auth`/`gcloud auth activate-service-account`。
- 使用访问令牌文件时错误会写明 `[auth/access_token_file]`，说明未使用普通账户凭据。

## 对应检测观测

- Cloud Storage 数据访问日志 / Cloud Audit Logs 中的 `storage.objects.list` 与调用者。
- 无权限桶探测与失败请求模式，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 资源枚举与大范围读取，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Google Cloud SDK 596.0.1 靶场实测及 `gcloud storage ls --help`。
