# z/OS SMF 采集与留存检查卡（B-DEEP-107）

适用系统与版本：IBM z/OS（SMF/RACF 版本按现场核对；`SMFPRMxx`、SYS1.MANx 或 SMF 日志流、`IFASMFDP`/`IFASMFDL`/`IFASMFR`） ｜ 权限与前提：授权只读核对 `SMFPRMxx` 与转储输出；不修改 `SMFPRMxx`、不执行 `SET SMF`、不停止 SMF、不删转储与归档数据集；转储作业仅使用经批准的 SMF 副本或授权输出数据集 ｜ 完整命令：见 `## 完整命令`（`D SMF,O`/`D SMF,DS` 只读显示、`IFASMFDP` 离线转储 JCL 骨架、离线自然月留存跨度与空洞核对脚本） ｜ 预期输出或字段样例：已启用 SMF 类型清单、转储时间范围与类型计数、最早/最晚记录时间、6 个自然月覆盖结论、超过 1 小时的时间空洞数 ｜ 失败或空结果判据：类型未启用或转储筛选条件过窄导致空输出属采集缺口；SYS1.MANx 循环覆盖或转储作业失败造成空洞；日志流模式须改用 `IFASMFDL`/`IFASMFR`，不能把空结果判为合规 ｜ 对应事件与日志字段：SMF 记录头 `SMFRTY`/`SMFSubtype`/`SMFID`/`SMFDate`/`SMFTime`、`IFASMFDP` `SYSPRINT` 中的记录计数与日期范围；`<LOG_PATH>`、`<SMF_DUMP>`、`<EVENT_ID>`（写卡时核对） ｜ 来源与许可：IBM z/OS SMF Data Owners and Users Guide 与 `IFASMFDP` 公开文档、《网络安全法》第 21 条日志留存口径、库内 [等保2.0日志审计](../../../安全治理与合规/检查卡/等保2.0日志审计.md)；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

本卡为 [SMF审计检测映射](../检测映射/SMF审计检测映射.md) 的采集与留存执行侧检查卡，对应 `B-DEEP-107`，与 `B-AUDIT-34` 留存要求互补。控制语句与命令语法须按现场 z/OS 版本核对。

## 适用系统与版本

- 采集模式：传统 `SYS1.MANx` 人工/定时转储（`IFASMFDP`）或 SMF 日志流（`IFASMFDL` 从日志流读取、`IFASMFR` 写出日志流）；本卡主给 `IFASMFDP` 骨架并注明日志流差异。
- 配置核对对象：`SMFPRMxx` 中 `SYS(...)`、`TYPE(...)`、`SID`、`ACTIVE`/`PASSIVE`、`INTERVAL`/`MAXDORM`、`DSNAME` 或 `LOGSTREAM` 参数，以及转储作业调度、脱敏归档与访问控制策略。
- 留存口径：网络日志与纳入法定留存的安全审计记录不少于 6 个自然月（按自然月回推，非固定 180 天）；金融等行业的更长期限按现场合规要求核对。
- 占位符：`<SMFPRMxx>`、`<SMF_DUMP>`、`<SMF_JSONL>`、`<EVID_DIR>`、`<LOG_TTL_MONTHS>`、`<SMFID>`、`<USER_ID>`、`<EVENT_ID>`、`<LOG_PATH>`、`<ACCOUNT>`、`<MSGCLASS>`、`<UNIT>`、`<PRI>`、`<SEC>`。

## 权限与前提

- 只读边界：核对 `D SMF,O`/`D SMF,DS` 输出、`SMFPRMxx` 副本与已生成的转储；不执行配置修改、不对在线 `SYS1.MANx` 做 `DISP=OLD` 独占；需要新转储时由授权操作员按变更流程使用经批准的副本或调度作业。
- 证据保管：转储含作业与用户标识，统一放受控 `<EVID_DIR>`；对外只给类型计数、时间覆盖与空洞统计，不复制真实数据集名、账号或命令行。
- 前提：取得 `SMFPRMxx` 副本、转储作业清单、调度窗口、归档保留策略与现场字段字典。

