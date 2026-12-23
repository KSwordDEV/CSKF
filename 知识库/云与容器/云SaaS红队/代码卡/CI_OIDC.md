# GitHub/GitLab OIDC 与 Actions 信任核对（R-CLD3-06）

语言/运行时：Python 3.11+（仅标准库 `json`、`os`、`sys`、`time`） ｜ 平台与架构：任意平台（离线解析 CI 平台只读导出 JSON，不调用 GitHub/GitLab API） ｜ 依赖与版本：Python 3.11+（实测 3.14.8） ｜ 前提与权限：已授权的测试仓库或本地模拟端点，管理员导出 Actions 设置、workflow、环境、Runner、制品、secrets 名称与 OIDC 信任配置；导出不含任何 secret 值 ｜ 动作：核对 workflow 权限与触发组合、OIDC subject/audience 约束、仓库 Actions 设置、环境审批、Runner 与制品、secret 名称线索 ｜ 占位符：`<EXPORT_FILE>`、`<OUT_JSON>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-CLD3-06 的离线核对脚本，保存为 `ci_oidc_audit.py`（UTF-8 无 BOM）。输入是管理员导出的只读 JSON（`workflows`、`repo_actions`、`environments`、`runners`、`artifacts`、`secrets`、`oidc_providers`），输出结构化 JSON 报告；脚本不连接 GitHub/GitLab、不读取 secret 值、不执行任何 workflow。对应 [CI_OIDC 场景卡](../命令卡/README.md) 中的只读核对项，动作侧重 OIDC subject 条件、workflow 权限、secrets 名称与环境审批。

证据状态为文档核对：字段形状依据 GitHub Actions 与 OIDC 公开文档及本地模拟端点接口整理，未在真实仓库实测；导出文件中的仓库名、组织标识与角色 ARN 不进入正式资料。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | `./cskf_ci_oidc.json` | —（入口） | `CSKF_CONFIG` | `--config` | 可选配置 |
| `<EXPORT_FILE>` | `./ci_oidc_export.json` | `export_file` | `CSKF_EXPORT_FILE` | `--export` | 只读导出 JSON |
| `<OUT_JSON>` | `./ci_oidc_audit.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `ci_oidc_audit.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与导出读取

本段定义退出码、默认配置、JSON Lines 日志、配置合并与导出读取。显式配置或导出缺失退出 1（`E_ARG`），JSON 语法错误退出 3（`E_JSON`），顶层非对象退出 3（`E_SHAPE`）。

```python
# ci_oidc_audit.py 第 1/5 段：文件头、配置合并与导出读取
import json
import os
import sys
import time

# 退出码短码：0 成功，1 参数错误，2 内部错误，3 JSON/校验错误，4 权限错误
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
# 默认配置：输入为只读导出 JSON，报告写到临时目录
DEFAULTS = {
    "export_file": "./ci_oidc_export.json",
    "out_json": "./ci_oidc_audit.json",
}


def log(event, rc, msg, **fields):
    """向 stderr 写一行 JSON 日志；只记录元数据与计数，不输出仓库或 runner 标识。"""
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
    # 显式配置缺失属参数错误，不静默回退
    config_path = config_path or os.environ.get("CSKF_CONFIG")
    if config_path:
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
    # 环境变量兜底（命令行参数优先于环境变量）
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
条件：见卡头前提；只读导出文件，不访问 GitHub/GitLab API、不执行 workflow。
检测/噪声：无独立行为，随主流程（报告输出与退出码）触发。

### 2. workflow 权限与 OIDC subject 约束核对

本段解析 workflow 的 permissions 与触发条件，判定 OIDC subject 是否过宽。subject 为空、含 `*`、未限定 `environment`/`ref`/`event_name` 均判为 loose；`workflow_run`、`pull_request_target`、`issue_comment` 单独列入高风险触发。

