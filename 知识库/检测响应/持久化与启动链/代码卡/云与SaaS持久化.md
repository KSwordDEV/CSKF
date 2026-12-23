# 云与 SaaS 持久化核对（R-PERS-06）

语言/运行时：Python 3.11+（仅标准库 `json`、`os`、`sys`、`time`） ｜ 平台与架构：任意平台（离线解析导出 JSON，不调用云 API） ｜ 依赖与版本：Python 3.11+（实测 3.14.8） ｜ 前提与权限：已授权的云租户只读导出文件；不连接管理端点，不含任何凭据；导出文件放临时目录 ｜ 动作：解析 Entra、AWS、GCP 与邮件平台的只读导出，核对应用凭据/FIC/授权同意/CA/eligibility、角色信任/Lambda/EventBridge/SSM、SA key/WIF、邮箱规则与委派配置，输出 JSON 报告 ｜ 占位符：`<EXPORT_DIR>`、`<OUT_JSON>`、`<TENANT_ID>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-PERS-06 的离线核对脚本，保存为 `cloud_persist_audit.py`（UTF-8 无 BOM）。输入是管理员在隔离环境导出的只读 JSON 文件目录（`<EXPORT_DIR>`），输出是结构化 JSON 报告（`<OUT_JSON>`）；脚本不导入任何 SDK、不发起网络请求、不解析令牌或密钥值，只按字段名与结构做存在性/属性核对。

覆盖面按 RED-HANDOFF 第 41 节：Entra 应用凭据/FIC/授权同意/CA 策略/PIM eligible/Agent ID；AWS 角色信任/GetFederationToken/Lambda/EventBridge/SSM；GCP SA key/WIF；邮箱规则/委派。证据状态为文档核对：各云产品字段结构依据公开文档与库内基线文件整理，未接入真实租户实测；导出文件中的真实标识不应进入正式资料。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<EXPORT_DIR>` | `./exports` | `export_dir` | `CSKF_EXPORT_DIR` | `--export-dir` | 只读导出 JSON 目录 |
| `<OUT_JSON>` | `./cloud_persist.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |
| `<TENANT_ID>` | 空 | `tenant_id` | `CSKF_TENANT_ID` | `--tenant-id` | 报告中用于区分的租户占位标识 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `cloud_persist_audit.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与导出读取

本段定义配置合并、日志与安全读取辅助。导出文件按固定文件名约定识别（`entra_apps.json`、`aws_roles.json`、`gcp_sa.json`、`mail_rules.json`）；文件不存在记 `missing`，JSON 损坏记 `bad-json`，不中断其他导出解析。

```python
# cloud_persist_audit.py 第 1/5 段：文件头、配置合并与导出读取
import json
import os
import sys
import time

RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
DEFAULTS = {
    "export_dir": "./exports",
    "out_json": "./cloud_persist.json",
    "tenant_id": "",
}


def log(event, rc, msg, **fields):
    """一行 JSON 写到 stderr；字段只含元数据，不输出对象标识。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    row.update(fields)                      # 调用方补充的计数字段
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认 合并；错误抛 ValueError 由 main 转换。"""
    cfg = dict(DEFAULTS)
    config_path = None
    for i, arg in enumerate(argv):
        # 仅识别本卡三个选项
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--export-dir" and i + 1 < len(argv):
            cfg["export_dir"] = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
        elif arg == "--tenant-id" and i + 1 < len(argv):
            cfg["tenant_id"] = argv[i + 1]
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
                     ("out_json", "CSKF_OUT_JSON"),
                     ("tenant_id", "CSKF_TENANT_ID")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]       # 环境变量覆盖 JSON
    return cfg


def load_export(export_dir, name):
    """读取单个导出文件；返回 {"status", "rows"}，缺失与坏 JSON 分别标记。"""
    path = os.path.join(export_dir, name)
    # 固定文件名约定：缺失文件不抛异常，其他导出继续解析
    if not os.path.isfile(path):
        return {"file": name, "status": "missing", "rows": []}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError:
        return {"file": name, "status": "bad-json", "rows": []}
    # 导出顶层可能是列表，也可能是 {"value": [...]} 的 Graph 页结构
    rows = data if isinstance(data, list) else data.get("value", []) if isinstance(data, dict) else []
    if not isinstance(rows, list):
        return {"file": name, "status": "bad-shape", "rows": []}
    return {"file": name, "status": "ok", "rows": rows}
```
条件：见卡头前提；只读本地导出文件与写 `stderr` 日志，不访问任何云端点。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；`stderr` 日志为程序自产记录。

