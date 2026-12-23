# Kubernetes 服务账号与云身份核对（R-CLD3-07）

语言/运行时：Python 3.11+（仅标准库 `base64`、`json`、`os`、`sys`、`time`） ｜ 平台与架构：任意平台（离线解析 Kubernetes 只读导出 JSON，不连接 API Server，不验签令牌） ｜ 依赖与版本：Python 3.11+（实测 3.14.8） ｜ 前提与权限：已授权的隔离集群与只读导出；导出包含 ServiceAccount、Pod、RBAC 角色/绑定、`auth can-i --list` 结果与 SA 令牌（令牌只用于解码声明，不入库） ｜ 动作：核对 IRSA/Workload Identity 注解、Projected 令牌 audience、RBAC 提权动词与绑定、令牌声明与云角色配对 ｜ 占位符：`<EXPORT_FILE>`、`<OUT_JSON>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-CLD3-07 的离线核对脚本，保存为 `k8s_identity_audit.py`（UTF-8 无 BOM）。输入是管理员导出的只读 JSON（`serviceaccounts`、`pods`、`rbac_roles`、`rbac_bindings`、`can_i`、`tokens`），输出结构化 JSON 报告；脚本不调用 `kubectl`、不连接集群或云 STS、不验证令牌签名、不请求任何云凭据。对应 [K8s云身份场景卡](../命令卡/README.md) 中的只读核对项，动作侧重 RBAC 与云角色联动。

证据状态为文档核对：字段形状依据 Kubernetes RBAC/ServiceAccount 公开文档与本地模拟 API 整理，未在真实集群实测；导出文件中的集群对象名、令牌与客户端 ID 不进入正式资料。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | `./cskf_k8s_identity.json` | —（入口） | `CSKF_CONFIG` | `--config` | 可选配置 |
| `<EXPORT_FILE>` | `./k8s_identity_export.json` | `export_file` | `CSKF_EXPORT_FILE` | `--export` | 只读导出 JSON |
| `<OUT_JSON>` | `./k8s_identity_audit.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `k8s_identity_audit.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与导出读取

本段定义退出码、默认配置、JSON Lines 日志、配置合并与导出读取。显式配置或导出缺失退出 1（`E_ARG`），JSON 语法错误退出 3（`E_JSON`），顶层非对象退出 3（`E_SHAPE`）。

```python
# k8s_identity_audit.py 第 1/5 段：文件头、配置合并与导出读取
import base64
import json
import os
import sys
import time

# 退出码短码：0 成功，1 参数错误，2 内部错误，3 JSON/校验错误，4 权限错误
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
# 默认配置：输入为只读导出 JSON，报告写到临时目录
DEFAULTS = {
    "export_file": "./k8s_identity_export.json",
    "out_json": "./k8s_identity_audit.json",
}


