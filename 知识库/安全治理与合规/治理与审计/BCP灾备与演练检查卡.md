# BCP/DR 与备份恢复演练检查卡（ISO 22301 / NIST SP 800-34 / Velero）

适用系统与版本：Windows Server / Linux 通用 BCP 台账；Kubernetes 1.27+ 与 Velero v1.19.0（固定版本核对）；数据库备份工具（PostgreSQL `pg_restore`、SQL Server 等按部署版本核对）｜ 权限与前提：只读核对备份状态与演练记录；**任何触发备份、恢复或故障切换的命令只能在授权隔离靶场执行**，生产只执行只读 `get`/`describe`/`verify` 类核对；Velero CLI 配置只读 kubeconfig 上下文 ｜ 完整命令：见 `## 完整命令`（离线 RTO/RPO 演练记录核对脚本、Velero 只读状态核对、授权隔离环境恢复抽测命令模板、数据库备份文件只读校验） ｜ 预期输出或字段样例：备份最近成功时间、CR 状态阶段、实测 RTO/RPO 与目标偏差、演练证据完整性 JSON 样例 ｜ 失败或空结果判据：`Completed` 阶段不等于恢复后可业务验证；备份时间间隔超 RPO 即判定不满足 RPO；演练缺回滚/清理记录不得标 `靶场实测` 闭环 ｜ 对应事件与日志字段：Kubernetes API 审计 `create/update/delete` 对 `backups.velero.io`、`restores.velero.io`、`deletebackuprequests.velero.io`；`Backup.status.phase`、`Backup.status.completionTimestamp`、`Restore.status.phase`；`<EVENT_ID>`（Kubernetes Event reason 写卡时核对） ｜ 来源与许可：ISO 22301、ISO/IEC 27031、NIST SP 800-34 Rev.1、Velero v1.19.0 官方文档与库内归档源码；自写脚本与检查表 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-143`（`文档核对` 检查卡），复用库内固定版本 Velero v1.19.0 归档成果（见 [Velero 业务连续性与恢复专题 README](../../检测响应/事件响应/业务连续性与恢复/README.md)、[机制与源码拆解](../../检测响应/事件响应/业务连续性与恢复/机制与源码拆解.md)、[检测映射](../../检测响应/事件响应/业务连续性与恢复/检测映射.md)），并衔接 [国内法规条款映射](../法规与标准/国内法规条款映射.md) 中的备份义务。所有演练均须在隔离授权环境执行；本卡本身未运行任何恢复命令。

## 适用系统与版本

- **ISO 22301:2019**（安全与韧性 — 业务连续性管理体系 — 要求；修订状态以 ISO 官方目录核对）：业务连续性管理（BCMS）循环包含业务影响分析（BIA）、风险评估、业务连续性策略与解决方案、响应与恢复程序、演练与测试、绩效评价与持续改进；PDCA（策划-实施-检查-处置）结构。
- **ISO/IEC 27031:2011**（ICT 业务连续性就绪指南；是否被新版替代写卡时核对）：关注 ICT 就绪度（readiness）、恢复与业务连续性框架对组织 BCM 的支撑，区分业务连续性（业务层面）与 ICT 连续性（技术层面）。
- **NIST SP 800-34 Rev.1**（2010 年 5 月，《Contingency Planning Guide for Federal Information Systems》）：应急计划七步流程：
  1. 制定应急计划策略（contingency planning policy）；
  2. 执行业务影响分析（BIA），识别关键流程、依赖关系与 MTD/RTO/RPO；
  3. 识别预防措施（preventive measures）；
  4. 制定恢复策略（recovery strategies）；
  5. 制定应急计划（IT contingency plan：通知/激活、恢复、回退到正常运行的三阶段程序）；
  6. 计划测试、培训与演练（plan testing, training, and exercises）；
  7. 计划维护（plan maintenance，保持计划与架构变更同步）。
- **演练类型**（NIST 800-34 口径）：桌面演练（tabletop，口头走流程与时间线）、功能/模拟演练（functional，验证特定恢复步骤/备份还原）、全面演练（full-scale / 实战切换，在隔离或受控窗口实际切换业务流量）。生产无授权不做全面切换。
- **核心指标**：
  - **MTD / MTPD**（最长可容忍中断时间）：业务不能接受的最大停摆总时长。
  - **RTO**（恢复时间目标）：从中断发生到业务恢复至规定服务水平的目标时长；实测 RTO 应 ≤ RTO 目标且 < MTD。
  - **RPO**（恢复点目标）：可容忍的数据回退时间量；实测 RPO = 中断发生时间 − **最近可用备份点完成时间**（用 `completionTimestamp`/最后一致时间点，而不是备份任务开始时间或计划 Cron 时间）。
  - **RPO=0 误区**：异步复制/定时快照不能保证 RPO=0，除非有同步复制或事务日志连续归档（PITR）与一致性证明。

## 权限与前提

- 只读核对：`kubectl get`/`describe`、Velero CR 状态与 `velero backup get`/`describe`/`logs`（注意 `velero backup logs` 只读远端对象，但大日志输出写本地文件到 `<EVID_DIR>`，不写敏感数据到公开报告）。
- 隔离恢复抽测前提：独立测试集群或独立命名空间隔离环境（`<DRILL_NAMESPACE>`），验证网络不连通生产写库（防止恢复后重复消费生产队列/双写），临时凭据 `<TEMP_KUBECONFIG>` 使用最小 RBAC；演练结束必须删除演练 Restore/命名空间并清理临时 PV/PVC 与对象存储临时前缀。
- 占位符：`<EVID_DIR>`、`<DRILL_NAMESPACE>`、`<TARGET_NAMESPACE>`、`<BACKUP_NAME>`、`<RESTORE_NAME>`、`<BSL_NAME>`、`<KUBECONFIG>`、`<BACKUP_FILE>`、`<DRILL_CSV>`、`<OUTPUT_JSON>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`。

## 完整命令

1. Velero 只读备份有效性与 BSL 状态核对（生产只读执行；velero CLI 读取默认或 `--kubeconfig` 指定上下文）：

```bash
# 指定只读 kubeconfig，避免误用管理员默认上下文
export KUBECONFIG=<KUBECONFIG>
velero version --client-only
# 列出存储位置（检查 Available 状态、accessMode 与最后同步）
velero get backupstoragelocations -n velero
velero get schedules -n velero
# 查看最近备份列表与详情（检查 status.phase 是否为 Completed，或 PartiallyFailed 的具体原因）
velero backup get -n velero --show-labels
velero backup describe <BACKUP_NAME> -n velero --details
velero backup logs <BACKUP_NAME> -n velero > <EVID_DIR>/<BACKUP_NAME>-velero.log 2>&1
# 用 JSON 格式提取关键字段供脚本解析（Velero CRD JSON，无需额外工具）
kubectl get backups.velero.io -n velero -o json > <EVID_DIR>/velero-backups.json
kubectl get restores.velero.io -n velero -o json > <EVID_DIR>/velero-restores.json
```

2. 数据库备份文件可解析性只读校验（Linux；只验证备份结构，不恢复数据；数据库版本按部署核对）：

```bash
# PostgreSQL 自定义格式 dump：pg_restore -l 只读目录清单，rc=0 表示归档目录可读取（不等于完整数据恢复验证）
pg_restore --list '<BACKUP_FILE>' > <EVID_DIR>/pg_restore_list.txt
echo "pg_restore_list_rc=$?"
# 对清单文件与备份原文件计算 SHA-256，供证据链归档
sha256sum '<BACKUP_FILE>' <EVID_DIR>/pg_restore_list.txt
```

3. 授权隔离靶场恢复抽测模板（**仅授权隔离环境执行**，会创建 Restore 对象并改变 `<DRILL_NAMESPACE>` 状态）：

```bash
# 前提：已获隔离靶场书面授权，kubeconfig 指向隔离集群；--namespace-mappings 避免覆盖同名命名空间
velero restore create <RESTORE_NAME> --from-backup <BACKUP_NAME> \
  --namespace-mappings <TARGET_NAMESPACE>:<DRILL_NAMESPACE> \
  --existing-resource-policy none \
  --wait --wait-timeout 30m
