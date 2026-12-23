# 容器与 CI/CD 持久化核对（R-PERS-07）

语言/运行时：Python 3.11+（仅标准库 `json`、`os`、`sys`、`time`） ｜ 平台与架构：任意平台（离线解析 manifest 与平台导出 JSON，不调用集群或 API） ｜ 依赖与版本：Python 3.11+（实测 3.14.8） ｜ 前提与权限：已授权的隔离集群与 CI 平台的只读导出；导出文件放临时目录，不含真实令牌或私钥 ｜ 动作：核对 Kubernetes 准入 webhook、static Pod、RBAC 聚合与 ServiceAccount 令牌持久化、vSphere VIB、GitHub App/Deploy key/OIDC subject 约束、Runner 与 Job 持久化面，输出 JSON 报告 ｜ 占位符：`<EXPORT_DIR>`、`<OUT_JSON>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-PERS-07 的离线核对脚本，保存为 `container_ci_persist_audit.py`（UTF-8 无 BOM）。输入是管理员导出的只读 JSON 目录（`k8s_rbac.json`、`k8s_webhooks.json`、`k8s_pods.json`、`github_auth.json`、`ci_jobs.json`、`vsphere_vib.json`），输出结构化 JSON 报告；脚本不连接 API Server、GitHub 或 vCenter，不解析任何凭据值，只按字段结构输出存在性与约束线索。

覆盖面按 RED-HANDOFF 第 41 节：K8s 准入 webhook/static Pod/RBAC 聚合规则、vSphere VIB、GitHub App/Deploy key/OIDC subject、Runner 与 Job。证据状态为文档核对：对象字段依据公开 API 文档与库内供应链资料整理，未在集群或 CI 平台实测；导出文件中的真实标识不进入正式资料。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<EXPORT_DIR>` | `./exports` | `export_dir` | `CSKF_EXPORT_DIR` | `--export-dir` | 只读导出 JSON 目录 |
| `<OUT_JSON>` | `./container_ci_persist.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `container_ci_persist_audit.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与导出读取

本段定义配置合并、日志与统一的导出读取。导出文件按固定文件名约定识别；缺失记 `missing`，JSON 损坏记 `bad-json`，形状不符记 `bad-shape`，单个导出出错不影响其他段。

```python
# container_ci_persist_audit.py 第 1/5 段：文件头、配置合并与导出读取
import json
import os
import sys
import time

RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
DEFAULTS = {
    "export_dir": "./exports",
    "out_json": "./container_ci_persist.json",
}


def log(event, rc, msg, **fields):
    """一行 JSON 写到 stderr；字段只含元数据，不输出对象名。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    row.update(fields)                      # 调用方补充的计数字段
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认 合并；错误抛 ValueError 由 main 转换。"""
    cfg = dict(DEFAULTS)
    config_path = None
    for i, arg in enumerate(argv):
        # 仅识别本卡两个选项
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--export-dir" and i + 1 < len(argv):
            cfg["export_dir"] = argv[i + 1]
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
        if not isinstance(data, dict):
            raise ValueError(("E_JSON", "top level must be object"))
        for key in DEFAULTS:
            cfg[key] = data.get(key, cfg[key])   # 未知字段忽略
    for key, env in (("export_dir", "CSKF_EXPORT_DIR"),
                     ("out_json", "CSKF_OUT_JSON")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]       # 环境变量覆盖 JSON
    return cfg


def load_export(export_dir, name):
    """读取单个导出文件；返回 {"status", "items"}，缺失与坏 JSON 分别标记。"""
    path = os.path.join(export_dir, name)
    if not os.path.isfile(path):
        return {"file": name, "status": "missing", "items": []}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError:
        return {"file": name, "status": "bad-json", "items": []}
    # 顶层可以是列表，也可以是 {"items": [...]} 的 kube 列表包装
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("items", data.get("value", []))
    else:
        return {"file": name, "status": "bad-shape", "items": []}
    if not isinstance(items, list):
        return {"file": name, "status": "bad-shape", "items": []}
    return {"file": name, "status": "ok", "items": items}
```
条件：见卡头前提；只读本地导出文件与写 `stderr` 日志，不访问任何集群或 CI 平台。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；`stderr` 日志为程序自产记录。