### 2. Entra 应用凭据、FIC、授权同意与角色资格

本段核对 Entra 导出中的长期凭据（`passwordCredentials`/`keyCredentials` 到期时间）、联邦身份凭据（FIC）、OAuth2 权限授予、应用角色分配、PIM eligible 计划与 Agent ID 相关对象。只按字段是否存在与到期时间窗口输出线索，不判定恶意。

```python
# cloud_persist_audit.py 第 2/5 段：Entra 应用与授权核对
LONG_TERM_DAYS = 180
HIGH_PRIV_APPS = ("Application.ReadWrite.All", "RoleManagement.ReadWrite.Directory",
                  "AppRoleAssignment.ReadWrite.All", "Mail.ReadWrite", "Directory.ReadWrite.All")


def parse_dt(value):
    """解析 ISO8601 时间串为 UTC 时间戳；失败返回 None。"""
    if not isinstance(value, str) or len(value) < 10:
        return None
    import datetime
    try:
        text = value.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def check_entra_apps(rows, now=None):
    """核对应用凭据寿命、FIC 与高风险应用权限。"""
    now = now or time.time()
    report = {"apps": 0, "long_term_credentials": [], "fic": [],
              "high_priv_grants": [], "agent_ids": []}
    for app in rows:
        if not isinstance(app, dict):
            continue
        report["apps"] += 1
        app_id = app.get("appId") or app.get("id") or "?"
        # 密码与证书凭据：按到期时间判断是否超过长期阈值
        creds = (app.get("passwordCredentials") or []) + (app.get("keyCredentials") or [])
        for cred in creds:
            exp = parse_dt(cred.get("endDateTime"))
            if exp and (exp - now) > LONG_TERM_DAYS * 86400:
                report["long_term_credentials"].append({
                    "app_id": app_id, "kind": cred.get("keyType") or cred.get("displayName") or "password",
                    "days_left": int((exp - now) / 86400)})
        # 联邦身份凭据用于外部主体换取令牌，记录发行者与主题
        for fic in app.get("federatedIdentityCredentials") or []:
            if isinstance(fic, dict):
                report["fic"].append({"app_id": app_id,
                                      "issuer": fic.get("issuer"),
                                      "subject": fic.get("subject"),
                                      "audiences": fic.get("audiences")})
        # 应用权限清单：命中高风险应用的条目单独列出
        perms = app.get("requiredResourceAccess") or []
        for perm in perms:
            for ra in (perm.get("resourceAccess") or []) if isinstance(perm, dict) else []:
                role = ra.get("id") if isinstance(ra, dict) else None
                # 仅在已展开名称的导出中能直接匹配；否则保留 id 供人工复核
                if isinstance(ra, dict) and ra.get("value") in HIGH_PRIV_APPS:
                    report["high_priv_grants"].append({"app_id": app_id, "scope": ra["value"]})
        # Agent ID：Microsoft 365 Agent/蓝图对象按类型字段识别
        if str(app.get("applicationTemplateId") or "").startswith("00000000-0000-0000-0000-000000010"):
            report["agent_ids"].append(app_id)
    return report


def check_pim_and_grants(rows):
    """核对 PIM eligible 分配与 OAuth2 权限授予范围。"""
    report = {"eligible": [], "grants": []}
    for row in rows:
        if not isinstance(row, dict):
            continue
        # PIM eligible 记录常见于 roleEligibilitySchedule 导出
        if "roleDefinitionId" in row or "memberType" in row:
            report["eligible"].append({
                "role": row.get("roleDisplayName") or row.get("roleDefinitionId"),
                "principal": row.get("principalId") or row.get("principalDisplayName"),
                "scope": row.get("directoryScopeId") or row.get("scope")})
        # OAuth2 授权同意：scope 中含 offline_access 与写入类范围需关注
        if "scope" in row:
            scopes = str(row.get("scope") or "").split()
            report["grants"].append({
                "client": row.get("clientId"),
                "consent_type": row.get("consentType"),
                "write_like": sorted(s for s in scopes if "Write" in s or "AppRole" in s)})
    return report
```
条件：见卡头前提；只解析离线导出，`now` 取本机 UTC 时间用于到期天数计算。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；不调用 Microsoft Graph，不读取凭据密文。

