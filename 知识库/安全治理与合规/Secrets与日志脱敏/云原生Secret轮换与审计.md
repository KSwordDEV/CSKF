# 云原生 Secret 轮换与审计检查卡

适用系统与版本：Kubernetes 1.24+（Secret、ServiceAccount、Audit Log）、External Secrets Operator（ESO，示例 `v0.10.5`，按部署锁定版本核对）、Bitnami Sealed Secrets（`kubeseal`/controller 示例 `v0.27.2`，按部署版本核对）、Mozilla SOPS `3.9.x`/`3.10.x`（示例 `3.9.4`）；云 KMS/Vault 等其他后端按其文档核对 ｜ 权限与前提：只读查询 Kubernetes API（`get/list` 需 RBAC 只读权限，例如 `view` 或自定义只读角色）、读取审计日志导出、读取 `.sops.yaml`/ExternalSecret/SealedSecret 配置与 Secret 元数据；不执行 `kubectl get secret -o yaml` 输出 `data`、不解密 SOPS、不触发同步/重加密/删除 ｜ 完整命令：见 `## 完整命令`（`kubectl` 元数据查询、`kubeseal`/`sops` 版本与配置拆解、K8s 审计事件 `jq` 筛选非授权 `get/list secrets`、离线 Secret 年龄与轮换基线脚本、HCL/YAML 对照） ｜ 预期输出或字段样例：Secret 总数、超龄 Secret 列表、ESO 同步失败/未同步数、SealedSecret 密钥续期与重新封装状态、审计事件 `verbs`/`user.username`/`objectRef.resource`；合成 JSON 样例 ｜ 失败或空结果判据：`kubectl` 返回 `Forbidden` 表示 RBAC 不足不是无 Secret；审计日志为空/无 `secrets` 事件可能是审计策略未覆盖 `secrets`、日志采集未开启或级别为 `None`，不代表无人访问；`creationTimestamp` 只反映对象创建时间，不能证明实际凭据轮换时间（ESO/SOPS 更新可能保留对象）；`.sops.yaml` 存在不表示所有文件已加密；无 `lastSynced` 可能是 ESO 未运行 ｜ 对应事件与日志字段：K8s 审计 `<AUDIT_LOG>`（`kind: Event`、`auditID`、`stage`、`verb`、`requestURI`、`user.username`、`user.groups`、`sourceIPs`、`userAgent`、`objectRef.resource`=`secrets`、`objectRef.namespace`、`objectRef.name`、`responseStatus.code`、`annotations.authorization.k8s.io/decision`、`requestReceivedTimestamp`）；ESO 控制器日志 `<LOG_PATH>`；SOPS 文件 `sops` 元数据（`age`/`kms`/`lastmodified`/`mac`）；Sealed Secrets 控制器日志与封存密钥 Secret 元数据；KMS 审计 `Decrypt`/`GenerateDataKey` ｜ 来源与许可：External Secrets Operator 文档、Sealed Secrets 文档与仓库、SOPS 文档与仓库、Kubernetes 审计文档；自写脚本与检查表 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-134`，补充库内 [Kubernetes 相关检查材料]（`B-K8S-02`）与 [令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)（`B-CRY-07`），并衔接 [Vault 机制与审计事件](Vault机制与审计事件.md)。K8s 审计字段与 CRD 版本以集群版本和官方文档核对（写卡时核对），未运行真实集群命令。

## 适用系统与版本

- **External Secrets Operator（ESO）**：
  - 通过 `SecretStore`/`ClusterSecretStore` 连接外部密钥后端（Vault、AWS Secrets Manager、GCP Secret Manager、Azure Key Vault 等），用 `ExternalSecret` 定义要同步的密钥与目标 Secret。
  - 关键字段：`spec.secretStoreRef.name/kind`、`spec.refreshInterval`（ESO 轮询/同步间隔）、`spec.target.name`、`spec.target.creationPolicy`（`Owner` 为 ESO 拥有并更新 Secret；`Merge`/`None` 语义不同，需核对版本）、`spec.data[].secretKey`、`remoteRef.key`/`property`/`version`/`decodingStrategy`、`spec.dataFrom[]`；`v1beta1`/`v1` API 版本随 ESO 版本变化，以 CRD 为准。
  - 轮换机制：后端密钥更新后，ESO 在下次协调（受 `refreshInterval` 与控制器重同步影响）更新目标 Secret；应用必须以文件挂载/重载或重启消费新值，环境变量注入方式不会自动刷新；`creationPolicy: Owner` 下手工修改 Secret 会被覆盖，需纳入变更管理。
  - 观测：ESO 控制器日志与指标（同步成功/失败、重试次数、`ExternalSecret` 状态 `SecretSynced`/`SecretNotSynced`、`status.conditions[].reason`、`lastTransitionTime`；指标名以版本文档核对，如 `externalsecret_sync_calls_total`、`externalsecret_status_condition`，写卡时核对）。
- **Bitnami Sealed Secrets**：
  - 控制器在集群内生成非对称封存密钥对（私钥保存在控制平面命名空间的 Secret，如 `kube-system/sealed-secrets-key...`，需加密/备份），`kubeseal` 用公钥证书把 `Secret` 加密为 `SealedSecret`（`apiVersion: bitnami.com/v1alpha1`，`spec.encryptedData`/`spec.encryptedData` base64 密文、`spec.template` 定义生成 Secret 的元数据）。只有控制器能解密还原为 Secret。
  - 作用域：`strict`（默认，绑定名称与命名空间）、`namespace-wide`、`cluster-wide`；`--scope` 与命名/迁移策略相关。**`SealedSecret` 密文可安全提交 Git 的前提是私钥不泄露且作用域与命名空间约束正确**；私钥泄露或作用域过宽时需立即轮换封存密钥并重新封装全部对象。
  - 续期与重封装：控制器按 `--key-renew-period`（默认约 30 天，按版本核对）生成新封存密钥，旧密钥保留用于解密已有对象；需周期性 `kubeseal --re-encrypt` 将 `SealedSecret` 改为用新证书封装；`kubeseal --cert <CERT_FILE>` 支持离线/CI 使用公钥证书（证书本身公开，校验来源与指纹）。备份私钥 Secret 供灾难恢复，备份介质需加密。
- **Mozilla SOPS**：
  - 用 KMS/age/PGP/GCP KMS/Azure Key Vault/HashiCorp Vault 等主密钥封装数据密钥（file data key），仅加密匹配规则的字段/值，未加密的 metadata 保留可读；`sops` 元数据段记录接收者、`lastmodified`、`mac` 与版本等；**私有主密钥不进入仓库**，加密后的文件可提交 Git。
  - `.sops.yaml` 创建规则：`creation_rules[].path_regex`、`encrypted_regex`（如 `^(data|stringData)$`）、`unencrypted_regex`/`encrypted_suffix`、`age`/`kms`/`pgp`/`gcp_kms`/`azure_keyvault`/`hc_vault` 接收者，`groups` 支持多接收者与 `threshold`（需要 N 个主密钥才能解密）；`--config <SOPS_CONFIG>` 可显式指定配置。
  - 轮换与权限变更：增删接收者后执行 `sops updatekeys <FILE>` 重封装数据密钥（需要能解密的权限）；如怀疑数据密钥泄露需轮换数据密钥（按版本工具能力重加密/重新生成文件，命令以 `sops --help` 核对），并轮换底层凭据本身。`sops -d` 会解密到内存/文件，检查卡禁止在共享终端输出明文。
- **K8s Secret 与轮换基线**（阈值可按组织风险调整，记录在基线文件 `<ROTATION_BASELINE>`）：
  - Secret 类型与风险：`Opaque`（通用）、`kubernetes.io/tls`（TLS 证书/私钥）、`kubernetes.io/dockerconfigjson`（镜像仓库凭据）、`kubernetes.io/service-account-token`（长期 SA token，优先使用 Bound ServiceAccount Token/投射卷短时令牌）、`kubernetes.io/basic-auth` 等。
  - 建议基线（示例，非 Kubernetes 强制）：应用凭据 Secret 轮换周期 `<= 90 天`；高权限/云访问密钥 `<= 30 天` 或使用短期动态凭据；TLS 证书按有效期前置续期（如剩余 `<= 30 天` 告警）；ESO `refreshInterval` 与后端凭据 TTL 匹配（如 `<= 1h` 或按后端最大 TTL 的 1/2）；Sealed Secrets 封存密钥续期 `<= 30 天` 且新证书在 7 天内完成重封装；SOPS 接收者变更后 7 天内完成 `updatekeys`；K8s SA 使用 Bound Token（默认 1h，按版本核对）；审计策略对 `secrets` 至少 `Metadata` 且 `RequestResponse` 禁止（避免日志落明文 Secret 数据）。
  - ServiceAccount token 自 Kubernetes 1.24 起不再自动为每个 SA 创建长期 Secret token；BoundServiceAccountTokenVolume 默认启用，令牌有 `exp` 与 audience；旧版长期 token Secret 应清理（按集群版本核对）。

## 权限与前提

- Kubernetes RBAC：需要对 `externalsecrets`、`sealedsecrets`、`secrets`（仅 metadata）、`events` 的只读权限；**不要**用 cluster-admin 长期运行检查；**不要** `kubectl get secret -o yaml/json` 输出 `data` 字段到终端或日志，本卡使用 `jsonpath`/`-o custom-columns` 只取元数据。
- 审计日志：读取控制平面审计日志文件 `<AUDIT_LOG>` 或日志平台索引，需只读权限；若审计日志含 `RequestResponse` 且涉及 Secret 创建/更新，其中可能包含 Secret `data` 明文，需按高敏感证据处理并限制访问，建议审计策略对 `secrets` 使用 `Metadata` 或在日志管道中脱敏。
- 不执行：`kubectl create/apply/delete`、`kubeseal` 生成新文件（严格只读检查，不写 `<NEW_SEALED_YAML>` 到仓库）、`sops -d`/`sops updatekeys`/任何修改 `.sops.yaml` 或 Secret 的操作、`kubectl rollout restart`。
- 占位符：`<AUDIT_LOG>`、`<K8S_SECRET_META_JSONL>`、`<ROTATION_BASELINE>`、`<OUTPUT_JSON>`、`<NAMESPACE>`、`<SECRET_NAME>`、`<ES_NAME>`、`<SEALED_NAME>`、`<SOPS_FILE>`、`<SOPS_CONFIG>`、`<CERT_FILE>`、`<KUBECONFIG>`、`<LOG_PATH>`、`<EVENT_ID>`、`<USER>`、`<HOSTNAME>`。

## 完整命令

1. 版本与配置只读查看（不修改集群/文件）：

```bash
# 工具与集群版本
kubectl version --short 2>/dev/null | head -n 5
kubeseal --version 2>/dev/null
sops --version 2>/dev/null