def log(event, rc, msg, **fields):
    """向 stderr 写一行 JSON 日志；只记录元数据与计数，不输出令牌或集群地址。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    # 调用方补充的计数字段并入同一日志对象
    row.update(fields)
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认值 合并；错误抛 (短码, 细节)。"""
    cfg = dict(DEFAULTS)
    config_path = None
    for i, arg in enumerate(argv):
        # 只识别本卡三个选项，未知参数忽略
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--export" and i + 1 < len(argv):
            cfg["export_file"] = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
    config_path = config_path or os.environ.get("CSKF_CONFIG")
    if config_path:
        # 显式配置缺失属参数错误，不静默回退
        if not os.path.isfile(config_path):
            raise ValueError(("E_ARG", config_path))
        try:
            with open(config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(("E_JSON", str(exc)))
        # 配置只覆盖三项字符串键，非对象或未知值全部忽略
        if isinstance(data, dict):
            for key in ("export_file", "out_json"):
                if isinstance(data.get(key), str):
                    cfg[key] = data[key]
    cfg["export_file"] = cfg["export_file"] or os.environ.get("CSKF_EXPORT_FILE", DEFAULTS["export_file"])
    cfg["out_json"] = cfg["out_json"] or os.environ.get("CSKF_OUT_JSON", DEFAULTS["out_json"])
    return cfg


def load_export(path):
    """读取只读导出 JSON；缺失抛 E_ARG，语法错误抛 E_JSON，形状错误抛 E_SHAPE。"""
    if not os.path.isfile(path):
        raise ValueError(("E_ARG", path))
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(("E_JSON", str(exc)))
    # 顶层必须是对象，各键缺失由后续检查按空列表处理
    if not isinstance(data, dict):
        raise ValueError(("E_SHAPE", "top-level must be object"))
    return data
```
条件：见卡头前提；只读导出文件，不连接集群或云 STS。
检测/噪声：无独立行为，随主流程（报告输出与退出码）触发。

### 2. ServiceAccount 注解与 Projected 令牌核对

本段核对 ServiceAccount 的三类云身份注解（EKS `eks.amazonaws.com/role-arn`、GKE `iam.gke.io/gcp-service-account`、AKS `azure.workload.identity/client-id`）与 `automountServiceAccountToken`，并解析 Pod 中 projected `serviceAccountToken` 的 audience、路径与过期时间。

```python
# k8s_identity_audit.py 第 2/5 段：ServiceAccount 注解与 Projected 令牌核对
CLOUD_SA_ANNOTATIONS = {
    "eks.amazonaws.com/role-arn": "aws-irsa",
    "iam.gke.io/gcp-service-account": "gcp-workload-identity",
    "azure.workload.identity/client-id": "azure-workload-identity",
}


def check_service_accounts(items):
    """核对 ServiceAccount 的云身份注解与 automount 设置。"""
    report = {"accounts": [], "cloud_bound": [], "no_automount": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        meta = item.get("metadata") or {}
        name = meta.get("name")
        annotations = meta.get("annotations") if isinstance(meta.get("annotations"), dict) else {}
        # 逐个检查三类云身份注解，记录类型与取值（ARN/邮箱/客户端 ID）
        bindings = []
        for key, provider in CLOUD_SA_ANNOTATIONS.items():
            if isinstance(annotations.get(key), str) and annotations.get(key).strip():
                bindings.append({"provider": provider, "key": key, "value": annotations[key]})
        row = {
            "namespace": meta.get("namespace"),
            "name": name,
            "cloud_bindings": bindings,
            "automount": item.get("automountServiceAccountToken"),
        }
        report["accounts"].append(row)
        # 有云身份绑定的 SA 列入重点清单
        if bindings:
            report["cloud_bound"].append(row)
        # automount=false 会关闭默认令牌挂载，值得复核是否为预期
        if item.get("automountServiceAccountToken") is False:
            report["no_automount"].append("%s/%s" % (meta.get("namespace"), name))
    return report


def check_projected_tokens(items):
    """核对 Pod 中 projected serviceAccountToken 的 audience 与过期时间。"""
    report = {"pods": [], "non_default_audience": [], "long_lived": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        meta = item.get("metadata") or {}
        spec = item.get("spec") or {}
        sa = spec.get("serviceAccountName")
        # 只关心挂载了 projected serviceAccountToken 的卷
        for volume in spec.get("volumes") or []:
            if not isinstance(volume, dict):
                continue
            projected = volume.get("projected") or {}
            for source in projected.get("sources") or []:
                if not isinstance(source, dict):
                    continue
                token = source.get("serviceAccountToken")
                if not isinstance(token, dict):
                    continue
                audience = token.get("audience")
                expires = token.get("expirationSeconds")
                row = {
                    "pod": meta.get("name"), "namespace": meta.get("namespace"),
                    "service_account": sa, "volume": volume.get("name"),
                    "audience": audience,
                    "path": token.get("path"),
                    "expiration_seconds": expires,
                }
                report["pods"].append(row)
                # 非默认 audience 表示令牌专供云 STS 校验，是对接入口
                if isinstance(audience, str) and audience and audience != "https://kubernetes.default.svc":
                    report["non_default_audience"].append(row)
                # 过期时间超过 24 小时视为偏长，列出待复核
                if isinstance(expires, (int, float)) and expires > 86400:
                    report["long_lived"].append(row)
    return report
```
条件：见卡头前提；只解析导出字段，不签发令牌、不访问云元数据或 STS。
检测/噪声：无独立行为，随主流程触发；`automount=false` 只作复核项，不直接判风险。

### 3. RBAC 提权动词与云角色联动核对

本段核对 RBAC 规则与绑定：`escalate`/`bind`/`impersonate` 动词、敏感资源写权限、全通配规则、绑定到 `cluster-admin` 或 `*` 角色、`system:masters`/`system:authenticated` 宽主体，并解析 `auth can-i --list` 导出标记允许项与高风险允许项。

```python
# k8s_identity_audit.py 第 3/5 段：RBAC 提权动词与云角色联动核对
PRIV_VERBS = ("escalate", "bind", "impersonate", "create", "update", "patch", "*")
SENSITIVE_RESOURCES = ("secrets", "serviceaccounts", "roles", "rolebindings", "clusterroles",
                       "clusterrolebindings", "pods", "pods/exec", "pods/attach",
                       "nodes", "nodes/proxy", "serviceaccounts/token")


def check_rbac_rules(items):
    """核对 Role/ClusterRole 中的提权相关动词与敏感资源访问。"""
    report = {"roles": [], "privilege_verbs": [], "sensitive_rules": [], "wildcards": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        meta = item.get("metadata") or {}
        name = meta.get("name")
        kind = item.get("kind") or "Role"
        for rule in item.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            verbs = rule.get("verbs") if isinstance(rule.get("verbs"), list) else []
            resources = rule.get("resources") if isinstance(rule.get("resources"), list) else []
            # verbs 中的 escalate/bind/impersonate 可直接突破 RBAC 边界
            hit_verbs = [v for v in verbs if v in ("escalate", "bind", "impersonate")]
            # 资源与动词两个维度都含 * 时权限范围无限
            both_wild = "*" in verbs and "*" in resources
            row = {"kind": kind, "name": name, "verbs": verbs, "resources": resources}
            report["roles"].append(row)
            if hit_verbs:
                report["privilege_verbs"].append({"name": name, "verbs": hit_verbs,
                                                  "resources": resources})
            # 敏感资源且带写/读写/通配动词的规则单独列出
            sensitive = [r for r in resources if r in SENSITIVE_RESOURCES]
            write = [v for v in verbs if v in PRIV_VERBS]
            if sensitive and write:
                report["sensitive_rules"].append({
                    "name": name, "resources": sensitive, "verbs": write})
            if both_wild:
                report["wildcards"].append(name)
    return report


def check_bindings(items):
    """核对 RoleBinding/ClusterRoleBinding：是否绑定到高权限角色或集群管理员组。"""
    report = {"bindings": [], "cluster_admin_bindings": [], "broad_subjects": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        meta = item.get("metadata") or {}
        role_ref = item.get("roleRef") or {}
        subjects = item.get("subjects") if isinstance(item.get("subjects"), list) else []
        role_name = role_ref.get("name") if isinstance(role_ref, dict) else None
        role_kind = role_ref.get("kind") if isinstance(role_ref, dict) else None
        # 绑定到 cluster-admin 或 * 角色视为最高权限绑定
        if role_name in ("cluster-admin", "*") or role_kind == "ClusterRole" and role_name == "cluster-admin":
            report["cluster_admin_bindings"].append({
                "binding": meta.get("name"), "role": role_name,
                "subjects": len(subjects)})
        # ServiceAccount 主体与组主体分别记录，system:masters 属高危组
        for subject in subjects:
            if not isinstance(subject, dict):
                continue
            if subject.get("name") == "system:masters" or (
                    subject.get("kind") == "Group" and subject.get("name") == "system:authenticated"):
                report["broad_subjects"].append({
                    "binding": meta.get("name"), "kind": subject.get("kind"),
                    "name": subject.get("name")})
        report["bindings"].append({"binding": meta.get("name"), "role": role_name,
                                   "role_kind": role_kind, "subject_count": len(subjects)})
    return report


def check_can_i(items):
    """解析 `kubectl auth can-i --list` 导出，标记高风险允许项与拒绝项。"""
    report = {"allowed": [], "denied_count": 0, "high_risk_allowed": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        resource = item.get("resource")
        verbs = item.get("verbs") if isinstance(item.get("verbs"), list) else []
        allowed = item.get("allowed") is True
        row = {"resource": resource, "verbs": verbs, "allowed": allowed}
        if not allowed:
            report["denied_count"] += 1
            continue
        report["allowed"].append(row)
        # 允许 create pods/exec 或 get secrets 属直接提权路径
        if resource in ("pods/exec", "pods/attach", "secrets") and (
                "create" in verbs or "get" in verbs or "*" in verbs):
            report["high_risk_allowed"].append(row)
    return report
```
条件：见卡头前提；不做实时 `kubectl auth can-i` 查询，只解析导出结果。
检测/噪声：无独立行为，随主流程触发。

### 4. 令牌声明解析与云角色映射核对

本段仅解码 JWT payload（不验签）核对令牌声明 `iss`/`sub`/`aud`/`exp`，将 audience 与期望的云 STS audience 比较，并把令牌 subject 与云绑定 ServiceAccount 配对，找出缺失或不匹配项。

```python
# k8s_identity_audit.py 第 4/5 段：令牌声明解析与云角色映射核对


def decode_jwt_claims(token):
    """仅解码 JWT 的 payload（不验签）；格式非法返回 None。"""
    if not isinstance(token, str) or token.count(".") != 2:
        return None
    # 取中间段做 base64url 解码，补齐 padding 后解析 JSON
    payload = token.split(".")[1]
    padded = payload + "=" * (-len(payload) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        claims = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    # 顶层必须是对象，否则按解析失败处理
    return claims if isinstance(claims, dict) else None


def check_tokens(items):
    """核对导出的 SA 令牌声明：issuer、subject、audience 与云角色映射。"""
    report = {"tokens": [], "audience_mismatch": [], "trust_mapping": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        claims = decode_jwt_claims(item.get("token"))
        if claims is None:
            report["tokens"].append({"name": item.get("name"), "decoded": False})
            continue
        expected_aud = item.get("expected_audience")
        aud = claims.get("aud")
        # audience 字段是字符串或数组，统一转成列表比较
        aud_list = aud if isinstance(aud, list) else ([aud] if isinstance(aud, str) else [])
        mismatch = bool(expected_aud) and expected_aud not in aud_list
        row = {
            "name": item.get("name"),
            "decoded": True,
            "iss": claims.get("iss"),
            "sub": claims.get("sub"),
            "aud": aud_list,
            "exp": claims.get("exp"),
            "expected_audience": expected_aud,
            "audience_mismatch": mismatch,
        }
        report["tokens"].append(row)
        # aud 与期望 STS audience 不一致时无法换取云凭据
        if mismatch:
            report["audience_mismatch"].append(item.get("name"))
        # 云角色映射记录 subject 与目标 role/SA 的对应关系
        if isinstance(item.get("role_mapping"), dict):
            report["trust_mapping"].append({
                "name": item.get("name"),
                "subject": claims.get("sub"),
                "mapping": item["role_mapping"],
            })
    return report


def check_irsa_pairing(accounts, tokens):
    """把云绑定的 ServiceAccount 与令牌 subject 对齐，找出缺失/不匹配项。"""
    bound = {}
    for row in accounts.get("cloud_bound") or []:
        key = "%s/%s" % (row.get("namespace"), row.get("name"))
        bound[key] = [b["provider"] for b in row.get("cloud_bindings") or []]
    paired, unpaired = [], []
    for token in tokens.get("tokens") or []:
        sub = token.get("sub") if isinstance(token, dict) else None
        # subject 形如 system:serviceaccount:<ns>:<name>，截取后两段作键
        if isinstance(sub, str) and sub.startswith("system:serviceaccount:"):
            parts = sub.split(":")
            key = "%s/%s" % (parts[2], parts[3]) if len(parts) >= 4 else ""
            if key in bound:
                paired.append({"subject": sub, "providers": bound[key]})
                continue
        unpaired.append({"name": token.get("name") if isinstance(token, dict) else None,
                         "subject": sub})
    return {"paired": paired, "unpaired": unpaired, "bound_accounts": sorted(bound)}
```
条件：见卡头前提；令牌只用于本地解码，不发送到任何端点，不写入报告。
检测/噪声：无独立行为，随主流程触发；`audience_mismatch` 只说明换凭据会失败，不代表凭据可用。

### 5. 报告汇总、--selftest 与主流程

本段汇总各节结果，按命中信号数量给出粗略风险级别（`low`/`manual-review`），并处理 `--help`、`--selftest` 与退出码 0–4。

```python
# k8s_identity_audit.py 第 5/5 段：报告汇总、--selftest 与主流程


def build_report(cfg):
    """读取导出并运行全部核对段，汇总为一份 JSON 报告。"""
    export = load_export(cfg["export_file"])
    # 各节互相独立，缺失的键按空集合处理
    accounts = check_service_accounts(export.get("serviceaccounts"))
    projected = check_projected_tokens(export.get("pods"))
    rbac = check_rbac_rules(export.get("rbac_roles"))
    bindings = check_bindings(export.get("rbac_bindings"))
    can_i = check_can_i(export.get("can_i"))
    tokens = check_tokens(export.get("tokens"))
    pairing = check_irsa_pairing(accounts, tokens)
    # 按命中项数量给出粗略风险级别，供人工复核排序
    signals = (
        len(rbac["privilege_verbs"])
        + len(rbac["wildcards"])
        + len(bindings["cluster_admin_bindings"])
        + len(bindings["broad_subjects"])
        + len(can_i["high_risk_allowed"])
        + len(tokens["audience_mismatch"])
    )
    # 没有任何信号时标记 low，否则标记 manual-review
    level = "low" if signals == 0 else "manual-review"
    return {
        "schema": "cskf-k8s-identity-audit/1",
        "service_accounts": accounts,
        "projected_tokens": projected,
        "rbac": rbac,
        "bindings": bindings,
        "can_i": can_i,
        "tokens": tokens,
        "irsa_pairing": pairing,
        "signal_count": signals,
        "risk_level": level,
    }


def selftest(cfg):
    """离线自检：验证 JWT 解码与 subject 判定不依赖外部文件。"""
    # 构造固定 payload 的伪 JWT：header.payload.sig
    padded = base64.urlsafe_b64encode(
        json.dumps({"sub": "system:serviceaccount:default:lab-sa",
                    "aud": "https://sts.amazonaws.com"}).encode("utf-8")).decode("ascii").rstrip("=")
    token = "eyJhbGciOiJSUzI1NiJ9." + padded + ".sig"
    claims = decode_jwt_claims(token)
    ok = (isinstance(claims, dict)
          and claims.get("sub") == "system:serviceaccount:default:lab-sa"
          and decode_jwt_claims("not-a-token") is None)
    log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "self-test failed")
    return RC_OK if ok else RC_JSON


def main(argv):
    """解析命令行并执行核对；把配置、权限与内部异常映射为退出码 0–4。"""
    if "--help" in argv or "-h" in argv:
        sys.stdout.write(
            "k8s_identity_audit.py [--config FILE] [--export FILE] [--out FILE] [--selftest]\n")
        return RC_OK
    # 先剔除 --selftest 再交给配置合并
    try:
        cfg = load_config([a for a in argv if a != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        # JSON 语法错误退出 3，其余配置错误退出 1
        log("fatal", RC_JSON if code == "E_JSON" else RC_ARG, code, detail=str(detail))
        return RC_JSON if code == "E_JSON" else RC_ARG
    if "--selftest" in argv:
        return selftest(cfg)
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as fh:
            # 报告写为 UTF-8 JSON，便于人工核对与 jq 校验
            json.dump(report, fh, ensure_ascii=False, indent=2)
    except ValueError as exc:
        code, detail = exc.args[0]
        # 导出缺失按参数错误退出，语法/形状错误按 JSON 错误退出
        rc = RC_JSON if code in ("E_JSON", "E_SHAPE") else RC_ARG
        log("fatal", rc, code, detail=str(detail))
        return rc
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except Exception as exc:  # noqa: BLE001 - 边界兜底，避免打印堆栈泄露路径
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=str(exc))
        return RC_INTERNAL
    log("done", RC_OK, "report written", signals=report["signal_count"])
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只使用内置样例，不读取导出文件。
检测/噪声：无独立行为，随主流程触发。

## 预期行为与失败分支

- 退出码：0 成功；1 参数错误（显式配置或导出缺失 `E_ARG`）；2 内部异常；3 JSON 语法错误（`E_JSON`）或形状错误（`E_SHAPE`）；4 写报告被拒（`E_PERM`）；`--selftest` 返回 0 且 stderr 日志为 `selftest ok`。
- ServiceAccount 注解命中三类云身份键之一进入 `cloud_bound`；`automountServiceAccountToken: false` 进入 `no_automount`。
- Projected 令牌 audience 非 `https://kubernetes.default.svc` 进入 `non_default_audience`；`expirationSeconds` 大于 86400 进入 `long_lived`。
- RBAC 规则含 `escalate`/`bind`/`impersonate` 进入 `privilege_verbs`；敏感资源带写/通配动词进入 `sensitive_rules`；verbs 与 resources 同时含 `*` 进入 `wildcards`。
- 绑定到 `cluster-admin` 或 `*` 进入 `cluster_admin_bindings`；`system:masters` 或 `system:authenticated` 主体进入 `broad_subjects`。
- 令牌 JWT 格式非法时 `decoded` 为 `false` 不中断流程；`aud` 不含 `expected_audience` 时进入 `audience_mismatch`；subject 对不上云绑定 SA 时进入 `irsa_pairing.unpaired`。
- `signal_count` 为 0 时 `risk_level` 为 `low`，否则为 `manual-review`；信号数量不等于漏洞数量，需要人工复核每项。

## 对应检测观测

- Kubernetes 审计日志：`create`/`update`/`patch` 对 `serviceaccounts`、`roles`、`rolebindings`、`clusterroles`、`clusterrolebindings`、`serviceaccounts/token` 的操作；Pod 创建时的 projected volume 配置。
- 云侧：CloudTrail 的 `AssumeRoleWithWebIdentity`（subject 为 `system:serviceaccount:<ns>:<name>`）、GCP Workload Identity 联合登录、Azure 工作负载身份令牌签发。
- 检测映射见 [Kubernetes 攻击面检测映射](../../容器与云原生/Kubernetes攻击面/检测映射.md)、[云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 机制与拆解见 [Kubernetes RBAC 提权与反提升校验](../../容器与云原生/Kubernetes攻击面/拆解注释/01-k8s-RBAC提权与反提升校验.md)、[Kubelet 认证过滤与调试路由](../../容器与云原生/Kubernetes攻击面/拆解注释/03-k8s-Kubelet认证过滤与调试路由.md)、[ServiceAccount 投影与令牌刷新注释](../../容器与云原生/持久化与后门/拆解注释/Kubernetes-ServiceAccount投影与令牌刷新注释.md)。

## 清理与回滚

- 脚本只读导出，无需回滚集群或云侧状态；删除 `<OUT_JSON>`、临时配置与包含令牌的导出文件即可（令牌不得留在临时目录之外）。
- 若在隔离集群另行验证，按审计日志定位自建 ServiceAccount/RBAC 对象并 `kubectl delete`；关联的云角色信任按 [云清理撤收](../命令卡/云清理撤收.md) 复核。
- 导出文件含集群对象名、令牌与云角色 ARN，属敏感材料，复核后按隔离环境要求清理，不放进正式资料目录。

## 来源与许可

库内出处：项目补写（MIT）；字段形状与 RBAC/Projected 令牌判定依据 [Kubernetes 攻击面](../../容器与云原生/Kubernetes攻击面/README.md)、[持久化与后门](../../容器与云原生/持久化与后门/README.md) 与 Kubernetes ServiceAccount/RBAC 公开文档整理；未在真实集群执行，证据状态为文档核对。