## 完整命令

```text
/* 只读操作员显示：记录生效选项与当前数据集状态 */
D SMF,O
D SMF,DS
```

参数就地说明：`D SMF,O` 显示 `SMFPRMxx` 生效后的选项和启用类型，`D SMF,DS` 显示 SMF 数据集状态；输出交 `<EVID_DIR>` 与批准基线比对，命令形式按现场 z/OS 版本核对。

```jcl
//SMFDUMP  JOB (<ACCOUNT>),'SMF READ ONLY EXTRACT',MSGCLASS=<MSGCLASS>
//DUMP     EXEC PGM=IFASMFDP
//SYSPRINT DD  SYSOUT=*
//INDD     DD  DISP=SHR,DSN=<SMF_DUMP_SOURCE>   <-- 已授权的 SMF 转储/副本，非在线 SYS1.MANx
//OUTDD    DD  DISP=(NEW,CATLG),DSN=<SMF_DUMP>,
//             SPACE=(CYL,(<PRI>,<SEC>)),UNIT=<UNIT>
//SYSIN    DD  *
  INDD(INDD,OPTIONS(DUMP))
  OUTDD(OUTDD,TYPE(80,81,30,14,15,100))
  DATE(DDMMYYYY)
/*
```

参数就地说明：`INDD` 只读共享方式读取已授权转储；`OUTDD` 写出筛选后的离线数据集；`TYPE(...)` 限定核对的记录类型，`DATE(DDMMYYYY)` 按日期过滤（也可加 `TIME(HHMMSS)` 收窄时间窗）；语法与可用选项按现场 z/OS《SMF Data Owners and Users Guide》核对；若本场启用日志流，改查 `IFASMFDL` 语法。

```bash
# 离线留存跨度与空洞核对（输入为脱敏后的 SMF 时间索引 JSONL，每行含 time 与 type）
python3 - <SMF_JSONL> <LOG_TTL_MONTHS> <EVID_DIR>/smf_retention.json <<'PY'
import calendar, json, sys
from datetime import datetime, timezone

path, months, out_path = sys.argv[1:4]
months = int(months)
times, by_type, bad = [], {}, 0
with open(path, encoding='utf-8') as fh:
    for line in fh:
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            dt = datetime.fromisoformat(str(r['time']).replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            times.append(dt.astimezone(timezone.utc))
            by_type[str(r.get('type'))] = by_type.get(str(r.get('type')), 0) + 1
        except (ValueError, KeyError):
            bad += 1
if not times:
    print(json.dumps({'error': 'no_parseable_time', 'bad_lines': bad}))
    sys.exit(2)
times.sort()
latest = times[-1]
idx = latest.year * 12 + (latest.month - 1) - months
y, m = divmod(idx, 12); m += 1
cutoff = latest.replace(year=y, month=m, day=min(latest.day, calendar.monthrange(y, m)[1]))
gaps = [{'from': a.isoformat(), 'to': b.isoformat(), 'gap_sec': int((b-a).total_seconds())}
        for a, b in zip(times, times[1:]) if (b-a).total_seconds() > 3600]
report = {'records': len(times), 'bad_lines': bad, 'type_counts': by_type,
          'earliest_utc': times[0].isoformat(), 'latest_utc': latest.isoformat(),
          'required_cutoff_utc': cutoff.isoformat(), 'covers_required_months': times[0] <= cutoff,
          'gap_over_1h_count': len(gaps), 'top_gaps': sorted(gaps, key=lambda g: g['gap_sec'], reverse=True)[:5]}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(report, out, ensure_ascii=False, indent=2)
print(json.dumps({'records': len(times), 'covers_required_months': report['covers_required_months'], 'gaps': len(gaps)}, ensure_ascii=False))
PY
```