# ESO：列出所有 ExternalSecret 及同步状态（只取状态与时间，不取 data）
kubectl get externalsecrets.external-secrets.io -A -o json 2>/dev/null | \
  jq -r '.items[] | [.metadata.namespace, .metadata.name, (.spec.refreshInterval // ""),
          (.spec.secretStoreRef.kind // ""), (.spec.secretStoreRef.name // ""),
          (.spec.target.name // ""), (.spec.target.creationPolicy // ""),
          (.status.conditions // [] | map(.type + "=" + (.status // "") + ":" + (.reason // "")) | join(";")),
          (.status.lastSyncTime // .status.refreshTime // "")] | @tsv'

# ESO 配置/存储定义字段（只读）
kubectl get secretstores.external-secrets.io,clustersecretstores.external-secrets.io -A -o yaml 2>/dev/null \
  | grep -n -E 'kind:|name:|namespace:|provider:|refreshInterval|creationPolicy|decodingStrategy' | head -n 120

# Sealed Secrets：列表与作用域/模板元数据（不输出加密值）
kubectl get sealedsecrets.bitnami.com -A -o json 2>/dev/null | \
  jq -r '.items[] | [.metadata.namespace, .metadata.name, (.spec.template.metadata.name // ""),
          (.spec.template.type // ""), ((.spec.encryptedData // {}) | keys | join(","))] | @tsv'
kubectl get secrets -n kube-system -l sealedsecrets.bitnami.com/sealed-secrets-key -o name 2>/dev/null

# Secret 元数据与年龄（只取元数据，不读取 data；type/creationTimestamp/annotations 可判断来源）
kubectl get secrets -A -o json 2>/dev/null | \
  jq -r '.items[] | [.metadata.namespace, .metadata.name, .type,
          (.metadata.creationTimestamp // ""),
          ((.metadata.annotations // {}) | to_entries | map(.key + "=" + .value) | join(";") | .[0:160]),
          ((.metadata.labels // {}) | to_entries | map(.key + "=" + .value) | join(";") | .[0:120])] | @tsv' \
  | head -n 200

# SOPS 配置与加密文件元数据只读检查（不解密文件正文）
grep -n -E 'creation_rules|path_regex|encrypted_regex|unencrypted_regex|age:|kms:|pgp:|gcp_kms:|azure_keyvault:|hc_vault:|groups:|threshold:' <SOPS_CONFIG> 2>/dev/null | head -n 120
grep -n -E '^sops:|lastmodified|mac:|age:|kms:|pgp:|gcp_kms:|azure_keyvault:|hc_vault:|version:' <SOPS_FILE> 2>/dev/null | head -n 40
```

2. 从 Kubernetes 导出的 Secret 元数据 JSONL 离线核对年龄与轮换基线。保存为 `<SECRET_ROTATE_CHECK>`，命令 `python <SECRET_ROTATE_CHECK> <K8S_SECRET_META_JSONL> <ROTATION_BASELINE> <OUTPUT_JSON>`：

```bash
python3 - <K8S_SECRET_META_JSONL> <ROTATION_BASELINE> <OUTPUT_JSON> <<'PY'
# k8s_secret_rotation_check.py：基于元数据核对 Secret 年龄、ESO 同步、SealedSecret/SA token 轮换线索
import json, sys
from datetime import datetime, timezone, timedelta

def parse_dt(s):
    if not s:
        return None
    try:
        # 兼容 Go 风格时间戳（2026-12-24T00:00:00Z）
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def main(meta_path, baseline_path, out_path):
    with open(baseline_path, encoding="utf-8") as fh:
        baseline = json.load(fh)
    max_age_days = int(baseline.get("secret_max_age_days", 90))
    high_risk_days = int(baseline.get("high_risk_secret_max_age_days", 30))
    now = datetime.now(timezone.utc)
    over_age, soon_expiry, source_missing, legacy_sa = [], [], [], []
    type_counts = {}
    rows, bad = [], 0
    with open(meta_path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    for r in rows:
        ns, name = str(r.get("namespace", "")), str(r.get("name", ""))
        typ = str(r.get("type", "") or "Opaque")
        type_counts[typ] = type_counts.get(typ, 0) + 1
        created = parse_dt(r.get("creationTimestamp"))
        labels = " ".join(f"{k}={v}" for k, v in (r.get("labels") or {}).items())
        annotations = " ".join(f"{k}={v}" for k, v in (r.get("annotations") or {}).items())
        # 判断是否由 ESO/SealedSecrets 管理（标签/注解/ownerReferences 以实际版本字段核对）
        managed = r.get("managedBy") or ""
        if not managed:
            if "external-secrets.io" in labels or "external-secrets.io" in annotations:
                managed = "eso"
            elif "sealedsecrets.bitnami.com" in labels or "sealedsecrets.bitnami.com" in annotations:
                managed = "sealed-secrets"
        if typ == "kubernetes.io/service-account-token":
            legacy_sa.append({"namespace": ns, "name": name, "type": typ,
                              "note": "legacy_sa_token_check_k8s_version"})
        if created:
            age_days = (now - created).total_seconds() / 86400
            limit = high_risk_days if typ in ("kubernetes.io/dockerconfigjson", "kubernetes.io/service-account-token") else max_age_days
            if age_days > limit:
                over_age.append({"namespace": ns, "name": name, "type": typ,
                                 "age_days": round(age_days, 1), "limit_days": limit})
            if typ == "kubernetes.io/tls" and r.get("notAfter"):
                na = parse_dt(r.get("notAfter"))
                if na and na - now < timedelta(days=30):
                    soon_expiry.append({"namespace": ns, "name": name, "notAfter": r.get("notAfter")})
        else:
            soon_expiry.append({"namespace": ns, "name": name, "issue": "missing_creationTimestamp"})
        # ESO 同步失败字段（从导出元数据 JSONL 的 status 归一化而来）
        if managed == "eso" and str(r.get("sync_status", "")).lower() in ("false", "failed", "notsynced", "error"):
            source_missing.append({"namespace": ns, "name": name, "reason": r.get("sync_reason", "")})
        # 非 ESO/SealedSecret/K8s 系统自动管理且无轮换元数据的长期 Secret 只列为线索
    result = {
        "rows": len(rows), "malformed_lines": bad,
        "type_counts": type_counts,
        "over_age": over_age[:50],
        "tls_or_timestamp_issues": soon_expiry[:30],
        "eso_sync_failures": source_missing[:30],
        "legacy_service_account_tokens": legacy_sa[:30],
        "baseline": {"secret_max_age_days": max_age_days, "high_risk_secret_max_age_days": high_risk_days},
        "note": "creationTimestamp may reflect re-creation rather than credential rotation; verify with backend/KMS audit",
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: python k8s_secret_rotation_check.py <K8S_SECRET_META_JSONL> <ROTATION_BASELINE> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3])
PY
```

参数就地说明：`K8S_SECRET_META_JSONL` 可从 `kubectl get secrets -A -o json` 用 `jq` 转成每行元数据（禁止包含 `data` 字段）；`notAfter` 需由导出脚本从 TLS 证书解析或来自证书管理元数据，原生 Secret metadata 无该字段；脚本按 `creationTimestamp` 近似对象年龄，ESO/SOPS 轮换可能更新 Secret 而不重建对象，应结合后端审计事件判断实际凭据轮换。

3. Kubernetes 审计日志中检索 `secrets` 访问（只读 `jq`，不在输出中打印 Secret 内容）：

```bash
# 1) 非系统主体对 secrets 的 get/list/watch，关注大范围 list 与异常 ServiceAccount
jq -c '
  select(.objectRef.resource == "secrets") |
  select(.user.username | test("^system:(kube-|node)|^system:serviceaccount:kube-system:") | not) |
  select(.verb == "get" or .verb == "list" or .verb == "watch") |
  {time:.requestReceivedTimestamp, stage, verb, user:.user.username, groups:.user.groups,
   ns:.objectRef.namespace, name:.objectRef.name, sourceIPs, code:.responseStatus.code,
   userAgent, uri:.requestURI}
' <AUDIT_LOG> | head -n 100

# 2) secrets 写入/删除/提权类操作（create/update/patch/delete），以及 authorization 拒绝
jq -c '
  select(.objectRef.resource == "secrets") |
  select((.verb | IN("create","update","patch","delete","deletecollection")) or
         (.responseStatus.code // 200) >= 400) |
  {time:.requestReceivedTimestamp, verb, user:.user.username, ns:.objectRef.namespace,
   name:.objectRef.name, code:.responseStatus.code,
   decision:(.annotations["authorization.k8s.io/decision"] // ""),
   sourceIPs, userAgent}
' <AUDIT_LOG> | tail -n 80

# 3) 检查审计策略本身是否把 secrets 设为 RequestResponse（可能把 Secret data 写入审计日志）
grep -n -A8 -B2 -iE 'secrets|requestResponse|omitStages' <AUDIT_POLICY_FILE> 2>/dev/null | head -n 120
```

## 预期输出或字段样例

`ExternalSecret` 状态合成样例（表格化）：

```text
<NAMESPACE>  <ES_NAME>  1h  SecretStore  <STORE_NAME>  <SECRET_NAME>  Owner  Ready=True:SecretSynced  2026-12-24T04:00:00Z
<NAMESPACE>  <ES_NAME_2> 1h SecretStore  <STORE_NAME>  <SECRET_NAME_2> Owner Ready=False:SecretNotSynced 2026-12-24T04:10:00Z
```

合成审计事件（`Metadata` 级，无 Secret data）：

```json
{"type":"audit.k8s.io/v1","auditID":"<AUDIT_ID>","stage":"ResponseComplete","requestURI":"/api/v1/namespaces/<NAMESPACE>/secrets","verb":"list","user":{"username":"system:serviceaccount:<NAMESPACE>:<SA_NAME>","groups":["system:serviceaccounts","system:authenticated"]},"sourceIPs":["10.0.0.12"],"userAgent":"<USER_AGENT>","objectRef":{"resource":"secrets","apiVersion":"v1","namespace":"<NAMESPACE>"},"responseStatus":{"code":200},"requestReceivedTimestamp":"2026-12-24T04:00:00Z","stageTimestamp":"2026-12-24T04:00:00.100Z","annotations":{"authorization.k8s.io/decision":"allow"}}
```

离线轮换检查合成输出：

```json
{
  "rows": 85,
  "malformed_lines": 0,
  "type_counts": {"Opaque": 62, "kubernetes.io/tls": 4, "kubernetes.io/dockerconfigjson": 3, "kubernetes.io/service-account-token": 1},
  "over_age": [{"namespace": "<NAMESPACE>", "name": "<SECRET_NAME>", "type": "kubernetes.io/dockerconfigjson", "age_days": 412.3, "limit_days": 30}],
  "tls_or_timestamp_issues": [{"namespace": "<NAMESPACE>", "name": "<TLS_SECRET>", "notAfter": "2027-01-05T00:00:00Z"}],
  "eso_sync_failures": [{"namespace": "<NAMESPACE>", "name": "<SECRET_NAME_2>", "reason": "SecretNotSynced"}],
  "legacy_service_account_tokens": [{"namespace": "<NAMESPACE>", "name": "<SA_TOKEN_SECRET>", "type": "kubernetes.io/service-account-token", "note": "legacy_sa_token_check_k8s_version"}],
  "baseline": {"secret_max_age_days": 90, "high_risk_secret_max_age_days": 30},
  "note": "creationTimestamp may reflect re-creation rather than credential rotation; verify with backend/KMS audit"
}
```

`SealedSecret` 对象列表样例：`<NAMESPACE>  <SEALED_NAME>  <SECRET_NAME>  Opaque  data`；若 `encryptedData` 为空或 `spec.template` 名称与目标不一致，需核对 `kubeseal` 作用域与模板。SOPS 文件元数据样例：`sops: lastmodified: 2026-12-24T...; mac: ENC[AES256_GCM,...]; kms/age: ...`，`sops` 顶层元数据本身不加密，不应包含明文密钥。

## 失败或空结果判据

- **`kubectl` 返回 `Forbidden`/`Unauthorized`**：RBAC 权限不足或 kubeconfig/凭据过期；不能把空列表当集群里没有 Secret。申请只读角色后重试，并记录未核实项。不要用 cluster-admin 或直接导出 Secret `data` 来「验证」。
- **审计日志无 `secrets` 事件**：可能审计策略未覆盖 `secrets`（`level: None` 或规则顺序被前序规则拦截）、控制平面未开启审计日志、采集器未转发、或时间窗选错。先核对 `AuditPolicy` 与 kube-apiserver `--audit-log-path`/`--audit-webhook-config-file`（以集群版本核对），不能据此认定无人访问 Secret。`watch` 类请求可能以长连接/较少事件形式出现，需结合 `requestURI` 与 `userAgent` 判断。
- **审计策略为 `RequestResponse` 且涉及 `secrets`**：如果审计日志已收集 `create/update/patch` 请求体中的 `data`，存在 Secret 明文落日志风险；应按证据处理（限制访问、评估泄露、轮换相应 Secret），并将 `secrets` 规则调整为 `Metadata`。不要只删日志而不轮换。
- **`over_age` 大量出现**：`creationTimestamp` 可能是对象创建/重建时间，ESO 同步更新 Secret 内容但对象创建时间不变（更新 `resourceVersion`、不重建）会显示「很老」但内容已轮换；SOPS 管理的 Secret 由部署器创建同理。需结合 ESO 同步日志/后端审计（Vault lease 签发、云 SM `GetSecretValue`/KMS `Decrypt`）、Git 提交记录与证书 `notAfter` 综合判断，属配置/观测缺口而非直接违规。
- **`eso_sync_failures`**：可能是后端暂时不可达、认证凭据过期、`remoteRef.key` 变更、命名空间/Store 不匹配或 `creationPolicy` 冲突；先看 `status.conditions` 与 ESO 控制器日志（`<LOG_PATH>`），失败期间应用可能继续使用旧值（需核对 TTL 与回退策略），不能简单判为无影响。
- **`legacy_service_account_tokens` 非空**：Kubernetes 1.24+ 默认不再为 SA 自动创建长期 token Secret，但手工创建或旧集群迁移对象可能存在；需按集群版本确认其是否仍被挂载/使用并清理，升级前不能盲目删除（可能影响未迁移工作负载）。
- **`SealedSecrets` 封存密钥续期/重封装**：`kubectl get secrets -l sealedsecrets.bitnami.com/sealed-secrets-key` 未见任何密钥或只有一把很旧的密钥，需核对控制器是否运行/存于其他命名空间；封存密钥私钥丢失会导致无法解密已有 SealedSecret，必须先确认备份可用再操作。`kubeseal --re-encrypt` 失败可能因本地无控制器访问或证书不匹配，需核对 `--cert` 与作用域。
- **SOPS `updatekeys` 失败**：常见于当前操作者缺少旧主密钥权限、KMS 访问被拒、`--config` 路径不对或 `encrypted_regex` 变更；先检查 `.sops.yaml` 与实际文件 `sops` 元数据，不要为解密而临时开放主密钥给所有人。若文件只有 `sops` 元数据但正文未加密（例如配置错误只加密了注释），应视为明文泄露风险并按凭据轮换流程处理。
- **版本差异**：ESO 的 CRD API 版本（`v1beta1`/`v1`）与字段随版本变化；Sealed Secrets 默认作用域与续期参数、SOPS 的加密规则字段与 `updatekeys` 行为以安装版本 `--help`/官方文档核对；Kubernetes 审计字段版本为 `audit.k8s.io/v1`，旧版本事件格式可能不同。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| K8s 审计 `<AUDIT_LOG>` | `kind`、`auditID`、`stage`、`verb`、`requestURI`、`user.username`、`user.groups`、`user.uid`、`sourceIPs`、`userAgent`、`objectRef.resource`=`secrets`、`objectRef.namespace`、`objectRef.name`、`responseStatus.code`、`annotations.authorization.k8s.io/decision`、`requestReceivedTimestamp`、`stageTimestamp` | 检测未授权/异常 `get/list/watch` 与 Secret 写入删除 | 对 `secrets` 使用 `Metadata` 级，避免 `RequestResponse` 把 `data` 落日志；`list` 无 `name` 但可跨命名空间枚举需重点关注；`system:kube-*` 系统组件需白名单并审查白名单变更 |
| ESO 控制器日志/状态 `<LOG_PATH>` | `ExternalSecret` 名称/命名空间、`secretStoreRef`、`refreshInterval`、`sync_status`、`reason`（`SecretSynced`/`SecretNotSynced`）、`lastSyncTime`、`error`、重试次数 | 核对同步是否持续、错误原因、密钥后端访问 | 日志不打印 secret 值；指标/告警需与后端审计关联；关注 `refreshInterval` 被人为调大绕过轮换 |
| Sealed Secrets 控制器日志与封存密钥 | 控制器版本、`--key-renew-period`、封存密钥 Secret 名称/创建时间/标签、解密失败事件（`sealedsecret` 错误） | 核对封存密钥续期、备份与解密失败异常 | 封存密钥私钥高度敏感，只记录名称/时间；解密失败大量出现可能是作用域/命名空间迁移或篡改；备份加密并限制访问 |
| SOPS 文件与 Git 元数据 | 文件路径、`sops.lastmodified`、`sops.mac`、接收者（`age`/`kms`/`pgp` 公钥 ID 或 key ARN 脱敏）、`version`、`.sops.yaml` 规则变更提交 | 核对加密覆盖范围、接收者变更与过期未重封装 | 仓库只存加密文件；`sops` 元数据不含明文主密钥；接收者列表可能含云账号/资源 ID，公开材料中脱敏 |
| 云 KMS / Vault / 外部后端审计 | KMS `Decrypt`/`GenerateDataKey`/`ReEncrypt` 事件；Vault 审计 `secret/data/*` 读取、`database/creds/*` lease；云 Secrets Manager `GetSecretValue` | 证明实际凭据轮换/取用以及谁读取了 Secret | 与 K8s 审计、ESO 日志通过时间与身份关联；Secret 值绝不出现在日志字段中 |
| K8s Secret 元数据导出 `<K8S_SECRET_META_JSONL>` | `namespace`、`name`、`type`、`creationTimestamp`、`labels`、`annotations`、`managedBy`、`sync_status`、`notAfter`（TLS 元数据） | 资产盘点、超龄与来源标记、审计关联 | 不包含 `data`/`stringData`；导出到本地受控目录并限制访问 |

检测规则方向（静态摘录级，未实测）：(1) 非白名单主体（非系统控制器/非授权 SA）在短时间大量 `list/get secrets`，尤其跨命名空间或伴随 `userAgent` 异常；(2) 审计日志出现 `secrets` 的 `update/patch` 来自非 ESO/部署控制器主体，或 `creationPolicy: Owner` 的 Secret 被手工修改；(3) ESO 同步连续失败/`refreshInterval` 被加大、SealedSecret 解密失败突增、SOPS 接收者新增未在变更窗口；(4) 超龄高权限 Secret（镜像仓库凭据、云密钥、长期 SA token）与证书临近过期；(5) 审计策略对 `secrets` 设为 `RequestResponse` 或审计日志文件权限放宽。误报来源：集群初始化/节点join 时的合法 list、Operator 升级、Secret 对象重建、测试命名空间；规则需先配置白名单并按环境校准。

## 来源与许可

- Kubernetes 文档：Audit（审计策略、`audit.k8s.io/v1` Event 字段、`RequestResponse` 与敏感数据提示）、Secret、ServiceAccount Token、RBAC（<https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/>、<https://kubernetes.io/docs/concepts/security/secrets-good-practices/>，CC BY 4.0 文档许可；具体版本差异按集群版本文档核对）。
- External Secrets Operator：文档与仓库（<https://external-secrets.io/>、<https://github.com/external-secrets/external-secrets>，Apache-2.0；CRD 字段与版本 `v0.10.5` 对应文档，实际以部署版本为准）。
- Bitnami Sealed Secrets：文档与仓库（<https://github.com/bitnami-labs/sealed-secrets>，Apache-2.0；`kubeseal` 作用域、密钥续期参数与版本示例 `v0.27.2` 以实际版本核对）。
- Mozilla SOPS：文档与仓库（<https://github.com/getsops/sops>，MPL-2.0；`.sops.yaml` 字段、`updatekeys`/加密规则以 `3.9.x` 版本 `--help` 与文档核对）。
- 库内关联：[Vault 机制与审计事件](Vault机制与审计事件.md)、[日志脱敏字段与规则](日志脱敏字段与规则.md)、[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)、[PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)。
- 版本与取得时间：2026-12-24；未连接真实 Kubernetes 集群/ESO/Sealed Secrets/SOPS，未执行 `kubectl`/`kubeseal`/`sops`；版本、CRD 与命令选项以部署环境核对。
- 许可：本卡自写正文、基线示例与 Python 脚本采用 MIT；Kubernetes/ESO/Sealed Secrets/SOPS 文档与代码遵守各自许可。适用条件：授权范围内集群 Secret 资产自查、轮换基线与审计检测规则设计，不构成安全合规结论。
- 证据状态：文档核对
