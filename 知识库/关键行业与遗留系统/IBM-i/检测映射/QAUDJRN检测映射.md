# IBM i QAUDJRN 审计检测映射（B-DEEP-108）

适用系统与版本：IBM i（原 AS/400）QSYS/QAUDJRN 审计日志、`QAUDLVL`/`QAUDLVL2` 系统值、`QSECURITY` 与 `*SECADM`/`*AUTL` 权限对象（版本与journal entry type 按现场 IBM i 手册核对） ｜ 权限与前提：只读查询系统值、审计日志与用户/授权列表配置；不执行 `CHGSYSVAL`、`CHGJRN`、`ENDJRN`、`CHGUSRPRF`、`GRTUSRAUT` 或 `RVKUSRAUT`；`DSPJRN ... OUTPUT(*OUTFILE)` 仅写到授权临时库/qtemporary 导出区 ｜ 完整命令：见 `## 完整命令` 与 [IBM_i基线检查卡](../检查卡/IBM_i基线.md)（`DSP SYSVAL`、`DSPJRN` 只读导出、离线 Python 审计条目统计） ｜ 预期输出或字段样例：`QAUDLVL`/`QAUDLVL2` 值、`QSECURITY` 等级、journal code `T` 与 `<ENTRY_TYPE>` 分布、`User`/`Job`/`Object`/`Library`/`Authority`/`Status`/`RemoteAddr` 字段、留存跨度 ｜ 失败或空结果判据：`QAUDLVL`/`QAUDLVL2` 为空或仅含 `*AUTFAIL` 时大量对象访问与命令事件缺失属配置缺口；QAUDJRN 接收器被脱离/未保存造成时间空洞；entry type 字母含义随版本变化，写卡时核对 IBM i Security/Audit Journal 手册 ｜ 对应事件与日志字段：QSYS/QAUDJRN journal code `T`、`<ENTRY_TYPE>`（如 `AF` 授权失败等，其余写卡时核对）、`<EVENT_ID>`（厂商事件号写卡时核对）；`<LOG_PATH>`、`<AUDIT_OUTFILE>`、`<USER_ID>`、`<AUTL>` ｜ 来源与许可：IBM i Security 与 QAUDJRN 审计日志公开文档口径、《网络安全法》第 21 条留存要求；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-108`，与 `B-AUDIT-34` 留存思路对齐；系统值基线检查与只读命令见 [IBM_i基线](../检查卡/IBM_i基线.md)。IBM i 的 QAUDJRN entry type 与 `QAUDLVL` 取值随版本变化，本卡对有把握的类型给出方向性说明，其余用 `<ENTRY_TYPE>` 占位并要求写卡时核对。

## 适用系统与版本

- 审计对象：QSYS/QAUDJRN 审计日志与journal receivers；`QAUDLVL` 常见取值方向包括 `*AUTFAIL`（授权失败）、`*AUTHORITY`（权限变更）、`*CMD`（命令执行）、`*CREATE`（创建对象）、`*DELETE`（删除对象）、`*OBJMAINT`（对象维护）、`*SECURITY`（安全相关）、`*SERVICE`（服务工具）、`*SIGNON`（登录）、`*SYSMGMT`（系统管理）；`QAUDLVL2` 覆盖更细的数据库/网络/保存恢复等类别，具体取值与组合以现场版本手册核对。
- 权限对象：`*SECADM` 特殊权限（安全管理）、`*AUTL` 授权列表、用户配置文件（`CHGUSRPRF`/`CRTUSRPRF`/`DLTUSRPRF`）、对象权限（`CHGAUT`/`GRTUSRAUT`/`RVKUSRAUT`）；`QSECURITY` 安全等级（10–50，按现场基线核对）、`QMAXSIGN`、`QPWDPOLICY`、`QINACTITV`。
- 占位符：`<LOG_PATH>`、`<AUDIT_OUTFILE>`、`<EVID_DIR>`、`<ENTRY_TYPE>`、`<EVENT_ID>`、`<USER_ID>`、`<AUTL>`、`<LIBRARY>`、`<OBJECT>`、`<JOB_NAME>`、`<JOB_NUMBER>`、`<REMOTE_ADDR>`、`<LOG_TTL_MONTHS>`、`<HOSTNAME>`。

## 权限与前提

- 只读边界：仅执行 `DSP SYSVAL`、`DSPJRN`、`DSPUSRPRF`、`DSPAUTL`、`DSPOBJAUT` 一类只读查询；`DSPJRN ... OUTPUT(*OUTFILE)` 输出限制在授权临时库并由授权人员导出脱敏副本；不脱离/删除 journal receiver、不修改系统值或权限、不执行 `CHGJRN`。
- 脱敏：审计导出可能含用户名、对象名、命令字符串与远程地址，正式报告只保留字段占位符与聚合统计。
- 前提：取得现场 IBM i 版本与 QAUDJRN entry type 手册、`<SCOPE_FILE>` 资产清单、维护窗口与变更工单台账、留存与归档策略。

## 完整命令

```text
/* 只读查看审计级别与安全等级系统值（输出留存 <EVID_DIR> 供基线比对） */
DSP SYSVAL QAUDLVL
DSP SYSVAL QAUDLVL2
DSP SYSVAL QSECURITY
DSP SYSVAL QMAXSIGN
DSP SYSVAL QPWDPOLICY
DSP SYSVAL QINACTITV