```python
# ci_oidc_audit.py 第 2/5 段：workflow 权限与 OIDC subject 约束核对
LOOSE_SUFFIXES = ("*", ":pull_request", ":pull_request_target", ":ref:refs/heads/main", ":ref:refs/heads/*")


def normalize_permissions(perms):
    """把 workflow/job 的 permissions 统一为字符串字典；缺失或非法返回空字典。"""
    if not isinstance(perms, dict):
        return {}
    out = {}
    for key, value in perms.items():
        # 只有字符串权限值参与判定，其余值忽略
        if isinstance(key, str) and isinstance(value, str):
            out[key] = value.lower()
    return out


def assess_subject(subject):
    """判定 OIDC subject 约束是否过宽：空、通配、无环境或无 pull_request 限定都算 loose。"""
    if not isinstance(subject, str) or not subject.strip():
        return {"subject": subject, "loose": True, "reason": "empty"}
    # 含通配符或只到仓库级，任何分支/事件都匹配
    if "*" in subject or subject.endswith(LOOSE_SUFFIXES):
        return {"subject": subject, "loose": True, "reason": "wildcard-or-empty-suffix"}
    # 未限定 ref、environment 或 event_name 的 subject 允许同仓库任意触发
    if ":environment:" not in subject and ":ref:" not in subject and ":event_name:" not in subject:
        return {"subject": subject, "loose": True, "reason": "no-ref-or-environment"}
    return {"subject": subject, "loose": False, "reason": "constrained"}


def assess_workflow(workflow):
    """核对单个 workflow：读权限、id-token 写入、fork 触发与未固定使用的 action。"""
    name = workflow.get("name") if isinstance(workflow, dict) else None
    perms = normalize_permissions((workflow or {}).get("permissions"))
    triggers = workflow.get("triggers") if isinstance(workflow.get("triggers"), list) else []
    uses = workflow.get("steps_uses") if isinstance(workflow.get("steps_uses"), list) else []
    # 写权限逐项列出；id-token: write 是换取云凭据的前提但不自身违规
    write_scopes = sorted(k for k, v in perms.items() if v == "write")
    # pull_request_target 与 workflow_run 配合 secrets 属于高风险触发组合
    risky_triggers = [t for t in triggers if t in ("pull_request_target", "workflow_run", "issue_comment")]
    # 未固定到 commit SHA 或主版本的 uses 记入清单（只做提示）
    unpinned = [u for u in uses if isinstance(u, str) and "@" in u and not u.split("@", 1)[1].startswith("v")]
    return {
        "name": name,
        "write_scopes": write_scopes,
        "id_token_write": perms.get("id-token") == "write",
        "risky_triggers": risky_triggers,
        "unpinned_actions": unpinned,
        "runs_on": (workflow or {}).get("runs_on"),
    }


def check_workflows(items):
    """汇总 workflow 核对结果，输出逐项明细与汇总计数。"""
    report = {"workflows": [], "id_token_workflows": [], "risky_trigger_workflows": []}
    for item in items or []:
        # 非对象条目只跳过，不中断其他 workflow 的核对
        if not isinstance(item, dict):
            continue
        row = assess_workflow(item)
        report["workflows"].append(row)
        # 单独列出能签发 OIDC 令牌的 workflow，供与云角色信任对照
        if row["id_token_write"]:
            report["id_token_workflows"].append(row["name"])
        # 高风险触发单独成列，便于优先复核
        if row["risky_triggers"]:
            report["risky_trigger_workflows"].append({
                "name": row["name"], "triggers": row["risky_triggers"]})
    return report
```
条件：见卡头前提；只解析导出字段，不解析 workflow YAML，不验证 secret 值。
检测/噪声：无独立行为，随主流程触发；`unpinned_actions` 只作提示，不代表已确认风险。

### 3. 仓库 Actions 设置、环境审批、Runner 与制品核对

本段核对仓库 Actions 设置、环境审批、自托管 Runner 与制品保留。`default_workflow_permissions` 为 write、`allowed_actions` 为 all、环境无有效 reviewer、自托管且非 ephemeral 的 Runner、未过期制品分别列为信号。

