# IBM i 审计与权限基线检查卡（B-DEEP-108）

适用系统与版本：IBM i（原 AS/400）`QAUDLVL`/`QAUDLVL2`、`QSECURITY`、`QMAXSIGN`、`QPWDPOLICY`、`QINACTITV`、QSYS/QAUDJRN 与 `*SECADM`/`*AUTL` 基线（版本按现场核对） ｜ 权限与前提：只读查询系统值、用户/授权列表与审计日志；不执行 `CHGSYSVAL`、`CHGUSRPRF`、`GRTUSRAUT`、`RVKUSRAUT`、`CHGJRN` 或 `ENDJRN`；`DSPJRN ... OUTPUT(*OUTFILE)` 仅写授权临时库 ｜ 完整命令：见 `## 完整命令`（`DSP SYSVAL`、`DSPUSRPRF`、`DSPAUTL`、`DSPJRN` 只读查询与离线基线/留存核对脚本） ｜ 预期输出或字段样例：系统值实际值与批准基线差异、`*SECADM` 授权账号清单占位、`<AUTL>` 成员差异、QAUDJRN 时间覆盖与 entry type 分布 ｜ 失败或空结果判据：系统值查询返回非授权错误时标「未核实」；`QAUDLVL`/`QAUDLVL2` 缩减或 `QSECURITY` 低于批准等级属于基线偏离；QAUDJRN 无记录须先核对审计级别与接收器归档，不能写「无异常」 ｜ 对应事件与日志字段：QSYS/QAUDJRN journal code `T`、`<ENTRY_TYPE>`（写卡时核对）、`QAUDLVL`/`QAUDLVL2`/`QSECURITY`、`*SECADM`、`*AUTL`；`<LOG_PATH>`、`<EVENT_ID>`、`<USER_ID>`、`<AUTL>` ｜ 来源与许可：IBM i Security 与系统值/审计日志公开文档口径、库内 [等保2.0日志审计](../../../安全治理与合规/检查卡/等保2.0日志审计.md) 留存思路；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-108`，字段与告警方向见 [QAUDJRN检测映射](../检测映射/QAUDJRN检测映射.md)。本卡仅做只读基线核对，具体系统值允许范围与安全等级按现场批准基线和 IBM i 版本手册核对。

## 适用系统与版本

- 基线核对项：`QAUDLVL`、`QAUDLVL2`（审计事件类别）、`QSECURITY`（安全等级 10–50）、`QMAXSIGN`（允许失败登录次数）、`QPWDPOLICY`（口令策略）、`QINACTITV`（非活动超时）、`QDATE`/`QTIME`（系统时间基准，对时配置按现场核对）。
- 权限基线：`*SECADM` 特殊权限持有者清单、`*AUTL` 授权列表及其成员、敏感库/对象的 `*ALTER`/`*CHANGE` 权限分配，须与变更工单和岗位矩阵一致。
- 日志基线：QSYS/QAUDJRN 处于活动状态，journal receivers 按策略保存并离线归档，覆盖不少于 6 个自然月（按自然月计算，行业更严要求按现场核对）。
- 占位符：`<AUDIT_OUTFILE>`、`<AUDIT_CSV>`、`<BASELINE_FILE>`、`<EVID_DIR>`、`<OUT>`、`<USER_ID>`、`<AUTL>`、`<LIBRARY>`、`<OBJECT>`、`<ENTRY_TYPE>`、`<EVENT_ID>`、`<LOG_TTL_MONTHS>`、`<HOSTNAME>`。

## 权限与前提

- 只读边界：所有命令均为查询类；禁止修改系统值、用户配置文件、授权列表和 journal receiver；输出文件只落在受控 `<EVID_DIR>` 或授权临时库。
- 证据脱敏：正式报告与检查卡不写真实 `<USER_ID>`、`<AUTL>` 成员、命令原文与远程地址，只写差异计数与占位符。
- 前提：提供 `<BASELINE_FILE>`（批准的系统值与权限基线）、现场 IBM i 版本与 entry type 手册、调度与维护窗口、归档保留策略。

## 完整命令

```text
/* 1) 系统值只读核对 */
DSP SYSVAL QAUDLVL
DSP SYSVAL QAUDLVL2
DSP SYSVAL QSECURITY
DSP SYSVAL QMAXSIGN
DSP SYSVAL QPWDPOLICY
DSP SYSVAL QINACTITV

