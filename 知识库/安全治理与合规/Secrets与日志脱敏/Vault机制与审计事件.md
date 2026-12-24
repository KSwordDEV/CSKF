# Vault 机制与审计事件检查卡

适用系统与版本：HashiCorp Vault 1.x（OSS/Enterprise 1.17.x，示例 `1.17.3`，以部署锁定版本核对）；后端可选 Raft/Consul 等，seal 可为 Shamir 或云 KMS/HSM 自动解封；API 与 sys 路径按版本核对 ｜ 权限与前提：只读访问 Vault（需具备对应 path 的 `read`/`list` 策略或 root/审计权限，按最小权限申请临时只读令牌），只读查看 `vault status`、`vault audit list`、`vault auth list`、角色/租约配置与审计日志导出；不执行 `operator unseal`/`rekey`/`audit disable`/`policy write` 等写操作 ｜ 完整命令：见 `## 完整命令`（`vault status`、`audit list -detailed`、`auth list`、AppRole/Kubernetes 角色与数据库角色只读读取、`lease` 查询、`jq` 检查审计 JSONL、KMS 轮换只读核对、HCL 与策略配置拆解） ｜ 预期输出或字段样例：seal 状态/阈值/进度/是否自动解封、审计设备列表与 `log_raw`/`hmac_accessor`、认证方法、角色 TTL/绑定约束、动态凭据 `lease_id`/`lease_duration`/`renewable`、审计事件 `request`/`response` 字段；合成 JSON 样例 ｜ 失败或空结果判据：`vault status` 返回 `Sealed true` 或连接拒绝表示 Vault 封存/不可达，不能读取配置；权限不足返回 `403 permission denied` 属正常最小权限结果；审计日志为空可能未启用审计或采集未接；`log_raw=true` 为高风险配置；`audit list` 为空不等于无操作（可能未配置审计设备或未开启）；token 过期/不存在时 `vault` 报 `invalid token` 需重新获取只读凭据 ｜ 对应事件与日志字段：Vault 审计设备 JSONL `<AUDIT_LOG>`（`time`、`type`、`auth.accessor`、`auth.display_name`、`auth.policies`、`auth.metadata`、`request.id`、`request.operation`、`request.path`、`request.mount_type`、`request.data`（HMAC/脱敏）、`request.remote_address`、`response.data`（HMAC/脱敏）、`response.secret.lease_id`/`lease_duration`/`renewable`、`error`）；Vault 服务日志 `<LOG_PATH>`；云 KMS 审计（CloudTrail `GenerateDataKey`/`Decrypt`/`RotateKey`/`EnableKeyRotation`/`DisableKeyRotation`/`ScheduleKeyDeletion`/`CreateGrant`/`PutKeyPolicy`，事件名写卡时核对）；K8s 认证调用审计 ｜ 来源与许可：HashiCorp Vault 官方文档与 API 文档（MPL-2.0 代码许可，文档按 HashiCorp 站点条款）、Vault 审计设备文档；AWS KMS 文档；自写脚本 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-133`，深化库内 [令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)（`B-CRY-07`）与密钥管理相关条目（`B-CRY-08`），把 Vault 1.x 的 seal/unseal、AppRole/Kubernetes 认证、动态凭据与 lease、审计设备以及 KMS 信封加密/轮换事件落到配置与审计字段。命令与路径按官方文档核对，未在真实 Vault 集群执行。

## 适用系统与版本

- **Seal / Unseal 与密钥层级**：
  - Vault 启动后处于 `Sealed` 状态，存储中的 barrier 数据由根密钥（root key/master key）加密；Shamir seal 把 root key 拆成 `threshold` 份 unseal key 分发给不同持有者，达到阈值份额（`vault operator unseal`）才能解封并重构 root key。
  - 启用自动解封（auto-unseal）时，root key 由外部 KMS/HSM 加密，解封时 Vault 调用 KMS 解密，恢复密钥（recovery keys）用于 `operator generate-root`/rekey 等运维操作；自动解封降低人工份额管理成本，但把信任集中到 KMS 密钥策略与可用性，需同时审计。
  - `vault status -format=json` 关键字段：`initialized`、`sealed`、`t`（threshold）、`n`（shares）、`progress`、`seal_type`、`storage_type`、`cluster_name`、`version`、`recovery_seal`（自动解封时表示使用恢复密钥机制）、`ha_enabled`。**不要把 unseal key/recovery key 写入日志、脚本参数或工单**；解封操作由授权运维在受控终端执行。
  - `vault operator rekey` 用于轮换 unseal key/root key（自动解封时轮换恢复密钥），应作为变更流程记录，本检查卡不执行。
- **认证方法**：
  - **AppRole**：机器/应用认证，`role_id` 类似用户名，`secret_id` 类似口令；角色可限制 `token_ttl`、`token_max_ttl`、`token_policies`、`token_num_uses`、`secret_id_ttl`、`secret_id_num_uses`、`bind_secret_id`、`bound_cidr_list`（亦可用 `secret_id_bound_cidrs`）、`token_bound_cidrs`。`secret_id` 应使用响应包装（response wrapping）或短 TTL 分发，避免长期静态保存；`role_id` 非秘密但仍需最小权限。
  - **Kubernetes Auth**：使用 Pod 的 ServiceAccount JWT 向 Vault 换取令牌；配置项含 `token_reviewer_jwt`（或 `token_reviewer_jwt_set` 状态）、`kubernetes_host`、`kubernetes_ca_cert`、`issuer`、`disable_iss_validation`、`audiences`；角色含 `bound_service_account_names`、`bound_service_account_namespaces`、`audience`、`token_ttl`、`token_max_ttl`、`token_policies`。需确保 ServiceAccount 不可被过度创建/挂载，`bound_service_account_names` 不宜通配 `*`（除非明确受控命名空间），并核对 issuer/audience 校验未被禁用。
- **动态凭据与 Lease**：
  - 数据库 secrets engine（`database/`）角色用 `creation_statements` 在目标库创建临时账号，`default_ttl`/`max_ttl` 控制租期，`renew_statements`/`revocation_statements` 控制续租与回收；读取 `database/creds/<ROLE>` 返回 `lease_id`、`lease_duration`、`renewable`、`username`/`password`（瞬时凭据，**不得落日志**）。
  - Lease 管理：所有动态凭据、部分令牌/证书都有 lease；`vault lease renew <LEASE_ID>`、`vault lease revoke <LEASE_ID>`、`vault lease revoke -prefix <PREFIX>` 撤销；`vault lease count` 查看租约数；`sys/leases/lookup` 查看租约元数据。注意 `lease_duration` 是秒，`lease_renewable`/`renewable` 表示可续租；`max_ttl` 到期后必须重新签发，不能无限续租。
  - KV v2 元数据：`vault kv metadata get secret/<PATH>` 可见 `max_versions`、`cas_required`、`delete_version_after`、`custom_metadata`、版本时间戳与销毁状态；`delete_version_after` 支持旧版本自动清理，敏感路径应配置版本上限与软删除保留期。
- **审计设备（Audit Devices）**：
  - Vault 支持 `file`、`syslog`、`socket` 审计设备；审计记录包含请求/响应（敏感字段通过 HMAC-SHA256 以 `hmac_accessor` 处理，值为 `hmac-sha256:<salt>:<hash>` 形式或以配置为准）。`log_raw=true` 会以明文写原始请求/响应，可能泄露密码、token、secret，生产应禁用；`mode` 控制文件权限（如 `0600`）；file 设备应写本地受保护路径或转发到受控日志平台。
  - 建议至少配置两个审计设备（如本地 file + 远端 syslog/socket）以避免单点故障；Vault 在无可用审计设备时默认拒绝请求（fail-closed），排查「无法访问 Vault」时需先看审计设备健康状态与 `vault audit list -detailed`，**不要通过关闭审计设备恢复服务**。
  - 审计日志常被敏感字段 HMAC，但仍可能包含路径名、用户名（`display_name`）、远程地址、操作类型、错误信息与 metadata；审计日志应限制读取权限、集中留存并防篡改，不与应用日志混放。
- **KMS 信封加密与轮换事件**：
  - 信封加密：由 KMS 生成数据密钥（DEK，如 AWS KMS `GenerateDataKey` 返回明文+密文 DEK），应用用 DEK 加密数据，将密文 DEK 与密文数据一同存储；解密时用 KMS `Decrypt` 解出 DEK。Vault 自动解封/密钥保管与云存储服务均遵循类似层次。
  - 轮换：KMS 密钥轮换（AWS KMS 自动轮换/按需轮换 `RotateKey`、`EnableKeyRotation`/`DisableKeyRotation`）轮换的是 KMS 内部密钥材料，旧密文仍可解密；应用侧 DEK/数据需重新加密（`ReEncrypt` 或读取后重写）才能完成全量轮换。审计事件应关注轮换开关被关闭、密钥计划删除、策略被放宽、异常大量 `Decrypt`/`GenerateDataKey`。

## 权限与前提

- 只读令牌：建议单独创建 `audit-reader`/`config-reader` 策略（仅 `read`/`list` 于 `sys/audit*`、`sys/auth*`、`sys/mounts*`、`sys/leases/lookup*`、`auth/*/role/*` 等必要路径），通过短期令牌或响应包装获取；`VAULT_TOKEN` 只放环境变量或受控 secret 注入，不写命令行历史。
- `vault status` 可在未认证时访问（取决于监听配置）；`vault auth list`、`vault audit list` 需要相应权限，403 时记录「权限不足未核实」。
- 不执行：`vault operator unseal`、`vault operator seal`、`vault operator rekey`、`vault audit disable`、`vault policy write/delete`、`vault write auth/...`、`vault lease revoke`（撤销属变更操作，除非在明确授权的事件响应流程内）。
- 占位符：`<VAULT_ADDR>`、`<VAULT_NAMESPACE>`、`<ROLE_NAME>`、`<APPROLE_NAME>`、`<KUBE_ROLE_NAME>`、`<DB_ROLE_NAME>`、`<SECRET_PATH>`、`<LEASE_ID>`、`<KMS_KEY_ID>`、`<AUDIT_LOG>`、`<OUTPUT_JSON>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER>`。

## 完整命令

1. Vault 状态、审计设备、认证方法与挂载只读检查（设置 `VAULT_ADDR`/`VAULT_TOKEN` 后执行；只读命令不修改状态）：

```bash
export VAULT_ADDR="https://<VAULT_ADDR>:8200"
# VAULT_TOKEN 由受控凭据注入环境，不在此处写入；如为命名空间版加 VAULT_NAMESPACE=<VAULT_NAMESPACE>
vault status -format=json | jq '{initialized, sealed, t, n, progress, seal_type, storage_type, version, recovery_seal, ha_enabled, cluster_name}'

# 审计设备列表与详细配置：关注 type、path、log_raw、hmac_accessor、file_path/mode（字段按版本核对）
vault audit list -detailed -format=json

# 认证方法列表与配置（TLS 相关字段）
vault auth list -detailed -format=json

# 挂载点：确认 database、kv、pki 等 secrets engine 的类型与版本
vault read -format=json sys/mounts | jq 'to_entries[] | {path:.key, type:.value.type, version:.value.options.version, description:.value.description}'

# 租约数量与顶层租约列表（仅元数据，不读取凭据内容）
vault read -format=json sys/leases/count
vault list -format=json sys/leases/lookup 2>/dev/null | head -n 30
```

2. AppRole、Kubernetes auth 与数据库角色只读核对：

```bash
# 列出并读取 AppRole 角色配置，关注 token_ttl/token_max_ttl/policies/secret_id 使用次数与绑定
vault list -format=json auth/approle/role 2>/dev/null
vault read -format=json auth/approle/role/<APPROLE_NAME> | \
  jq '{bind_secret_id, secret_id_bound_cidrs, secret_id_ttl, secret_id_num_uses, token_bound_cidrs, token_ttl, token_max_ttl, token_num_uses, token_policies, token_type}'

# Kubernetes auth 配置与角色：关注 disable_iss_validation、issuer、audiences 与绑定通配符
vault read -format=json auth/kubernetes/config | \
  jq '{kubernetes_host, issuer, disable_iss_validation, audiences, token_reviewer_jwt_set}'
vault list -format=json auth/kubernetes/role 2>/dev/null
vault read -format=json auth/kubernetes/role/<KUBE_ROLE_NAME> | \
  jq '{bound_service_account_names, bound_service_account_namespaces, audience, token_ttl, token_max_ttl, token_policies}'

# 数据库角色：TTL、创建/回收语句是否存在（不输出凭据）
vault read -format=json database/roles/<DB_ROLE_NAME> | \
  jq '{db_name, default_ttl, max_ttl, creation_statements_count:(.creation_statements|length), revocation_statements_count:(.revocation_statements|length), renew_statements_count:(.renew_statements|length)}'

# KV v2 元数据：版本上限、delete_version_after、CAS 要求与自定义元数据（不读取值）
vault kv metadata get -format=json secret/<SECRET_PATH> | jq '{cas_required, max_versions, delete_version_after, custom_metadata, versions:(.versions|keys)}'
```

3. 审计 JSONL 离线检查（`jq`；只输出字段与计数，不回显完整 data）：

```bash
# 1) 审计日志中 log_raw 风险无法从日志本身得知，需结合 audit list 配置；这里检查敏感操作与异常主体
# 列出 AppRole 登录、KV/数据库凭据读取、策略/认证配置变更事件（字段名按版本核对）
jq -r '
  select(.type == "request") |
  select((.request.operation // "") | IN("update","create","delete","sudo")) |
  [.time, .auth.display_name // "<ANON>", .auth.accessor // "", .request.operation // "",
   .request.path // "", .request.remote_address // "", (.error // "")] | @tsv
' <AUDIT_LOG> | tail -n 100

# 2) 统计高频调用主体与错误请求（关注异常主机、陌生 accessor）
jq -r 'select(.type == "request") | [.auth.display_name // "<ANON>", .request.operation // "", .request.path // "", (.error // "ok")] | @tsv' <AUDIT_LOG> \
  | sort | uniq -c | sort -nr | head -n 30

# 3) 动态凭据读取：只统计签发次数与 lease_duration，不打印 response.data 中的 username/password
jq -c 'select(.type == "response" and (.request.path // "" | test("^database/creds/")) and (.response.secret != null)) |
       {time, path:.request.path, display_name:.auth.display_name,
        lease_id:.response.secret.lease_id, lease_duration:.response.secret.lease_duration,
        renewable:.response.secret.renewable}' <AUDIT_LOG> | tail -n 50
```

4. HCL/策略配置拆解（对照部署配置只读检查；字段名以 Vault 版本文档核对）：

```hcl
# Vault 监听与自动解封配置示意（占位；不得写入真实密钥路径明文或云凭据）
storage "raft" {
  path    = "/vault/data"
  node_id = "<NODE_ID>"
}

listener "tcp" {
  address       = "0.0.0.0:8200"
  tls_disable   = false
  tls_cert_file = "<TLS_CERT_PATH>"
  tls_key_file  = "<TLS_KEY_PATH>"
  # 显式要求 TLS1.2+，按版本支持字段核对
  tls_min_version = "tls12"
}

# 自动解封示例：AWS KMS（区域与密钥标识用占位；不要在此写云访问密钥）
seal "awskms" {
  region     = "<REGION>"
  kms_key_id = "<KMS_KEY_ID>"
}

api_addr     = "https://<VAULT_ADDR>:8200"
cluster_addr = "https://<VAULT_ADDR>:8201"
disable_mlock = false
```

```hcl
# 只读审计策略示例：限制检查账号只能读取配置与元数据，不能读取 secret 值或修改系统
path "sys/audit*"        { capabilities = ["read"] }
path "sys/auth*"         { capabilities = ["read"] }
path "sys/mounts*"       { capabilities = ["read"] }
path "sys/leases/lookup*" { capabilities = ["read", "list"] }
path "auth/*/role/*"     { capabilities = ["read", "list"] }
path "auth/approle/role/*" { capabilities = ["read", "list"] }
path "database/roles/*"  { capabilities = ["read", "list"] }
path "secret/metadata/*" { capabilities = ["read", "list"] }
# 不授予 secret/data/* 读取、不授予 sudo、不授予 write/delete
```

5. 云 KMS 信封加密与轮换只读核对（AWS 示例）：

```bash
# 密钥元数据、轮换开关与授权（只读）
aws kms describe-key --key-id <KMS_KEY_ID> --query 'KeyMetadata.{KeyId,Arn,KeyState,KeyManager,Origin,MultiRegion,DeletionDate}'
aws kms get-key-rotation-status --key-id <KMS_KEY_ID>
aws kms list-grants --key-id <KMS_KEY_ID> --query 'Grants[].{GrantId,Name,GranteePrincipal,Operations}'
aws kms get-key-policy --key-id <KMS_KEY_ID> --policy-name default

# 近期与轮换/删除/授权/解密相关的 CloudTrail 事件（只输出事件名、时间、主体）
for ev in RotateKey EnableKeyRotation DisableKeyRotation ScheduleKeyDeletion CancelKeyDeletion CreateGrant PutKeyPolicy Decrypt GenerateDataKey; do
  aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue="$ev" --max-results 5 \
    --query 'Events[].{time:EventTime,name:EventName,user:Username}' --output compact 2>/dev/null
done
```

## 预期输出或字段样例

`vault status -format=json` 合成摘要：

```json
{
  "initialized": true,
  "sealed": false,
  "t": 3,
  "n": 5,
  "progress": 0,
  "seal_type": "awskms",
  "storage_type": "raft",
  "version": "1.17.3",
  "recovery_seal": true,
  "ha_enabled": true,
  "cluster_name": "vault-<CLUSTER>"
}
```

审计事件合成样例（敏感值以 HMAC 占位，不写真实凭据）：

```json
{
  "time": "2026-12-24T04:00:00Z",
  "type": "response",
  "auth": {
    "accessor": "<ACCESSOR_ID>",
    "display_name": "approle-<APPROLE_NAME>",
    "policies": ["app-<ROLE>"],
    "metadata": {"role_name": "<APPROLE_NAME>"},
    "token_type": "service"
  },
  "request": {
    "id": "<REQUEST_ID>",
    "operation": "read",
    "mount_point": "database/",
    "mount_type": "database",
    "path": "database/creds/<DB_ROLE_NAME>",
    "data": {"hmac-sha256:<SALT>": "<HMAC>"},
    "remote_address": "10.0.0.10"
  },
  "response": {
    "secret": {
      "lease_id": "database/creds/<DB_ROLE_NAME>/<LEASE_SUFFIX>",
      "lease_duration": 3600,
      "renewable": true
    },
    "data": {"hmac-sha256:<SALT>": "<HMAC>"}
  },
  "error": ""
}
```

`vault audit list -detailed -format=json` 应核对每个设备：`type`、`path`、`options.file_path`、`options.mode`、`options.log_raw`（应为 `false` 或未设置为默认 false）、`options.hmac_accessor`（默认 true）；`local` 标志决定是否仅本节点审计。`vault read auth/kubernetes/config` 应显示 `token_reviewer_jwt_set=true`、`disable_iss_validation=false`（或按部署基线明确说明原因）。

## 失败或空结果判据

- **`vault status` 连接失败或 `sealed=true`**：Vault 未启动、地址/证书错误或已封存；此时其他读命令失败属预期。由授权运维在变更流程中解封，检查卡不执行解封，也不因此判定密钥泄露。`sealed=true` 时 `seal_type` 仍可读。
- **`403 permission denied` / `invalid token`**：最小权限只读令牌未包含所需路径、令牌过期或策略未绑定；记录未核实项并申请带审计只读权限的短期令牌，不要用 root token 长期执行检查。
- **`vault audit list` 为空或只有单个设备**：可能未启用审计设备、只在部分节点配置（`local` 或仅 active 节点）或为性能禁用。**单设备/无远端转发**降低防篡改与可用性，应作为整改项；无审计设备时 Vault 可能拒绝请求，不能为恢复访问而禁用审计。
- **审计日志中 `log_raw=true` 或出现明文 `password`/`secret`/`token` 字段**：属高风险配置，需立即评估日志中是否已暴露凭据、按事件响应轮换相关 secret 与 token，并在变更窗口将 `log_raw` 调整为 false（注意历史日志清理）。若只是 HMAC 值形如 `hmac-sha256:...`，不是泄露。
- **`auth/kubernetes/config` 中 `disable_iss_validation=true` 或角色绑定 `bound_service_account_names=["*"]`**：扩大可认证身份范围，需核对是否受控命名空间与 audience 限制；不能仅因通配符存在就定性为漏洞。`token_reviewer_jwt_set=false` 可能认证不可用或由环境变量提供，需核对 Vault 服务配置。
- **动态凭据审计无记录**：可能是审计设备未启用、日志未采集、路径为 `database/creds` 之外的自定义路径，或 response 被响应包装（只返回 wrapping token，凭据由后续 unwrap 获取）；需结合 `sys/leases/lookup` 与客户端日志核对，而不是认定无动态凭据。
- **审计事件解析失败**：Vault 审计日志为 JSON Lines，若混杂转发日志或轮转截断会产生坏行；先按行 `jq` 验证，区分坏行与空结果，保留原始文件副本并核对文件权限/轮转。
- **版本差异**：Vault 1.x 各版本对插件、`seal` 配置、Kubernetes auth 字段（如 `use_annotations_as_alias_metadata`）、审计设备选项与 `sys/leases` API 可能有差异；以 `vault <cmd> -help` 与对应版本文档核对，不要混用不同版本文档中的字段名。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| Vault 审计设备 `<AUDIT_LOG>` / `<LOG_PATH>` | `time`、`type`（`request`/`response`）、`auth.accessor`、`auth.display_name`、`auth.policies`、`auth.metadata`、`request.id`、`request.operation`、`request.mount_point`、`request.mount_type`、`request.path`、`request.data`（HMAC）、`request.remote_address`、`response.secret.lease_id`、`response.secret.lease_duration`、`response.secret.renewable`、`response.data`（HMAC）、`error` | 追踪谁在何时读取/写入哪个路径、动态凭据签发与拒绝 | 配置 `log_raw=false`、`hmac_accessor=true`；审计日志本身限制读取权限、远端集中留存与完整性保护；不把含 HMAC 日志公开上传 |
| Vault 服务日志 `<LOG_PATH>` | 启动/解封事件（不记录密钥）、审计设备错误、 plugged backend 错误、TLS 握手失败、`cluster`/`seal` 事件 | 核对服务健康、审计设备 fail-closed 原因 | 服务日志可能含路径与客户端信息，不写 unseal key、token；日志级别不宜长期 DEBUG |
| Vault `sys/leases` / 租约元数据 | `lease_id`、`lease_duration`、`renewable`、`issue_time`、`expire_time`、`client_token_accessor`、`path` | 核对动态凭据生命周期、孤儿租约与异常续租 | `lease_id` 视为敏感句柄，不在公开材料暴露完整值；`revoke` 属写操作，仅在授权事件响应中执行 |
| 云 KMS 审计（CloudTrail 等）`<EVENT_ID>` | `GenerateDataKey`、`Decrypt`、`Encrypt`、`ReEncrypt`、`RotateKey`、`EnableKeyRotation`、`DisableKeyRotation`、`ScheduleKeyDeletion`、`CancelKeyDeletion`、`CreateGrant`、`RetireGrant`、`PutKeyPolicy` | 信封加密密钥使用与轮换/策略变更审计 | 事件字段（`userIdentity`、`requestParameters`、`sourceIPAddress`、`errorCode`）按云文档核对；区分自动续租导致的正常 `Decrypt` 与异常批量调用 |
| K8s API/审计（Kubernetes auth 侧） | ServiceAccount 创建/挂载、TokenRequest、Pod 调度到节点、`system:serviceaccount:<NS>:<SA>` 身份 | 核对哪些工作负载可向 Vault 认证 | K8s 审计字段名按 `audit.k8s.io/v1` 核对；ServiceAccount token 本身不入日志 |
| 应用/SDK 侧 | 获取 secret 的客户端缓存、失败计数、过期刷新日志（仅路径/租约 ID 哈希） | 发现凭据获取失败、长缓存绕过轮换 | 应用日志不得打印 secret 值、`VAULT_TOKEN`、AppRole `secret_id` |

检测规则方向（静态摘录级，未实测）：(1) `vault audit list` 中某设备 `log_raw=true`、设备被删除/禁用或只剩单点；(2) 大量 `auth/approle/login` 失败、同一 `role_id` 来自非预期 CIDR、或 `secret_id` 使用次数超限仍成功登录；(3) `sys/policy/*`、`sys/auth/*`、`sys/mounts/*` 在非变更窗口被 `update`/`delete`，或使用 `sudo` 操作；(4) Kubernetes auth 角色绑定 `*` 或 `disable_iss_validation=true` 且出现未知 ServiceAccount 成功登录；(5) 云 KMS `DisableKeyRotation`、`ScheduleKeyDeletion`、`PutKeyPolicy` 放宽主体、`Decrypt` 在短时间异常放大；(6) 动态凭据 lease 长期未回收、同一数据库账号出现超出租期的连接。误报来源：正常自动解封 KMS 调用、密钥轮换演练、批量任务签发短期凭据、日志聚合延迟。

## 来源与许可

- HashiCorp Vault 官方文档：Seal/Unseal、Auto-unseal、AppRole auth、Kubernetes auth、Database secrets engine、Leases、Audit devices、KV v2 文档与 API 文档（<https://developer.hashicorp.com/vault/docs>、<https://developer.hashicorp.com/vault/api-docs>；Vault 代码 MPL-2.0，文档按 HashiCorp 站点条款；字段与端口以 1.17.x 文档核对）。
- AWS KMS/CloudTrail 文档：KMS 密钥轮换、信封加密、API 与 CloudTrail 事件（<https://docs.aws.amazon.com/kms/>、<https://docs.aws.amazon.com/awscloudtrail/>；事件名与字段以官方 API 参考核对）。
- 库内关联：[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)、[云原生 Secret 轮换与审计](云原生Secret轮换与审计.md)、[日志脱敏字段与规则](日志脱敏字段与规则.md)、[ISO 与 NIST 控制映射](../法规与标准/ISO与NIST控制映射.md)。
- 版本与取得时间：2026-12-24；未连接真实 Vault 集群或云 KMS，未执行 `vault` 命令；版本示例 `1.17.3` 与实际字段/路径以部署版本和官方文档核对。
- 许可：本卡自写正文、字段表、配置片段与脚本示例采用 MIT；HashiCorp 文档与工具、AWS 文档遵守各自许可/站点条款。适用条件：授权范围内密钥与凭据管理自查、审计日志 Schema 设计与检测规则方向，不构成安全评估或合规结论。
- 证据状态：文档核对
