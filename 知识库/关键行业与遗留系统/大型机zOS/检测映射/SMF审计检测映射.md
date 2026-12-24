# z/OS SMF 审计检测映射（B-DEEP-107）

适用系统与版本：IBM z/OS（SMF 记录类型与子类型按现场 z/OS 与 RACF/SAF 版本核对；涉及 SMF Type 80/81、Type 30.6、Type 14/15、Type 100 与 `IFASMFDP` 转储） ｜ 权限与前提：只读核对 `SMFPRMxx` 配置、SMF 转储输出与归档留存；不修改 `SMFPRMxx`、不停 SMF、不删除 SYS1.MANx 或日志流、不变更 RACF 审计选项 ｜ 完整命令：见 `## 完整命令` 与 [SMF采集与留存检查卡](../检查卡/SMF采集与留存.md)（`D SMF` 只读显示、`IFASMFDP` 离线转储与 Python 记录分布/空窗核对） ｜ 预期输出或字段样例：`SMFRTY`/子类型、`SMFID`、日期时间、`JobName`/`StepName`、`UserID`、资源名与访问意图、返回码/原因码、SMF 记录类型分布与时间空洞统计 ｜ 失败或空结果判据：某类型未在 `SMFPRMxx` 启用时无记录属配置缺口而非「无活动」；SYS1.MANx 被覆盖或转储作业中断会形成时间空洞；具体类型归属与字段偏移随 z/OS 版本变化，写卡时核对 IBM 手册 ｜ 对应事件与日志字段：SMF Type 80（RACF/SAF 安全与授权）、Type 30.6（作业/步骤资源与终止，子类型按版本核对）、Type 81/14/15/100（按现场版本手册核对归属）、`IFASMFDP` 转储输出；`<LOG_PATH>`、`<EVENT_ID>`（SMF 记录类型/子类型组合，写卡时核对） ｜ 来源与许可：IBM z/OS SMF Data Owners and Users Guide、IBM Security Server RACF Auditor's Guide 与 `IFASMFDP` 公开文档口径；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-107`，与 `B-AUDIT-34` 留存要求互补：本卡给字段与告警方向，采集与留存步骤见 [SMF采集与留存](../检查卡/SMF采集与留存.md)。SMF 记录类型与字段偏移随 z/OS 版本与安装选项变化，下文按「已核对通用口径 + 写卡时核对项」区分，不假定某字段在所有版本固定存在。

## 适用系统与版本

- SMF 记录类型口径（以当前 z/OS《SMF Data Owners and Users Guide》为准）：
  - **Type 80**：RACF/SAF 安全事件（登录/认证、资源授权检查、RACF 管理命令与特权属性变更）的主要来源；字段含安全事件限定符、资源名、访问意图、用户与结果码，具体子类型与 `SMF80` 段内偏移写卡时核对。
  - **Type 30.6**：作业/步骤级的资源使用与终止相关记录（子类型 6 语义以现场版本手册核对），用于与 Type 80 的 `JobName`/`StepName` 关联，识别批处理作业上下文。
  - **Type 81、Type 14/15、Type 100**：按任务清单列为本场需核对的记录类型；各类型归属（如 DASD/I/O、TCP/IP、z/OS UNIX 或中间件）与启用条件随版本和子系统配置而异，写卡时对照本场 `SMFPRMxx` 与 IBM 手册确认，不在此写死语义。
- 采集链路：`SYS1.MANx` 或 SMF 日志流 → `IFASMFDP`/`IFASMFDL`/`IFASMFR` 转储 → 离线归档与 SIEM 解析；`SMFPRMxx` 的 `SYS`、`TYPE`、`SID`、`ACTIVE`/`PASSIVE`、`INTERVAL`/`MAXDORM` 等参数决定记录类型开关与切换频率（写卡时核对）。
- 占位符：`<LOG_PATH>`、`<SMF_DUMP>`、`<SMFPRMxx>`、`<SMFID>`、`<SYSID>`、`<USER_ID>`、`<RACF_GROUP>`、`<DATASET_NAME>`、`<JOB_NAME>`、`<STEP_NAME>`、`<EVENT_ID>`、`<EVID_DIR>`、`<LOG_TTL_MONTHS>`、`<HOSTNAME>`。

## 权限与前提

- 只读边界：只执行只读操作员显示命令与基于已授权转储文件的离线分析；不执行 `SET SMF`、`D SMF` 之外的写类命令、不修改 `SMFPRMxx`、不停止 SMF 采集、不删除或覆盖转储数据集。
- 数据边界：SMF 转储可能含作业命令行、数据集名与用户标识，导出到 `<EVID_DIR>` 后按最小权限保管；正式文档只用占位符与聚合统计。
- 前提：已取得本场 `SMFPRMxx` 副本、SMF 记录类型与字段字典、RACF 审计策略与维护窗口清单、转储作业周期与归档留存策略。

## 完整命令