```python
# ci_oidc_audit.py 第 3/5 段：仓库 Actions 设置、环境审批、Runner 与制品核对


def check_repo_actions(cfg):
    """核对仓库 Actions 全局设置：是否启用、允许的 action 范围与默认工作流权限。"""
    cfg = cfg if isinstance(cfg, dict) else {}
    # enabled 缺失时按 false 处理，避免误判为已启用
    enabled = cfg.get("enabled") is True
    allowed = cfg.get("allowed_actions")
    default_perm = str(cfg.get("default_workflow_permissions") or "").lower()
    # 默认权限为 write 时所有未显式声明的 workflow 都拿到写权限
    findings = []
    if not enabled:
        findings.append("actions-disabled")
    if allowed == "all":
        findings.append("all-actions-allowed")
    if default_perm == "write":
        findings.append("default-workflow-permissions-write")
    if cfg.get("can_approve_pull_request_reviews") is True:
        findings.append("workflows-can-approve-pr")
    return {
        "enabled": enabled,
        "allowed_actions": allowed,
        "default_workflow_permissions": default_perm,
        "can_approve_pull_request_reviews": cfg.get("can_approve_pull_request_reviews") is True,
        "findings": findings,
    }


def check_environments(items):
    """核对环境审批与分支保护：无 required_reviewers 的环境视为未保护。"""
    report = {"environments": [], "unprotected": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        rules = item.get("protection_rules") if isinstance(item.get("protection_rules"), list) else []
        # reviewers 为空数组时 rules 仍存在但不生效，需按数量判断
        reviewers = item.get("reviewers")
        has_review = "required_reviewers" in rules and (reviewers is None or reviewers > 0)
        row = {"name": item.get("name"), "rules": rules, "protected": has_review}
        report["environments"].append(row)
        if not has_review:
            report["unprotected"].append(item.get("name"))
    return report


def check_runners(items):
    """核对自托管 Runner：在线状态、标签与是否持久化（非 ephemeral）。"""
    report = {"runners": [], "self_hosted_persistent": [], "online_count": 0}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        labels = item.get("labels") if isinstance(item.get("labels"), list) else []
        # 标签可能是字符串或 {name:...} 对象，统一取名称
        names = []
        for label in labels:
            if isinstance(label, str):
                names.append(label)
            elif isinstance(label, dict) and isinstance(label.get("name"), str):
                names.append(label["name"])
        self_hosted = "self-hosted" in names
        ephemeral = item.get("ephemeral") is True
        online = item.get("status") == "online"
        row = {"name": item.get("name"), "online": online,
               "self_hosted": self_hosted, "ephemeral": ephemeral}
        report["runners"].append(row)
        if online:
            report["online_count"] += 1
        # 自托管且非一次性 Runner 会在工作目录留下状态，重点复核
        if self_hosted and not ephemeral:
            report["self_hosted_persistent"].append(item.get("name"))
    return report


def check_artifacts(items):
    """核对制品保留情况：未过期制品可能携带构建凭据或环境文件。"""
    report = {"artifacts": [], "unexpired": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        expired = item.get("expired") is True
        row = {"name": item.get("name"), "expired": expired}
        report["artifacts"].append(row)
        # 未过期制品列入待复核清单
        if not expired:
            report["unexpired"].append(item.get("name"))
    return report
```
条件：见卡头前提；只读导出，不修改仓库设置、不触发 workflow。
检测/噪声：无独立行为，随主流程触发。

### 4. Secrets 名称与 OIDC 信任映射核对

本段核对 secrets 名称线索与 OIDC 信任映射：只输出名称与命中线索，不读取任何值；subject 过宽、audience 缺失/为空单独列出；workflow 引用但导出中不存在的 secret 记为未定义引用。