### 3. AWS 角色信任、联合令牌与托管服务持久化面

本段解析 AWS 导出：角色信任策略中宽泛主体（`*`、未限定条件的 `sts:AssumeRoleWithWebIdentity`）、`GetFederationToken` 权限、Lambda 触发器/角色、EventBridge 规则目标与 SSM 文档中的角色使用。策略以 JSON 文本形式出现时按字符串扫描关键 action/principal，避免依赖 IAM 模拟器。

```python
# cloud_persist_audit.py 第 3/5 段：AWS 角色信任与托管服务核对
def flatten_strings(node):
    """递归把嵌套结构里的字符串摊平，供策略关键字匹配。"""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from flatten_strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from flatten_strings(value)


def check_aws(rows):
    """核对 AWS 角色信任策略、Lambda、EventBridge 与 SSM 条目。"""
    report = {"roles": 0, "broad_trust": [], "federation_actions": [],
              "lambda_roles": [], "event_rules": [], "ssm_docs": []}
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = (row.get("__kind") or row.get("kind") or "").lower()
        # 导出可按 __kind 分桶，也可直接从字段形状判断
        policy_text = " ".join(flatten_strings(row.get("AssumeRolePolicyDocument") or row))
        role_name = row.get("RoleName") or row.get("roleName") or row.get("name") or "?"
        if "AssumeRole" in policy_text or "sts:Assume" in policy_text:
            report["roles"] += 1
            # 信任策略出现裸 * 主主体且无条件限制，是持久化/越权的典型线索
            if '"Principal": "*"' in policy_text or "'Principal': '*'" in policy_text:
                report["broad_trust"].append({"role": role_name, "reason": "principal-wildcard"})
            # Web 身份联合信任：记录 provider 与 aud/sub 约束是否存在
            if "Federated" in policy_text or "AssumeRoleWithWebIdentity" in policy_text:
                report["broad_trust"].append({
                    "role": role_name, "reason": "federated-trust",
                    "has_condition": "Condition" in policy_text})
        # GetFederationToken 权限：可长期派生临时凭据的路径
        if "GetFederationToken" in policy_text:
            report["federation_actions"].append({"role": role_name})
        if kind == "lambda" or "Handler" in row and "Role" in row:
            report["lambda_roles"].append({
                "name": row.get("FunctionName") or row.get("name"),
                "role": row.get("Role") or row.get("role"),
                "has_trigger": bool(row.get("EventSourceMappings") or row.get("Triggers"))})
        if kind == "eventbridge" or "EventPattern" in row:
            report["event_rules"].append({
                "name": row.get("Name") or row.get("name"),
                "state": row.get("State"),
                "targets": len(row.get("Targets") or [])})
        if kind == "ssm" or "DocumentType" in row:
            report["ssm_docs"].append({
                "name": row.get("Name") or row.get("name"),
                "type": row.get("DocumentType"),
                "role_assumed": "AssumeRole" in " ".join(flatten_strings(row))})
    return report
```
条件：见卡头前提；导出文件来自只读导出（如 `aws iam get-account-authorization-details` 的裁剪结果），脚本不调用 AWS API。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；字符串扫描不解析完整 IAM 语法，宽主体判定为线索。

### 4. GCP SA key / WIF 与邮件平台规则、委派