/* 只读查询 QAUDJRN：journal code T；按现场版本核对 JRNCDE/ENTTYP/OUTPUT 语法 */
DSPJRN JRN(QSYS/QAUDJRN) JRNCDE((T)) OUTPUT(*PRINT)
DSPJRN JRN(QSYS/QAUDJRN) JRNCDE((T)) OUTPUT(*OUTFILE) OUTFILE(QTEMP/<AUDIT_OUTFILE>)
```

参数就地说明：`DSP SYSVAL` 只显示系统值；`DSPJRN` 的 `JRN(QSYS/QAUDJRN)` 指定审计日志，`JRNCDE((T))` 过滤 journal code `T`（QAUDJRN 的审计代码，按现场手册核对），`OUTPUT(*PRINT)` 为只读打印输出，`OUTPUT(*OUTFILE)` 写出到指定 outfile 供离线分析；按时间窗可加 `FROMTIME`/`TOTIME`（语法写卡时核对）。

```text
/* 只读查看有 *SECADM 特殊权限的用户与授权列表配置（按现场权限执行） */
DSPUSRPRF USRPRF(<USER_ID>)
DSPAUTL AUTL(<AUTL>)
DSPOBJAUT OBJ(<LIBRARY>/<OBJECT>) OBJTYPE(*ALL)
```

参数就地说明：`DSPUSRPRF` 显示用户配置文件中的特殊权限（含 `*SECADM`）、组与状态；`DSPAUTL` 显示授权列表成员；`DSPOBJAUT` 显示对象权限；命令输出含真实权限信息，须限定在授权范围并脱敏归档。

```bash
# 离线审计条目统计：输入为从 <AUDIT_OUTFILE> 导出的脱敏 CSV（含 time, entry_type, user, job, object, library, status）
python3 - <AUDIT_CSV> <LOG_TTL_MONTHS> <OUT> <<'PY'
import calendar, csv, json, sys
from collections import Counter
from datetime import datetime, timezone

path, months, out_path = sys.argv[1:4]
months = int(months)
types, times, statuses = Counter(), [], Counter()
with open(path, encoding='utf-8-sig', errors='replace', newline='') as fh:
    for row in csv.DictReader(fh):
        types[row.get('entry_type', '<ENTRY_TYPE>')] += 1
        statuses[row.get('status', '')] += 1
        try:
            dt = datetime.fromisoformat(row['time'].replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            times.append(dt.astimezone(timezone.utc))
        except (ValueError, KeyError):
            continue
times.sort()
if times:
    latest = times[-1]
    idx = latest.year*12 + (latest.month-1) - months
    y, m = divmod(idx, 12); m += 1
    cutoff = latest.replace(year=y, month=m, day=min(latest.day, calendar.monthrange(y, m)[1]))
    gaps = [int((b-a).total_seconds()) for a,b in zip(times, times[1:]) if (b-a).total_seconds() > 3600]
    span = {'earliest_utc': times[0].isoformat(), 'latest_utc': latest.isoformat(),
            'required_cutoff_utc': cutoff.isoformat(), 'covers_required_months': times[0] <= cutoff,
            'gap_over_1h_count': len(gaps)}
else:
    span = {'error': 'no_parseable_time'}
result = {'entry_type_distribution': dict(types.most_common()), 'status_distribution': dict(statuses),
          'retention': span}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps({'rows': sum(types.values()), 'entry_types': len(types)}, ensure_ascii=False))