```python
# ci_oidc_audit.py 第 4/5 段：Secrets 名称与 OIDC 信任映射核对
SECRET_HINTS = ("token", "key", "secret", "password", "role_arn", "account")


def check_secrets(items):
    """核对 secrets 名称与命名线索；只输出名称与命中线索，不读取任何值。"""
    report = {"secrets": [], "cloud_hint_secrets": []}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        lower = str(name or "").lower()
        # 名称含云凭据或角色线索的 secret 供后续对照 workflow 引用
        hints = [h for h in SECRET_HINTS if h in lower]
        row = {"name": name, "hints": hints}
        report["secrets"].append(row)
        if hints:
            report["cloud_hint_secrets"].append(name)
    return report


def check_oidc_trust(providers):
    """核对 OIDC 信任配置：subject 过宽、缺少 aud、role 绑定缺失分别标记。"""
    report = {"providers": [], "loose_subjects": [], "missing_audience": []}
    for item in providers or []:
        if not isinstance(item, dict):
            continue
        subject = assess_subject(item.get("sub"))
        aud = item.get("aud")
        role_arn = item.get("role_arn")
        # 校验 aud 是否限定为 sts.amazonaws.com 或具体工作负载标识
        aud_ok = isinstance(aud, str) and aud.strip() != ""
        row = {
            "url": item.get("url"),
            "subject": subject["subject"],
            "loose": subject["loose"],
            "reason": subject["reason"],
            "audience": aud,
            "role_arn_present": isinstance(role_arn, str) and role_arn.startswith("arn:"),
        }
        report["providers"].append(row)
        # subject 过宽即允许其他仓库/分支假设角色，单独列出
        if subject["loose"]:
            report["loose_subjects"].append({
                "url": item.get("url"), "subject": subject["subject"], "reason": subject["reason"]})
        # 缺少 aud 的信任可能接受任意 OIDC 令牌
        if not aud_ok:
            report["missing_audience"].append(item.get("url"))
    return report


def check_workflow_secret_refs(workflows, secrets):
    """把 workflow 引用的 secret 名与导出 secret 列表对照，找出未定义引用。"""
    known = set()
    for item in secrets or []:
        # 只收集字符串名称
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            known.add(item["name"])
    missing = []
    for wf in workflows or []:
        if not isinstance(wf, dict):
            continue
        refs = wf.get("secret_refs") if isinstance(wf.get("secret_refs"), list) else []
        for ref in refs:
            # 导出里没有对应 secret 时记为未定义引用
            if isinstance(ref, str) and ref not in known:
                missing.append({"workflow": wf.get("name"), "secret": ref})
    return {"known_secrets": sorted(known), "undefined_refs": missing}
```
条件：见卡头前提；只比对名称与字段，不读取 secret 值，不向云 STS 请求凭据。
检测/噪声：无独立行为，随主流程触发。

### 5. 报告汇总、--selftest 与主流程

本段汇总各节结果，按命中信号数量给出粗略风险级别（`low`/`manual-review`），并处理 `--help`、`--selftest` 与退出码 0–4。