rc=$?
# 记录退出码与最终状态；即使 rc=0 也要在恢复出的服务上做业务健康检查（HTTP 200 / 查询计数）
velero restore describe <RESTORE_NAME> -n velero
velero restore logs <RESTORE_NAME> -n velero > <EVID_DIR>/<RESTORE_NAME>-restore.log 2>&1
# 清理回滚：删除演练 Restore 与目标命名空间中的演练资源（按需执行，确认无生产命名空间）
# velero restore delete <RESTORE_NAME> -n velero
# kubectl delete namespace <DRILL_NAMESPACE>
echo "restore_cli_rc=$rc"
```

4. 离线核对演练记录表的 RTO/RPO 与证据完整性（Python 3 标准库；命令 `python <BCP_CHECK_SCRIPT> <DRILL_CSV> <OUTPUT_JSON>`）：

```python
# bcp_drill_check.py：核对演练记录的 RTO/RPO 是否达标及证据链字段是否齐全（只读）
import csv, json, sys
from datetime import datetime

def ts(s):
    if not s: return None
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None: raise ValueError("missing timezone in " + s)
    return dt

with open(sys.argv[1], encoding="utf-8-sig", newline="") as fh:
    rows = list(csv.DictReader(fh))

results = []
for r in rows:
    outage = ts(r.get("outage_start_at"))
    backup_done = ts(r.get("last_good_backup_at"))
    recovered = ts(r.get("service_restored_at"))
    rto_target = float(r.get("rto_target_min", 0))
    rpo_target = float(r.get("rpo_target_min", 0))
    rto_min = round((recovered - outage).total_seconds() / 60, 2) if recovered and outage else None
    # RPO 数据损失窗口：中断时刻 - 最后可用备份完成时刻；若备份完成晚于中断则记 0（同步备份场景需人工核对）
    rpo_min = max(0.0, round((outage - backup_done).total_seconds() / 60, 2)) if backup_done and outage else None
    missing = [k for k in ("command_log_ref", "output_evidence_sha256", "cleanup_done_at", "operator") if not r.get(k)]
    met = (rto_min is not None and rpo_min is not None
           and rto_min <= rto_target and rpo_min <= rpo_target and not missing)
    results.append({
        "drill_id": r.get("drill_id"), "rto_actual_min": rto_min, "rto_target_min": rto_target,
        "rpo_actual_min": rpo_min, "rpo_target_min": rpo_target,
        "missing_evidence_fields": missing, "rto_rpo_met_and_evidenced": met,
        "claimed_evidence_status": r.get("evidence_status"),
        "status_label_valid": (r.get("evidence_status") == "靶场实测" and met) or r.get("evidence_status") != "靶场实测"
    })