```jcl
//SMFDUMP  JOB (<ACCOUNT>),'READ ONLY SMF DUMP',MSGCLASS=<MSGCLASS>
//DUMP     EXEC PGM=IFASMFDP
//SYSPRINT DD  SYSOUT=*
//INDD     DD  DISP=OLD,DSN=SYS1.MAN<X>        <-- 只读核对：按现场授权数据集与 COPY 副本替换
//OUTDD    DD  DISP=(NEW,CATLG),DSN=<SMF_DUMP>,
//             SPACE=(CYL,(<PRI>,<SEC>)),UNIT=<UNIT>
//SYSIN    DD  *
  INDD(INDD,OPTIONS(DUMP))
  OUTDD(OUTDD,TYPE(80,81,30,14,15,100))
  DATE(DDMMYYYY)
/*
```

参数就地说明：`IFASMFDP` 将 SMF 数据转储到离线数据集供分析；`INDD`/`OUTDD` 指定输入 SMF 数据集与输出；`OUTDD(...TYPE(...))` 选择记录类型（类型清单须与本场启用类型核对）；`DATE(DDMMYYYY)` 按日期筛选，`TIME(HHMMSS)` 可按时间窗筛选，控制语句语法以现场 z/OS 版本手册为准。生产只读核对应使用经批准的 SMF 副本/转储作业，不直接 `DISP=OLD` 占用正在写入的 `SYS1.MANx`。

```text
D SMF,O          /* 只读显示当前 SMF 选项与已启用记录类型，按现场控制台权限执行 */
D SMF,DS         /* 只读显示 SMF 数据集状态与切换信息（命令形式按 z/OS 版本核对） */
```

参数就地说明：`D SMF,O` 用于核对 `SMFPRMxx` 生效后的记录类型与采集开关；`D SMF,DS` 显示当前 SMF 数据集使用状态。命令输出留存到 `<EVID_DIR>` 供差异核对。

```bash
# 离线分析：输入为已从 SMF 转储导出的脱敏 JSONL（含 type/subtype/time/user/job/resource/access/rc）
python3 - <SMF_JSONL> <LOG_TTL_MONTHS> <OUT> <<'PY'
import calendar, json, sys
from collections import Counter
from datetime import datetime, timezone

path, months, out_path = sys.argv[1:4]
months = int(months)
types, times, privileged, denied = Counter(), [], [], []
with open(path, encoding='utf-8') as fh:
    for line in fh:
        if not line.strip():
            continue
        r = json.loads(line)
        types[f"{r.get('type')}.{r.get('subtype','0')}"] += 1
        try:
            dt = datetime.fromisoformat(str(r.get('time','')).replace('Z','+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            times.append(dt.astimezone(timezone.utc))
        except ValueError:
            continue
        if r.get('access') in ('ALTER','CONTROL','UPDATE') and r.get('resource'):
            privileged.append({'type': r.get('type'), 'user': r.get('user'), 'job': r.get('job'), 'resource': r.get('resource'), 'access': r.get('access')})
        if str(r.get('rc')) not in ('0','00','00000000','None',''):
            denied.append({'type': r.get('type'), 'user': r.get('user'), 'rc': r.get('rc'), 'resource': r.get('resource')})

times.sort()
idx = (times[-1].year*12 + times[-1].month - 1) - months if times else 0
y, m = divmod(idx, 12); m += 1
cutoff = times[-1].replace(year=y, month=m, day=min(times[-1].day, calendar.monthrange(y, m)[1])) if times else None
gaps = [round((b-a).total_seconds(), 1) for a,b in zip(times, times[1:]) if (b-a).total_seconds() > 3600] if times else []
out = {'type_distribution': dict(types.most_common()), 'earliest_utc': times[0].isoformat() if times else None,
       'latest_utc': times[-1].isoformat() if times else None,
       'required_cutoff_utc': cutoff.isoformat() if cutoff else None,
       'covers_required_months': bool(times and times[0] <= cutoff), 'gap_over_1h_count': len(gaps),
       'privileged_access_sample': privileged[:10], 'nonzero_rc_sample': denied[:10]}
with open(out_path, 'w', encoding='utf-8') as outfile:
    json.dump(out, outfile, ensure_ascii=False, indent=2)
print(json.dumps({'records': sum(types.values()), 'types': len(types), 'gaps': len(gaps)}, ensure_ascii=False))
PY
```

参数就地说明：仅对已脱敏的导出 JSONL 统计类型分布、自然月覆盖与 >1 h 空洞；`access` 的高权限取值按现场 RACF 资源访问级别字典核对；`rc` 非零作为授权失败或错误线索，不直接判定攻击；样例只输出前 10 条聚合摘要，避免泄露真实作业与数据集名。

## 预期输出或字段样例

SMF 脱敏记录合成样例（字段名按本场字典映射）：

```json
{"type": 80, "subtype": 0, "smfid": "<SMFID>", "time": "2026-12-24T02:15:03Z", "job": "<JOB_NAME>", "step": "<STEP_NAME>", "user": "<USER_ID>", "resource": "<DATASET_NAME>", "access": "UPDATE", "rc": 0, "event": "<EVENT_ID>", "terminal": "<HOSTNAME>"}
```