/* 2) 审计日志与权限只读核对（语法按现场版本核对） */
DSPJRN JRN(QSYS/QAUDJRN) JRNCDE((T)) OUTPUT(*PRINT)
DSPJRN JRN(QSYS/QAUDJRN) JRNCDE((T)) OUTPUT(*OUTFILE) OUTFILE(QTEMP/<AUDIT_OUTFILE>)
DSPUSRPRF USRPRF(<USER_ID>)
DSPAUTL AUTL(<AUTL>)
DSPOBJAUT OBJ(<LIBRARY>/<OBJECT>) OBJTYPE(*ALL)
```

参数就地说明：`DSP SYSVAL` 显示系统值；`DSPJRN` 的 `JRN(QSYS/QAUDJRN)` 与 `JRNCDE((T))` 读取审计日志代码 `T`；`OUTPUT(*OUTFILE)` 生成离线分析用文件；`DSPUSRPRF`/`DSPAUTL`/`DSPOBJAUT` 分别核对 `*SECADM` 权限、授权列表成员与对象权限。

```bash
# 3) 离线系统值基线差异核对：<BASELINE_FILE> 为 JSON，含 approved 对象键与期望值
python3 - <BASELINE_FILE> <AUDIT_CSV> <LOG_TTL_MONTHS> <OUT> <<'PY'
import calendar, csv, json, sys
from datetime import datetime, timezone

baseline_path, audit_csv, months, out_path = sys.argv[1:5]
months = int(months)
approved = json.load(open(baseline_path, encoding='utf-8')).get('approved', {})
actual = json.load(open(baseline_path, encoding='utf-8')).get('actual', {})
diffs = [{'setting': k, 'approved': v, 'actual': actual.get(k)}
         for k, v in approved.items() if str(actual.get(k)) != str(v)]

times, types = [], set()
with open(audit_csv, encoding='utf-8-sig', errors='replace', newline='') as fh:
    for row in csv.DictReader(fh):
        types.add(row.get('entry_type', '<ENTRY_TYPE>'))
        try:
            dt = datetime.fromisoformat(row['time'].replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            times.append(dt.astimezone(timezone.utc))
        except (ValueError, KeyError):
            continue
times.sort()
retention = {}
if times:
    latest = times[-1]
    idx = latest.year*12 + (latest.month-1) - months
    y, m = divmod(idx, 12); m += 1
    cutoff = latest.replace(year=y, month=m, day=min(latest.day, calendar.monthrange(y, m)[1]))
    retention = {'earliest_utc': times[0].isoformat(), 'latest_utc': latest.isoformat(),
                 'required_cutoff_utc': cutoff.isoformat(), 'covers_required_months': times[0] <= cutoff,
                 'gap_over_1h_count': sum(1 for a,b in zip(times, times[1:]) if (b-a).total_seconds() > 3600)}
else:
    retention = {'error': 'no_parseable_time'}
result = {'baseline_diff_count': len(diffs), 'baseline_diffs': diffs,
          'entry_types_seen': sorted(types), 'retention': retention}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps({'baseline_diff_count': len(diffs), 'entry_type_kinds': len(types),
                  'covers_required_months': retention.get('covers_required_months')}, ensure_ascii=False))