### 2. Kubernetes 准入 webhook 与 static Pod

本段解析 webhook 配置（`validatingwebhookconfigurations`/`mutatingwebhookconfigurations` 导出）：记录每条 webhook 的 clientConfig 服务地址是否在集群内、`failurePolicy`、`sideEffects`、`namespaceSelector` 与规则数量；同时解析 `static-pod` 导出，列出节点 kubelet 落点上的 static Pod manifest 名称与容器镜像摘要。

```python
# container_ci_persist_audit.py 第 2/5 段：K8s 准入 webhook 与 static Pod 核对
def check_webhooks(items):
    """核对准入 webhook 的目标、失败策略与匹配范围。"""
    report = {"webhooks": 0, "in_cluster": [], "external": [], "ignore_on_error": []}
    for cfg in items:
        if not isinstance(cfg, dict):
            continue
        hooks = cfg.get("webhooks") or []
        for hook in hooks:
            if not isinstance(hook, dict):
                continue
            report["webhooks"] += 1
            client = hook.get("clientConfig") or {}
            svc = client.get("service") if isinstance(client, dict) else None
            # service 字段存在表示目标为集群内服务，否则多为外部 URL
            if isinstance(svc, dict):
                report["in_cluster"].append({
                    "config": cfg.get("metadata", {}).get("name"),
                    "service": svc.get("namespace", "") + "/" + str(svc.get("name", "")),
                    "side_effects": hook.get("sideEffects"),
                    "failure_policy": hook.get("failurePolicy"),
                    "rules": len(hook.get("rules") or [])})
            else:
                report["external"].append({
                    "config": cfg.get("metadata", {}).get("name"),
                    "url_present": bool(client.get("url") if isinstance(client, dict) else False),
                    "failure_policy": hook.get("failurePolicy")})
            # failurePolicy=Ignore 会让准入失败时放行，属于持久化绕过线索
            if hook.get("failurePolicy") == "Ignore":
                report["ignore_on_error"].append(cfg.get("metadata", {}).get("name"))
    return report


def check_static_pods(items):
    """核对 static Pod manifest：名称、容器数与镜像摘要数量。"""
    report = {"pods": []}
    for pod in items:
        if not isinstance(pod, dict):
            continue
        meta = pod.get("metadata") or {}
        spec = pod.get("spec") or {}
        containers = spec.get("containers") or [] if isinstance(spec, dict) else []
        # 记录容器镜像计数与是否带摘要，不输出完整镜像地址中的私有仓库路径
        images = [c.get("image") for c in containers if isinstance(c, dict) and c.get("image")]
        report["pods"].append({
            "name": meta.get("name") or pod.get("name"),
            "namespace": meta.get("namespace"),
            "node": spec.get("nodeName") if isinstance(spec, dict) else None,
            "containers": len(containers),
            "images_with_digest": sum(1 for img in images if "@sha256:" in str(img)),
            "host_network": bool(spec.get("hostNetwork")) if isinstance(spec, dict) else False,
            "host_pid": bool(spec.get("hostPID")) if isinstance(spec, dict) else False})
    return report
```
条件：见卡头前提；只解析离线导出，不调用 API Server，也不读取节点文件系统。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；导出需由管理员用 `kubectl get -o json` 预先取得。

### 3. K8s RBAC 聚合与服务账号令牌持久化面

本段核对 RBAC 导出：ClusterRole 的 `aggregationRule`（聚合规则会动态合并其他角色权限）、通配符规则、`system:auth-delegator` 等高权限绑定，以及 ServiceAccount 是否带有长期 Token Secret 或已绑定 `automountServiceAccountToken`。只输出线索名称。