离线统计合成输出：

```json
{"type_distribution": {"80.0": 42130, "30.6": 98200, "100.0": 15400}, "earliest_utc": "2026-06-20T00:00:00+00:00", "latest_utc": "2026-12-24T00:00:00+00:00", "required_cutoff_utc": "2026-06-24T00:00:00+00:00", "covers_required_months": true, "gap_over_1h_count": 1}
```

## 失败或空结果判据

- 某 `TYPE` 无记录：先核对 `D SMF,O` 与 `SMFPRMxx` 是否启用该类型；未启用属采集配置缺口，不可写「无该活动」。
- 时间空洞或 `covers_required_months=false`：`SYS1.MANx` 切换/转储作业失败、日志流容量不足或归档删除过早，需核对转储作业日志与归档策略；留存按不少于 6 个自然月及行业更严要求核对。
- 字段缺失或类型语义不符：SMF 记录布局随 z/OS 版本与产品（RACF、ACF2、Top Secret 等 SAF 产品）变化；缺字段时标「字段待核实」，不按其他版本偏移硬解。
- 控制台命令权限不足：只读显示被拒时由授权操作员导出 `D SMF` 输出与 `SMFPRMxx` 副本，结论写「未核实（权限不足）」。

## 对应事件与日志字段

| 来源 | `<EVENT_ID>` / 记录类型 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| SMF Type 80（RACF/SAF） | 类型 80 + 子类型/安全事件限定符（写卡时核对） | `SMFID`/`SYSID`、`time`、`user`/`SAFUserID`、`RACFGroup`、`resource`/`DataSetName`、`access`/`AccessIntent`、`rc`/`reason`、`terminal`/`IPAddr`、`event_qualifier` | 登录、授权检查、特权与 RACF 命令审计；字段偏移与码值以现场版本手册核对 |
| SMF Type 30.6 | 类型 30 子类型 6（语义按版本核对） | `JobName`、`StepName`、`UserID`、`step_start`/`step_end`、`CPU`/`EXCP` 资源计数 | 与 Type 80 按 `JobName`+`StepName`+时间窗关联，还原批处理上下文 |
| SMF Type 81/14/15/100 | 类型与子类型按本场手册核对 | 记录头 `SMFRTY`/`SMFSubtype`/`SMFID`/`SMFTime`、子系统专属字段 | 作为补充观测源；归属与字段写卡时核对，不预设语义 |
| 采集与留存 | `IFASMFDP` 作业日志与转储头 | `INDD`、`OUTDD`、`TYPE`、`DATE`、`TIME`、`dump_sequence`、`earliest/latest_time` | 覆盖完整性与时间空洞核对；与 `B-AUDIT-34` 留存要求衔接 |

## 规则方向与误报对照

- 规则方向：
  1. 特权与敏感资源变更：Type 80 中 `access` 为 `ALTER`/`CONTROL` 或敏感数据集 `UPDATE` 且不在批准维护窗口；关联 RACF 用户属性变更（`<USER_ID>` 被授予特权属性）。
  2. 认证失败后成功：同一 `<USER_ID>` 或来源短时多次非零 `rc` 后出现成功登录/授权，按业务账号与终端白名单分级。
  3. 审计与采集削弱：Type 80 记录量骤降、SMF 类型集合变更、`D SMF` 输出与批准 `SMFPRMxx` 不一致、转储时间空洞。
  4. 作业上下文异常：非排程时段 `<JOB_NAME>` 运行、作业提交用户与历史基线偏离，结合 Type 30.6 与 Type 80 关联。
- 误报与调优：夜间批处理、系统 IPL、RACF 维护与软件升级会产生大量 `ALTER`/特权事件与 SMF 切换；按作业名、排程窗口、变更工单与 `<SMFID>` 建白名单；非零 `rc` 常来自应用重试与权限不足故障，须先排除配置错误；类型分布基线按主机与月份分别建立，避免跨系统比较。本卡未在真实 z/OS 环境运行，规则未实测，证据状态为 `文档核对`。

## 来源与许可

- 来源：IBM z/OS《SMF Data Owners and Users Guide》与《Security Server RACF Auditor's Guide》关于 SMF Type 80/30 与 `IFASMFDP` 的公开文档口径；IBM z/OS 操作员命令 `D SMF` 文档；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-107`。
- 版本与取得时间：按 z/OS 通用文档口径核对，未取得现场版本手册与真实 SMF 转储；取得时间 2026-12-24。
- 许可：IBM 文档归 IBM 所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 环境的只读审计映射与离线转储分析；不修改 `SMFPRMxx`、RACF 策略或生产 SMF 数据集；具体记录类型、子类型与字段偏移以现场版本手册核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令骨架与字段映射依据公开文档静态核对，未在真实大型机或隔离 z/OS 环境运行，`<EVENT_ID>` 与各类型语义须写卡时对照现场手册核对。