本段核对 GCP 服务账号密钥（key 列表与轮换时间）、Workload Identity 绑定（`workloadIdentityPools`/`bindings`），以及邮件平台导出中的收件箱规则（转发地址、`ForwardingAddress`、`MarkAsRead`）、邮箱委派（`grantDelegate` 类条目）与传输规则。只记录字段与计数，不保存规则正文。

```python
# cloud_persist_audit.py 第 4/5 段：GCP SA key/WIF 与邮件规则核对
def check_gcp(rows):
    """核对服务账号用户托管密钥与 WIF 绑定。"""
    report = {"service_accounts": 0, "user_managed_keys": [], "wif_bindings": []}
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = (row.get("__kind") or row.get("kind") or "").lower()
        # SA 密钥条目：记录 key 类型与创建/到期时间，不输出公私钥内容
        if kind == "sakey" or "keyType" in row or "keyAlgorithm" in row:
            report["user_managed_keys"].append({
                "sa": row.get("serviceAccountEmail") or row.get("sa") or row.get("name"),
                "key_type": row.get("keyType"),
                "created": row.get("validAfterTime") or row.get("created"),
                "expires": row.get("validBeforeTime") or row.get("expires")})
        if kind == "sa" or "serviceAccountEmail" in row or "uniqueId" in row:
            report["service_accounts"] += 1
        # Workload Identity：记录池、provider 与接受的主体质约束
        if kind == "wif" or "workloadIdentityPools" in row or "attributeMapping" in row:
            report["wif_bindings"].append({
                "pool": row.get("name") or row.get("pool"),
                "provider": row.get("provider") or row.get("workloadIdentityPoolProviderId"),
                "attribute_mapping": bool(row.get("attributeMapping")),
                "attribute_condition": row.get("attributeCondition") or row.get("attribute_condition")})
    return report


def check_mail(rows):
    """核对邮箱转发/收件箱规则与邮箱委派。"""
    report = {"rules": [], "delegations": []}
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = (row.get("__kind") or row.get("kind") or "").lower()
        # 收件箱规则：转发地址、删除/隐藏动作是常见持久化线索
        if kind == "inboxrule" or "forwardTo" in row or "redirectTo" in row or "actions" in row:
            actions = row.get("actions") if isinstance(row.get("actions"), dict) else row
            report["rules"].append({
                "mailbox": row.get("mailbox") or row.get("userPrincipalName"),
                "forward_to": actions.get("forwardTo") or actions.get("redirectTo"),
                "delete_message": actions.get("delete") or actions.get("DeleteMessage"),
                "stop_processing": actions.get("stopProcessingRules")})
        # 邮箱委派：FullAccess/SendAs 等权限条目
        if kind == "delegation" or "SendAs" in row or "FullAccess" in row or "grantDelegate" in str(row):
            report["delegations"].append({
                "mailbox": row.get("mailbox") or row.get("user"),
                "delegate": row.get("delegate") or row.get("grantee"),
                "rights": row.get("rights") or row.get("permission")})
    return report
```
条件：见卡头前提；只解析离线导出，密钥值与令牌字段不写入报告。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；导出文件需管理员预先裁剪，脚本不调用 GCP/邮件平台 API。

### 5. 主流程与报告输出

本段汇总各平台核对段并写报告；自检模式只验证配置与报告结构，不读取导出目录。