```python
# container_ci_persist_audit.py 第 3/5 段：K8s RBAC 聚合与 SA 令牌核对
SENSITIVE_CLUSTERROLES = ("cluster-admin", "system:auth-delegator", "edit", "admin",
                          "system:kubelet-api-admin")


def check_rbac(items):
    """核对 ClusterRole 聚合、通配权限与敏感绑定。"""
    report = {"aggregated_roles": [], "wildcard_rules": [], "sensitive_bindings": []}
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind") or ""
        meta = item.get("metadata") or {}
        name = meta.get("name")
        # 聚合规则：ClusterRole 通过 label selector 动态获得控制器合并的权限
        if kind == "ClusterRole" and item.get("aggregationRule"):
            selectors = item["aggregationRule"].get("clusterRoleSelectors") or []
            report["aggregated_roles"].append({"role": name, "selectors": len(selectors)})
        # 规则含 * 资源或 * 动词时单独列出，便于对照聚合结果
        for rule in item.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            verbs = rule.get("verbs") or []
            resources = rule.get("resources") or []
            if "*" in verbs or "*" in resources:
                report["wildcard_rules"].append({
                    "role": name, "verbs": verbs, "resources": resources,
                    "api_groups": rule.get("apiGroups") or []})
        # 绑定到敏感 ClusterRole 或通配主体时列入敏感绑定
        role_ref = item.get("roleRef") or {}
        if isinstance(role_ref, dict) and role_ref.get("name") in SENSITIVE_CLUSTERROLES:
            subjects = item.get("subjects") or []
            report["sensitive_bindings"].append({
                "binding": name, "role": role_ref.get("name"),
                "subjects": [s.get("kind", "") + ":" + str(s.get("name")) for s in subjects
                             if isinstance(s, dict)][:10]})
    return report


def check_service_accounts(items):
    """核对 ServiceAccount 的长期令牌 Secret 绑定与挂载设置。"""
    report = {"accounts": 0, "token_secrets": [], "no_automount": []}
    for sa in items:
        if not isinstance(sa, dict):
            continue
        report["accounts"] += 1
        meta = sa.get("metadata") or {}
        name = meta.get("name")
        # 旧版长期令牌以 secret 引用形式挂在 ServiceAccount 上
        for secret in sa.get("secrets") or []:
            if isinstance(secret, dict) and str(secret.get("name", "")).endswith("-token"):
                report["token_secrets"].append({
                    "service_account": name, "namespace": meta.get("namespace"),
                    "secret": secret.get("name")})
        # automountServiceAccountToken=false 会关闭默认挂载，变化项值得复核
        if sa.get("automountServiceAccountToken") is False:
            report["no_automount"].append({"service_account": name,
                                           "namespace": meta.get("namespace")})
    return report
```
条件：见卡头前提；只解析离线 RBAC/SA 导出，不做权限求值，不调用 `kubectl auth can-i`。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；通配权限与敏感绑定需结合调用方人工复核。

### 4. GitHub 与 CI/CD 持久化面核对

本段解析 GitHub 认证导出（App 安装、Deploy key、OIDC subject 约束、仓库外部协作者）与 CI 任务导出（workflow 权限、Runner 标签与持久化路径、Job 超时与缓存键），并核对 vSphere VIB 导出中的组件与签名状态。只记录计数与关键字段。