参数就地说明：按自然月计算 `required_cutoff_utc`；`gap_over_1h_count` 为断流候选线索，需与转储作业调度和系统停机窗口核对；`bad_lines` 非零提示解析格式与字典不匹配，不直接判数据损坏。

## 预期输出或字段样例

`D SMF,O` 合成摘录（具体行格式按现场版本核对）：

```text
SMF OPTIONS: SYSTEM=<SMFID>  TYPE(80,81,30,14,15,100 ACTIVE)
             INTERVAL=<MINUTES>  MAXDORM=<MINUTES>
```

留存核对合成输出：

```json
{"records": 1560000, "bad_lines": 0, "type_counts": {"80": 42130, "30": 98200, "100": 15400}, "earliest_utc": "2026-06-20T00:00:00+00:00", "latest_utc": "2026-12-24T02:00:00+00:00", "required_cutoff_utc": "2026-06-24T02:00:00+00:00", "covers_required_months": true, "gap_over_1h_count": 1}
```

## 失败或空结果判据

- 转储输出为空：核对 `INDD` 是否为有效 SMF 副本、`TYPE(...)` 是否包含启用类型、`DATE(...)` 是否在数据覆盖范围内；空输出是覆盖缺口，不能判「无安全事件」。
- `IFASMFDP` 报数据集占用或权限错误：勿对在线 `SYS1.MANx` 做独占读取，改由授权操作员在批准窗口生成副本；结论写「未核实（权限/窗口受限）」。
- `covers_required_months=false` 或空洞集中出现：核对 `SMFPRMxx` 切换周期、转储调度失败记录、DASD/日志流容量、归档保留与恢复演练记录；先排除计划停机与 IPL，再判留存缺口。
- 日志流模式：`IFASMFDP` 不适用时改用 `IFASMFDL`/`IFASMFR`，命令与选项按现场手册核对，不把工具不匹配写成 SMF 未采集。

## 对应事件与日志字段

| 来源 | 事件/类型标识 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| SMF 记录头 | `SMFRTY`（类型）、`SMFSubtype`、`SMFID`/`SYSID`、`SMFDate`、`SMFTime` | 记录长度、标志位、时间区间 | 所有类型记录的时间线基线；字段名与偏移按现场版本核对 |
| `D SMF,O` / `D SMF,DS` | 操作员显示输出 | `TYPE(... ACTIVE/PASSIVE)`、`SID`、`INTERVAL`、`MAXDORM`、`DSNAME`/`LOGSTREAM` | 与批准 `SMFPRMxx` 比对，确认启用类型与切换策略 |
| `IFASMFDP` 作业 `SYSPRINT` | 转储统计 | 读入/写出记录数、跳过记录数、日期时间范围、返回码 | 转储完整性与空洞归因；保留受控副本 |
| 归档与留存台账 | 归档作业与保留策略 | `<LOG_TTL_MONTHS>`、`archive_id`、`restore_test_date`、`retention_lock` | 与 `B-AUDIT-34` 的六个月自然月及防覆盖要求衔接 |

## 来源与许可

- 来源：IBM z/OS《SMF Data Owners and Users Guide》中 `SMFPRMxx`、`IFASMFDP`、`IFASMFDL`、`IFASMFR` 与 `D SMF` 公开文档口径；《中华人民共和国网络安全法》第 21 条第（三）项网络日志留存要求；库内 [等保2.0日志审计](../../../安全治理与合规/检查卡/等保2.0日志审计.md)；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-107`。
- 版本与取得时间：按 z/OS 通用文档口径核对，未取得现场版本手册与真实转储输出；取得时间 2026-12-24。
- 许可：IBM 文档归 IBM 所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 环境的只读核对与授权转储副本分析；不修改 `SMFPRMxx`、不停止 SMF、不删除在线或归档数据集；具体语法按现场版本核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令骨架、留存判据与字段依据公开文档静态核对，未在真实大型机运行 `D SMF`、`IFASMFDP` 或离线脚本。