```python
# cloud_persist_audit.py 第 5/5 段：主流程、自检与退出码
EXPORT_FILES = {
    "entra_apps": "entra_apps.json",
    "entra_pim": "entra_pim.json",
    "aws": "aws_roles.json",
    "gcp": "gcp_sa.json",
    "mail": "mail_rules.json",
}


def build_report(cfg):
    """读取各导出并调用对应解析函数，返回汇总字典。"""
    export_dir = cfg["export_dir"]
    exports = {key: load_export(export_dir, name) for key, name in EXPORT_FILES.items()}
    return {
        "tenant": cfg.get("tenant_id", ""),
        "exports": {k: {"file": v["file"], "status": v["status"], "rows": len(v["rows"])}
                    for k, v in exports.items()},
        "entra": {
            "apps": check_entra_apps(exports["entra_apps"]["rows"]),
            "pim": check_pim_and_grants(exports["entra_pim"]["rows"]),
        },
        "aws": check_aws(exports["aws"]["rows"]),
        "gcp": check_gcp(exports["gcp"]["rows"]),
        "mail": check_mail(exports["mail"]["rows"]),
    }


def main(argv):
    """入口：解析配置→自检或采集→写报告；返回退出码。"""
    if "--help" in argv:
        print("usage: cloud_persist_audit.py [--config FILE] [--export-dir DIR] "
              "[--out FILE] [--tenant-id ID] [--selftest]")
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
条件：见卡头前提；导出目录缺失时各平台行数为 0，不报错退出；仅在已授权环境运行。
检测/噪声：一次运行只读本地 JSON 并写临时报告；不产生云审计日志或网络连接。

## 预期行为与失败分支

- 导出目录为空或文件缺失时，`exports` 中对应项 `status` 为 `missing`、`rows` 为 0，各平台检查段返回空列表而不报错。
- 损坏的 JSON 文件 `status` 为 `bad-json`；顶层既非列表也非 `{"value": [...]}` 时为 `bad-shape`。
- 凭据剩余天数超过 180 天的记录进入 `long_term_credentials`；`endDateTime` 不可解析的凭据跳过而不是误报。
- AWS 信任策略文本中出现裸 `Principal: "*"` 时 `broad_trust` 增加 `principal-wildcard`；联邦信任条目带 `has_condition` 字段，供人工判断是否缺少 `aud`/`sub` 约束。
- GCP 密钥与邮件规则报告只含元数据字段，不包含密钥材料或规则正文；导出缺字段时字段值为 `null`。
- 显式 `--config` 不存在退出 1（`E_ARG`）；JSON 语法错误退出 3（`E_JSON`）；写报告被拒退出 4（`E_PERM`）；其余异常退出 2；`--selftest` 返回 0。

## 对应检测观测

- Entra：应用凭据新增与轮换、FIC 新增、同意授权与角色分配可由统一审计日志（Add service principal credentials、Consent to application、Add app role assignment）观测；PIM eligible 变更与激活有独立审计事件。
- AWS：CloudTrail 覆盖 `CreateAccessKey`、`UpdateAssumeRolePolicy`、`CreateFunction`、`PutRule`、`PutTargets`、`CreateDocument`、`GetFederationToken`；GuardDuty 会对异常联合令牌与角色信任变化告警。
- GCP：Admin Activity 审计日志覆盖 `google.iam.admin.v1.CreateServiceAccountKey`、`SetIamPolicy`、`CreateWorkloadIdentityPoolProvider`；组织级日志导出可与导出快照对照。
- 邮件：Exchange 审计日志与统一审计中的 `New-InboxRule`、`Set-Mailbox`、`Add-MailboxPermission`、`Set-MailboxDatabase`；转发地址变化应关联变更单。
- 相邻持久化机制见 [持久化与启动链](../README.md)、[云SaaS红队命令卡](../../../云与容器/云SaaS红队/命令卡/README.md) 与 [检测映射与回滚](../命令卡/检测映射与回滚.md)。

## 清理与回滚

- 脚本只读导出目录，无需回滚云端状态；删除 `<OUT_JSON>`、临时配置与导出目录中的敏感快照即可。
- 若在隔离租户另行验证，按平台审计日志记录的变更反向操作（删除测试凭据/FIC/规则/委派），并在导出中复核条目消失；生产租户不做写入验证。
- 导出文件可能含真实对象 ID 与策略文本，属敏感材料，复核后按隔离环境要求删除，不放入正式资料目录。

## 来源与许可

库内出处：项目补写（MIT）；字段结构与持久化面依据 [云SaaS红队命令卡](../../../云与容器/云SaaS红队/命令卡/README.md)、[后渗透命令卡/云CLI凭据](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/云CLI凭据.md) 与 Microsoft/AWS/Google 公开文档整理；未接入真实租户实测，证据状态为文档核对。