PY
```

参数就地说明：仅统计 entry type、状态与时间覆盖，不解析命令字符串原文；`gap_over_1h_count` 是断流候选线索，需核对 journal receiver 切换与保存计划；时间列须统一带时区偏移。

## 预期输出或字段样例

系统值合成样例：

```text
QAUDLVL  = *AUTFAIL *AUTHORITY *CMD *CREATE *DELETE *OBJMAINT *SECURITY *SERVICE *SIGNON *SYSMGMT
QAUDLVL2 = <VERIFIED_VALUE>
QSECURITY = 50    QMAXSIGN = 3    QINACTITV = 30
```

QAUDJRN 脱敏条目合成样例（entry type 含义按现场手册核对）：

```json
{"journal_code": "T", "entry_type": "<ENTRY_TYPE>", "time": "2026-12-24T02:15:03Z", "user": "<USER_ID>", "job": "<JOB_NAME>", "job_number": "<JOB_NUMBER>", "object": "<OBJECT>", "library": "<LIBRARY>", "authority": "*CHANGE", "status": "SUCCESS", "remote_addr": "<REMOTE_ADDR>"}
```

## 失败或空结果判据

- `DSPJRN` 无审计条目：先核对 `QAUDLVL`/`QAUDLVL2` 是否启用对应类别、QAUDJRN 是否正在接收、查询时间窗与接收器范围；空结果属配置或采集缺口，不能写「无特权变更」。
- `QSECURITY` 低于批准等级或 `QAUDLVL` 缺少 `*AUTHORITY`/`*SECURITY`/`*SIGNON`：审计覆盖不足，须登记差距并按变更流程整改，不在本卡直接改系统值。
- 留存跨度不足或存在空洞：核对 journal receiver 脱离/保存/删除策略与异地归档；按不少于 6 个自然月与行业更严要求核对。
- entry type 字母含义不确定：不得凭通用记忆把 `<ENTRY_TYPE>` 写死为某动作；对照现场 IBM i 版本《Security》/《Audit Journal》手册补齐映射表后再上线规则。
- `DSPUSRPRF`/`DSPAUTL` 权限不足：由授权安全管理员导出脱敏结果，结论写「未核实（权限不足）」。

## 对应事件与日志字段

| 来源 | `<ENTRY_TYPE>` / 事件标识 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| QAUDJRN | `AF`（授权失败，常见类型；其余写卡时核对） | `User`、`Job`、`JobNumber`、`Object`、`Library`、`ObjectType`、`Authority`、`Status`、`RemoteAddr`、`Timestamp` | 登录失败、对象访问拒绝与越权线索；字段显示名随导出格式核对 |
| QAUDJRN | `*SECADM` 与 `*AUTL` 变更相关条目（`<ENTRY_TYPE>` 写卡时核对） | `User`、`Profile`、`SpecialAuthorities`、`AuthorizationList`、`OldValue`/`NewValue`、`CommandString` | 特权授予/回收与授权列表修改；命令字符串须脱敏保存 |
| QAUDJRN | 对象创建/删除/维护与登录条目（`<ENTRY_TYPE>` 写卡时核对） | `Object`、`Library`、`ObjectType`、`Action`、`Job`、`RemoteAddr`、`SignonStatus` | 与维护窗口、变更工单交叉核对；区分批处理与交互会话 |
| 系统值与维护台账 | `QAUDLVL`、`QAUDLVL2`、`QSECURITY`、`QMAXSIGN`、`QPWDPOLICY`、`QINACTITV` | `value`、`approved_baseline`、`change_ticket_id`、`last_reviewed` | 审计配置基线与留存合规登记 |

## 规则方向与误报对照

- 规则方向：
  1. 特权变更：`*SECADM` 被授予、`<AUTL>` 成员或对象权限变更，且无 `<TICKET_ID>` 与批准维护窗口。
  2. 登录与授权异常：同一 `<USER_ID>` 短时多次授权失败后成功，或来自非常用 `<REMOTE_ADDR>` 的 `*SECADM` 会话。
  3. 对象访问基线偏离：敏感 `<LIBRARY>/<OBJECT>` 在维护窗口外出现创建、删除或 `*CHANGE`/`*ALTER` 级访问，结合 `<JOB_NAME>` 区分批处理与交互。
  4. 审计降级与留存缺口：`QAUDLVL`/`QAUDLVL2` 相对批准基线缩减、`QSECURITY` 下调、QAUDJRN 时间空洞或接收器未归档。
- 误报与调优：软件安装、月度结算批处理、权限复核与灾备恢复演练会造成集中对象权限变更与登录高峰，按作业名、排程窗口与变更工单设白名单； `*AUTFAIL` 常来自应用连接账号口令轮换或配置错误，先排除配置问题；不同 IBM i 版本的 entry type 字典不同，上线前必须完成本场字典核对。本卡未在真实 IBM i 环境运行，规则未实测，证据状态为 `文档核对`。

## 来源与许可

- 来源：IBM i《Security》与 QAUDJRN 审计日志、系统值 `QAUDLVL`/`QAUDLVL2`/`QSECURITY` 及 `DSPJRN`/`DSPUSRPRF`/`DSPAUTL` 公开文档口径；《中华人民共和国网络安全法》第 21 条第（三）项网络日志留存要求；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-108`。
- 版本与取得时间：按 IBM i 通用文档口径核对，未取得现场版本手册与真实审计导出；取得时间 2026-12-24。
- 许可：IBM 文档归 IBM 所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 IBM i 环境的只读审计核对；不修改系统值、权限、用户配置文件或 journal receiver；entry type 与字段以现场版本手册核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令与字段映射依据公开文档静态核对，未在真实 IBM i/AS400 运行；`<ENTRY_TYPE>` 与 `<EVENT_ID>` 须写卡时对照现场手册核对。