```python
# container_ci_persist_audit.py 第 4/5 段：GitHub/CI 与 vSphere VIB 核对
def check_literal_subject(claims):
    """判断 OIDC subject 约束是否为通配或空，通配即视为宽松。"""
    if not isinstance(claims, str) or not claims.strip():
        return True
    return "*" in claims or "repo:*" in claims


def check_github(items):
    """核对 GitHub App、Deploy key、OIDC subject 与外部协作者。"""
    report = {"apps": [], "deploy_keys": [], "oidc_loose": [], "outside_collaborators": []}
    for row in items:
        if not isinstance(row, dict):
            continue
        kind = (row.get("__kind") or row.get("kind") or "").lower()
        if kind == "githubapp" or "app_slug" in row:
            report["apps"].append({
                "slug": row.get("app_slug") or row.get("slug"),
                "permissions": row.get("permissions"),
                "events": row.get("events")})
        if kind == "deploykey" or "read_only" in row and "title" in row:
            report["deploy_keys"].append({
                "repo": row.get("repo"), "title": row.get("title"),
                "read_only": row.get("read_only")})
        if kind == "oidcsubject" or "sub" in row and "aud" in row:
            subject = row.get("sub") or row.get("subject")
            report["oidc_loose"].append({
                "repo": row.get("repo") or row.get("repository"),
                "subject": subject, "loose": check_literal_subject(subject)})
        if kind == "collaborator" or "permission" in row and "login" in row:
            report["outside_collaborators"].append({
                "repo": row.get("repo"), "login": row.get("login"),
                "permission": row.get("permission"),
                "outside": bool(row.get("outside"))})
    return report


def check_ci_jobs(items):
    """核对 workflow 权限、Runner 与缓存/制品持久化路径。"""
    report = {"jobs": [], "permission_wide": [], "runner_paths": [], "caches": []}
    for row in items:
        if not isinstance(row, dict):
            continue
        kind = (row.get("__kind") or row.get("kind") or "").lower()
        if kind == "job" or "steps" in row or "runs-on" in row:
            perms = row.get("permissions") or {}
            wide = isinstance(perms, dict) and perms.get("contents") == "write"
            report["jobs"].append({
                "name": row.get("name") or row.get("job"),
                "runs_on": row.get("runs-on"),
                "timeout": row.get("timeout-minutes"),
                "permissions_write": wide})
            if wide:
                report["permission_wide"].append(row.get("name") or row.get("job"))
        if kind == "runner" or "labels" in row and "ephemeral" in row:
            report["runner_paths"].append({
                "name": row.get("name"), "labels": row.get("labels"),
                "ephemeral": row.get("ephemeral"),
                "persistent_home": bool(row.get("persistent_home"))})
        if kind == "cache" or "key" in row and "path" in row:
            report["caches"].append({
                "key": row.get("key"), "paths": row.get("path") or row.get("paths"),
                "scope": row.get("scope")})
    return report


def check_vib(items):
    """核对 vSphere VIB 导出：组件名、是否签名与安装位置。"""
    report = {"vibs": []}
    for row in items:
        if not isinstance(row, dict):
            continue
        report["vibs"].append({
            "name": row.get("name") or row.get("VIBName"),
            "vendor": row.get("vendor"),
            "signed": row.get("signed") if "signed" in row else row.get("acceptance"),
            "install_dir": row.get("install_dir") or row.get("dir")})
    return report
```
条件：见卡头前提；只解析离线导出，不调用 GitHub/vCenter API，不读取 Runner 磁盘或 VIB 原件。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；OIDC subject 宽松判定为字符串启发式，需人工复核。

### 5. 主流程与报告输出

本段按固定文件约定读取导出并组装报告；`--selftest` 只校验配置字段与输出路径，不读取导出目录。