PY
```

参数就地说明：`<BASELINE_FILE>` 由授权管理员把 `DSP SYSVAL` 输出映射为 `approved`/`actual` 两节；脚本只输出差异键名与值，不输出 `<USER_ID>`、`<AUTL>` 或命令字符串；`gap_over_1h_count` 为断流线索，需与 journal receiver 切换/保存窗口核对。

## 预期输出或字段样例

系统值基线差异合成样例：

```json
{"baseline_diff_count": 1, "baseline_diffs": [{"setting": "QAUDLVL2", "approved": "<APPROVED_VALUE>", "actual": "<ACTUAL_VALUE>"}], "entry_types_seen": ["<ENTRY_TYPE>"], "retention": {"earliest_utc": "2026-06-20T00:00:00+00:00", "latest_utc": "2026-12-24T02:00:00+00:00", "required_cutoff_utc": "2026-06-24T02:00:00+00:00", "covers_required_months": true, "gap_over_1h_count": 0}}
```

权限登记合成样例（全部占位）：

```text
USER=<USER_ID> SPECIAL_AUTHORITY=*SECADM STATUS=*ENABLED APPROVAL=<TICKET_ID> LAST_REVIEW=<DATE>
AUTL=<AUTL> MEMBER=<USER_ID> AUTHORITY=*USE BASELINE_STATUS=MATCH
```

## 失败或空结果判据

- `DSP SYSVAL`/`DSPJRN`/`DSPUSRPRF` 返回权限不足：结论写「未核实（权限不足）」，由授权安全管理员导出脱敏结果后再判。
- `QAUDLVL`/`QAUDLVL2` 不含 `*AUTHORITY`/`*SECURITY`/`*SIGNON` 等批准类别：`baseline_diff_count` 增加，属审计覆盖不足，须按变更流程补齐，不在本卡执行修改。
- `QSECURITY` 低于批准等级或 `*SECADM` 持有者无 `<TICKET_ID>` 登记：记合规差距与复核项，不直接判入侵。
- `DSPJRN` 空输出或 `covers_required_months=false`：核对审计级别、journal receiver 状态、保存/归档与恢复流程；不写「无异常」。
- entry type 字典未核对：只输出 `<ENTRY_TYPE>` 集合与计数，不把未知类型解释为具体动作。

## 对应事件与日志字段

| 来源 | 事件/类型标识 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| 系统值 | `QAUDLVL`、`QAUDLVL2`、`QSECURITY`、`QMAXSIGN`、`QPWDPOLICY`、`QINACTITV` | `value`、`approved_baseline`、`last_change_ticket` | 审计覆盖与账号安全基线差异核对 |
| 用户与授权 | `*SECADM`、`*AUTL`、`DSPOBJAUT` 输出 | `User`、`Profile`、`SpecialAuthorities`、`AuthorizationList`、`Object`、`Library`、`Authority` | 特权最小化与授权列表成员核对；输出脱敏 |
| QAUDJRN | journal code `T`、`<ENTRY_TYPE>`（写卡时核对） | `Timestamp`、`User`、`Job`、`JobNumber`、`Object`、`Library`、`Status`、`RemoteAddr` | 留存跨度、时间空洞与事件统计；字段以现场手册为准 |
| 留存台账 | journal receiver 保存与归档记录 | `receiver_id`、`save_date`、`archive_id`、`restore_test_date`、`LOG_TTL_MONTHS` | 与 `B-AUDIT-34` 留存思路对齐 |

## 来源与许可

- 来源：IBM i《Security》与 QAUDJRN 审计日志、`DSP SYSVAL`/`DSPJRN`/`DSPUSRPRF`/`DSPAUTL`/`DSPOBJAUT` 公开文档口径；库内 [等保2.0日志审计](../../../安全治理与合规/检查卡/等保2.0日志审计.md) 的自然月留存与证据口径；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-108`。
- 版本与取得时间：按 IBM i 通用文档口径核对，未取得现场版本手册与真实导出；取得时间 2026-12-24。
- 许可：IBM 文档归 IBM 所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 IBM i 环境的只读基线核对；不修改系统值、权限或 journal receiver；命令语法与字段以现场版本手册核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令与基线判据依据公开文档静态核对，未在真实 IBM i/AS400 环境运行；`<ENTRY_TYPE>` 与 `<EVENT_ID>` 须写卡时对照现场手册核对。