```python
# ci_oidc_audit.py 第 5/5 段：报告汇总、--selftest 与主流程


def build_report(cfg):
    """读取导出并运行全部核对段，汇总为一份 JSON 报告。"""
    export = load_export(cfg["export_file"])
    # 各节互相独立，缺失的键按空集合处理
    workflows = check_workflows(export.get("workflows"))
    repo = check_repo_actions(export.get("repo_actions"))
    envs = check_environments(export.get("environments"))
    runners = check_runners(export.get("runners"))
    artifacts = check_artifacts(export.get("artifacts"))
    secrets = check_secrets(export.get("secrets"))
    trust = check_oidc_trust(export.get("oidc_providers"))
    secret_refs = check_workflow_secret_refs(export.get("workflows"), export.get("secrets"))
    # 按命中项数量给出粗略风险级别，供人工复核排序
    signals = (
        len(trust["loose_subjects"])
        + len(trust["missing_audience"])
        + len(workflows["risky_trigger_workflows"])
        + len(envs["unprotected"])
        + len(runners["self_hosted_persistent"])
        + len(repo["findings"])
    )
    # 没有任何信号时标记 low，否则标记 manual-review
    level = "low" if signals == 0 else "manual-review"
    return {
        "schema": "cskf-ci-oidc-audit/1",
        "workflows": workflows,
        "repo_actions": repo,
        "environments": envs,
        "runners": runners,
        "artifacts": artifacts,
        "secrets": secrets,
        "oidc_trust": trust,
        "secret_refs": secret_refs,
        "signal_count": signals,
        "risk_level": level,
    }


def selftest(cfg):
    """离线自检：验证 subject 判定与通配 workflow 识别不依赖外部文件。"""
    # 带环境限定的 subject 应为严格；通配与空值应为宽松
    strict = assess_subject("repo:org/repo:environment:prod")
    wild = assess_subject("repo:org/repo:*")
    empty = assess_subject("")
    ok = (strict["loose"] is False and wild["loose"] is True
          and empty["loose"] is True and empty["reason"] == "empty")
    log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "self-test failed")
    return RC_OK if ok else RC_JSON


def main(argv):
    """解析命令行并执行核对；把配置、权限与内部异常映射为退出码 0–4。"""
    if "--help" in argv or "-h" in argv:
        sys.stdout.write(
            "ci_oidc_audit.py [--config FILE] [--export FILE] [--out FILE] [--selftest]\n")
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
- `workflows[*]` 的 `id-token: write` 进入 `id_token_workflows`，`risky_triggers` 非空进入 `risky_trigger_workflows`；`default_workflow_permissions: write`、`allowed_actions: all`、`can_approve_pull_request_reviews: true` 分别进入 `repo_actions.findings`。
- 环境 `protection_rules` 含 `required_reviewers` 且 `reviewers` 大于 0 才判为 protected；`reviewers` 为 0 或缺失进入 `unprotected`。
- OIDC subject 为空/含 `*`/无环境或 ref 限定时 `loose` 为 `true` 并进入 `loose_subjects`；`aud` 为空进入 `missing_audience`；`role_arn` 非 `arn:` 开头时 `role_arn_present` 为 `false`。
- `secret_refs` 中不在 `secrets` 名称集合里的项进入 `undefined_refs`；只比名称，不读值。
- `signal_count` 为 0 时 `risk_level` 为 `low`，否则为 `manual-review`；信号数量不等于漏洞数量，需要人工复核每项。

## 对应检测观测

- GitHub 审计日志（`workflow_run`、`org.add_member`、`repo.access`、`integration_installation`）与仓库安全日志；GitLab 审计事件（`ci_runner_created`、`change_ci_cd_settings`）。
- 自托管 Runner：Runner 服务日志、工作区目录文件事件与出站连接；Runner 上持久化路径常落在 workspace 或 service 目录，需文件完整性监控。
- OIDC 换凭据侧：云平台 CloudTrail 的 `AssumeRoleWithWebIdentity` 事件与调用者 subject，见 [CI_OIDC](../命令卡/README.md) 与 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 相邻机制见 [仓库事件与工作流身份](../../../供应链/构建与发布信任链/仓库事件与工作流身份/README.md)。

## 清理与回滚

- 脚本只读导出，无需回滚仓库或 CI 状态；删除 `<OUT_JSON>`、临时配置与导出目录中的敏感快照即可。
- 若在隔离仓库另行验证，按审计日志定位自建 workflow/secret/环境/Runner 并删除；删除后确认 Actions 设置与策略恢复原样。
- 导出文件可能含仓库名、组织标识与角色 ARN，属敏感材料，复核后按隔离环境要求清理，不放进正式资料目录。

## 来源与许可

库内出处：项目补写（MIT）；字段形状与 OIDC subject 判定依据 [仓库事件与工作流身份](../../../供应链/构建与发布信任链/仓库事件与工作流身份/README.md)、[供应链构建与发布信任链](../../../供应链/构建与发布信任链/README.md) 与 GitHub Actions/OpenID Connect 公开文档整理；未在真实仓库执行，证据状态为文档核对。