```python
# container_ci_persist_audit.py 第 5/5 段：主流程、自检与退出码
EXPORT_FILES = {
    "webhooks": "k8s_webhooks.json",
    "pods": "k8s_pods.json",
    "rbac": "k8s_rbac.json",
    "github": "github_auth.json",
    "ci": "ci_jobs.json",
    "vib": "vsphere_vib.json",
}


def build_report(cfg):
    """读取六个导出文件并调用对应核对函数，返回汇总字典。"""
    export_dir = cfg["export_dir"]
    exports = {key: load_export(export_dir, name) for key, name in EXPORT_FILES.items()}
    return {
        "exports": {k: {"file": v["file"], "status": v["status"], "items": len(v["items"])}
                    for k, v in exports.items()},
        "k8s": {
            "webhooks": check_webhooks(exports["webhooks"]["items"]),
            "static_pods": check_static_pods(exports["pods"]["items"]),
            "rbac": check_rbac(exports["rbac"]["items"]),
            "service_accounts": check_service_accounts(exports["rbac"]["items"]),
        },
        "github": check_github(exports["github"]["items"]),
        "ci": check_ci_jobs(exports["ci"]["items"]),
        "vib": check_vib(exports["vib"]["items"]),
    }


def main(argv):
    """入口：解析配置→自检或采集→写报告；返回退出码。"""
    if "--help" in argv:
        print("usage: container_ci_persist_audit.py [--config FILE] [--export-dir DIR] "
              "[--out FILE] [--selftest]")
        return RC_OK
    try:
        cfg = load_config([a for a in argv if a != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        # JSON 错退出 3，其余配置错误退出 1
        log("fatal", RC_JSON if code == "E_JSON" else RC_ARG, code, detail=str(detail))
        return RC_JSON if code == "E_JSON" else RC_ARG
    # --selftest 只验证配置字段，不读取导出目录
    if "--selftest" in argv:
        ok = bool(cfg.get("export_dir")) and bool(cfg.get("out_json"))
        log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "bad config")
        return RC_OK if ok else RC_JSON
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except Exception as exc:                  # 其余异常统一退出 2，仅记录类名
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=exc.__class__.__name__)
        return RC_INTERNAL
    log("report.written", RC_OK, "done", out=cfg["out_json"])
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；导出缺失时各段返回空列表，不报错退出；仅在已授权环境运行。
检测/噪声：一次运行只读本地 JSON 并写临时报告；不产生集群审计事件或网络连接。

## 预期行为与失败分支

- 导出目录为空或文件缺失时，`exports` 对应项 `status` 为 `missing`、`items` 为 0，各核对段返回空结构。
- 损坏 JSON 为 `bad-json`；顶层既非列表也非 `{"items"/"value": [...]}` 时为 `bad-shape`。
- 准入 webhook 带 `service` 记入 `in_cluster`，否则记入 `external`；`failurePolicy: Ignore` 额外进入 `ignore_on_error`。
- ClusterRole 带 `aggregationRule` 时进入 `aggregated_roles`；规则含 `*` 时进入 `wildcard_rules`；绑定到敏感 ClusterRole 时列出主体（最多 10 个）。
- OIDC subject 为空或含 `*` 时 `loose` 为 `true`；字段缺失的导出条目只输出 `null`，不推断。
- 显式 `--config` 不存在退出 1（`E_ARG`）；JSON 语法错误退出 3（`E_JSON`）；写报告被拒退出 4（`E_PERM`）；其余异常退出 2；`--selftest` 返回 0。

## 对应检测观测

- Kubernetes 审计日志：`create/update/delete` 对 `validatingwebhookconfigurations`、`mutatingwebhookconfigurations`、`clusterrolebindings`、`clusterroles`、`serviceaccounts/secrets` 的操作；static Pod 变更体现为节点 kubelet 文件落盘（需主机文件完整性监控）与 Pod 重启事件。
- 宿主机：`/etc/kubernetes/manifests` 与 kubelet 配置目录的文件事件；RBAC 聚合控制器 `kube-controller-manager` 的日志可显示动态合并结果。
- GitHub：审计日志（`integration_installation`、`public_key`、`workflow_run`、`org.add_member`）与仓库安全日志；OIDC subject 约束变更走仓库/组织设置审计。
- CI Runner：Runner 服务日志、工作区目录文件事件与出站连接；自托管 Runner 上持久化路径常落在 workspace 或 service 目录，需文件完整性监控。
- vSphere：VIB 安装写 `vib.log` 与 hostd 日志，签名接受设置变化有事件记录。
- 相邻机制见 [持久化与启动链](../README.md)、[供应链构建与发布信任链](../../../供应链/README.md) 与 [检测映射与回滚](../命令卡/检测映射与回滚.md)。

## 清理与回滚

- 脚本只读导出，无需回滚集群或 CI 状态；删除 `<OUT_JSON>`、临时配置与导出目录中的敏感快照即可。
- 若在隔离集群另行验证，按 Kubernetes 审计日志定位自建 webhook/RBAC/SA 对象并 `kubectl delete`；static Pod 删除对应 manifest 文件后确认 Pod 消失；GitHub/vCenter 侧按审计记录撤销测试安装、Deploy key 与 VIB。
- 导出文件可能含真实集群对象名与组织标识，属敏感材料，复核后按隔离环境要求清理，不放进正式资料目录。

## 来源与许可

库内出处：项目补写（MIT）；对象字段与持久化面依据 [供应链构建与发布信任链](../../../供应链/README.md)、[仓库事件与工作流身份](../../../供应链/构建与发布信任链/仓库事件与工作流身份/README.md) 与 Kubernetes/GitHub/VMware 公开 API 文档整理；未在集群或 CI 平台实测，证据状态为文档核对。