with open(sys.argv[2], "w", encoding="utf-8") as out:
    json.dump(results, out, ensure_ascii=False, indent=2)
print(json.dumps({"drills": len(results), "met": sum(1 for x in results if x["rto_rpo_met_and_evidenced"])}, ensure_ascii=False))
```

## 桌面演练与恢复演练检查表

### A. 桌面演练（Tabletop）检查项

| 检查项 | 判据（满足打勾） | 证据记录 |
| --- | --- | --- |
| 场景注入（Scenario inject）明确且带时间戳 | 场景含故障原因假设（如区域故障/勒索加密/云误删桶）、业务影响假设与时间推进节奏 | 场景脚本编号 `<SCENARIO_DOC>` |
| 角色与职责覆盖 | 明确 Incident Commander、技术恢复、业务决策、公关/法务通报、记录员；替补联系人在值班表内 | 签到表与角色分工记录 |
| RTO/RPO 与升级阈值核对 | 参演人员能说出目标 RTO/RPO、何时触发最高级应急响应、何时启动监管通报计时（衔接 [国际通报时限卡](../法规与标准/HIPAA-GDPR-NIS2-DORA-CRA.md)） | 问答与决策时间线 |
| 外部依赖与沟通渠道 | 演练供应商断供/云工单渠道、带外通信（主 IM 不可用时）是否可用 | 带外联络测试记录 |
| 复盘与改进项闭环 | 每条缺口有 owner、整改期限与下次桌面演练复验日期 | 复盘纪要 SHA-256 |

### B. 恢复抽测（Restore Drill）检查项

| 阶段 | 检查项与判据 | 必须保存的证据 |
| --- | --- | --- |
| 前置准备 | 确认 `<DRILL_NAMESPACE>` 与生产隔离；确认备份完成时间满足 RPO 窗口；记录演练前集群/对象存储快照 | 授权单编号、kubeconfig 上下文指纹、备份 CR JSON |
| 备份完整性 | `Backup.status.phase` 为 `Completed`（或说明 `PartiallyFailed` 项是否影响关键数据）；对象存储 `velero-backup.json` 与 `<name>.tar.gz` 均存在（见库内 Velero 检测映射） | `velero backup describe` 输出、对象清单导出与 SHA-256 |
| 恢复执行 | 记录恢复命令原文、开始/结束时间、CLI 退出码与 `Restore.status.phase`；`PartiallyFailed` 必须逐项解释 | 命令日志 `<LOG_PATH>`、退出码、恢复 CR JSON |
| 业务验证 | 不只看 Pod Running：验证数据库可连接且行数/事务一致性检查通过、关键接口返回预期状态码、权限（RBAC/SA token）与 Secret 引用正常 | 只读业务验证输出（脱敏计数）、HTTP 状态码记录 |
| RTO/RPO 实测 | RTO = `service_restored_at - outage_start_at`；RPO = `outage_start_at - last_good_backup_at`；超目标写根因 | `bcp_drill_check.py` 输出 JSON |
| 清理与回滚 | 删除演练 Restore 与命名空间、检查残留 PV/PVC（`Retain` 策略 PV 不会自动删）、恢复临时防火墙/RBAC | 清理后 `kubectl get pvc,pv -n <DRILL_NAMESPACE>` 空结果证据与清理时间 |

### C. 证据状态分级要求

- 仅按文档填写未实际执行命令的检查表 → `文档核对` 或 `静态摘录`。
- 第三方审计或供应商提供的恢复报告，本团队未复现 → `来源报告`（须写明报告机构与日期）。
- 只有在**授权隔离靶场**实际执行恢复命令并保存命令原文、退出码、原始输出（原始输出留 `work/` 或受控证据目录，检查卡内只写摘要）、环境快照与清理记录后，才可标 `靶场实测`。

## 预期输出或字段样例

合成 `<DRILL_CSV>`：

```csv
drill_id,drill_type,outage_start_at,last_good_backup_at,service_restored_at,rto_target_min,rpo_target_min,command_log_ref,output_evidence_sha256,cleanup_done_at,operator,evidence_status
DRILL-2026-01,restore,2026-12-19T02:00:00Z,2026-12-19T00:00:00Z,2026-12-19T03:10:00Z,90,120,work/drill-logs/run01.log,<SHA256_PLACEHOLDER>,2026-12-19T04:00:00Z,<USER>,靶场实测
```

脚本输出：`{"drills": 1, "met": 1}`（RTO 实测 70 分钟 ≤ 90，RPO 实测 120 分钟 ≤ 120，必填证据字段齐全）。

Velero `Backup` JSON 片段样例（合成）：

```json
{
  "metadata": {"name": "<BACKUP_NAME>", "namespace": "velero", "creationTimestamp": "2026-12-24T00:00:10Z"},
  "spec": {"ttl": "720h0m0s"},
  "status": {"phase": "Completed", "startTimestamp": "2026-12-24T00:00:10Z", "completionTimestamp": "2026-12-24T00:18:42Z", "errors": 0, "warnings": 1}
}
```

## 失败或空结果判据

- `velero backup get` 列表为空：可能是 kubeconfig 指向错误集群、namespace 不是 `velero` 或权限只限某 namespace；先用 `kubectl get backups.velero.io -A` 交叉确认（只读），仍为空记为“未发现任何备份证据”，不得写成“备份正常”。
- `Backup.status.phase = PartiallyFailed`：常见原因包括卷快照失败、PVB 未完成或排除标签 `velero.io/exclude-from-backup=true` 导致漏备关键资源；必须查 `errors/warnings` 计数、`validationErrors` 与 `logs`，不能把 PartiallyFailed 当可恢复全量。
- `pg_restore -l` 返回非 0（如 `input file is too short` / 格式不支持）：说明归档文件损坏或格式参数不匹配（自定义格式 vs SQL 纯文本），纯文本 `.sql` 不能用 `pg_restore`；改用文件校验与隔离库导入测试。
- 恢复 `Completed` 但业务不可用：库内 Velero 拆解指出已存在资源默认跳过、`namespaceMapping` 只改命名空间不一定改 ConfigMap 中的连接串、ServiceAccount token/Secret 与 PVC 绑定有特殊策略；`kubectl get pods` 正常不构成业务恢复证据。
- 权限不足（RBAC `forbidden`）：命令报 `User ... cannot get resource`；仅说明核查账号权限不足，不说明备份不存在，换只读审计角色或要求管理员导出证据。

## 对应事件与日志字段

- Kubernetes API 审计日志（`<LOG_PATH>` 指向审计日志或云审计事件流）：`verb`（`create`/`update`/`patch`/`delete`/`get`）、`objectRef.apiGroup`（`velero.io`）、`objectRef.resource`（`backups`、`restores`、`schedules`、`deletebackuprequests`）、`objectRef.name`、`user.username`、`sourceIPs`（字段名按审计后端核对）、`requestReceivedTimestamp`、`responseStatus.code`。
- Velero CRD 字段：`Backup.status.phase`、`startTimestamp`、`completionTimestamp`、`expiration`、`validationErrors`、`errors`、`warnings`；`Restore.status.phase`、`failureReason`、`errors`、`warnings`；`Schedule.spec.schedule`（Cron）与 `Schedule.status.lastBackup`。
- Kubernetes Event：`involvedObject.name`、`reason`（`<EVENT_ID>` 按 Velero v1.19.0 事件常量核对）、`type`（`Warning`/`Normal`）、`message`（脱敏后抽样）。Velero 服务端日志路径 `<LOG_PATH>` 字段 `ts`/`level`/`msg`/`error`（以 JSON 日志格式部署时核对）。

## 来源与许可

- ISO 22301:2019 *Security and resilience — Business continuity management systems — Requirements*：ISO 目录 <https://www.iso.org/standard/75106.html>（编号以 ISO 检索结果核对），ISO 版权标准，本文只写自写框架概述；取得 2026-12-24。
- ISO/IEC 27031:2011：ISO 官方目录（<https://www.iso.org/> 检索 ISO/IEC 27031），ISO 版权标准，状态写卡时核对；取得 2026-12-24。
- NIST SP 800-34 Rev.1 *Contingency Planning Guide for Federal Information Systems*（2010-05）：<https://csrc.nist.gov/pubs/sp/800/34/r1/final>，NIST 公开出版物；取得 2026-12-24。
- Velero v1.19.0：上游 <https://github.com/velero-io/velero> 标签 `v1.19.0`（提交 `037f46918b63b9d4141e4051a22380802c2d615a`，Apache-2.0，官方文档 <https://velero.io/docs/v1.19/>）；库内原文与拆解见 [上游原文](../../检测响应/事件响应/业务连续性与恢复/上游原文/README.md) 和 [机制与源码拆解](../../检测响应/事件响应/业务连续性与恢复/机制与源码拆解.md)；取得 2026-12-24（库内取得 2026-12-21）。
- PostgreSQL `pg_restore` 文档：<https://www.postgresql.org/docs/current/app-pgrestore.html>（PostgreSQL License）；取得 2026-12-24。
- 本卡检查表与 Python 脚本为项目自写，许可 MIT；取得 2026-12-24。

证据状态：文档核对（Velero 字段与 CLI 参数对照库内 v1.19.0 静态拆解与官方文档；未在真实集群执行备份或恢复）。
