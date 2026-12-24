# 威胁建模：STRIDE / PASTA / 攻击树与控制检测映射模板

适用系统与版本：Microsoft STRIDE 与 STRIDE-per-Element、OWASP PASTA（Process for Attack Simulation and Threat Analysis）七阶段、攻击树（AND/OR 分解）；模板校验脚本为 Python 3 标准库离线运行，与具体产品版本无关 ｜ 权限与前提：只读读取本地建模产物 `<THREAT_MODEL_JSON>` 与架构数据流图，只写 `<REPORT_PATH>`；不扫描、不利用、不连接被测系统 ｜ 完整命令：见 `## 完整命令`（JSON 语法校验、威胁到控制/检测覆盖矩阵自检脚本） ｜ 预期输出或字段样例：每类 STRIDE 覆盖计数、缺失控制/检测引用的威胁编号、`coverage` 汇总 JSON ｜ 失败或空结果判据：`objects`/`threats` 为空、存在无控制或无检测映射的威胁、STRIDE 六类未覆盖或引用了不存在的控制/检测 ID 时应退回补全，不能输出“已覆盖” ｜ 对应事件与日志字段：模板中每条检测项映射到 `<LOG_PATH>` 与 `<EVENT_ID>`（如 4688、Sysmon 1/3、Suricata `alert.signature_id`；写卡时按实际采集核对） ｜ 来源与许可：Microsoft SDL Threat Modeling / STRIDE、OWASP PASTA 与库内规则工程覆盖矩阵（原文许可各从原出处；本卡项目补写，MIT）；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应 `B-DEEP-167`，给出防守视角的建模方法与可填写模板，并说明如何把威胁条目映射到工程控制与检测项。与 `R-ENG-02`（情报驱动建模与红队筹划）分工：本卡只做威胁识别、控制映射与检测覆盖自检，不写攻击实施路径。

## 适用系统与版本

- **STRIDE 六类与安全属性**：Spoofing（身份真实性）、Tampering（完整性）、Repudiation（不可否认性）、Information Disclosure（保密性）、Denial of Service（可用性）、Elevation of Privilege（授权边界）。
- **STRIDE-per-Element**：按数据流图（DFD）元素逐项套用适用威胁类别，而不是对整系统泛泛列举：

| DFD 元素 | 适用 STRIDE 类别 | 典型核对对象 |
| --- | --- | --- |
| 外部实体（External Entity） | S、R | 用户/第三方身份来源、支付/日志签名与抵赖防护 |
| 进程（Process） | S、T、R、I、D、E | 认证、输入校验、异常处理、权限边界、资源配额 |
| 数据存储（Data Store） | T、I、D | 静态加密、访问控制、备份与完整性校验 |
| 数据流（Data Flow） | T、I、D | 传输加密、完整性保护、带宽与超时控制 |

- **PASTA 七阶段**：1 定义业务与合规目标；2 定义技术范围（资产、信任边界、数据流）；3 应用分解（DFD、攻击面清单）；4 威胁分析（STRIDE/攻击树）；5 脆弱性与弱点分析（配置、依赖、已知缺陷）；6 攻击建模（攻击树、 kill chain 视角下的可达路径）；7 风险与影响分析（可能性、影响、控制与残留风险）。防守建模的落点是第 7 阶段之后把每条威胁落到控制项和检测项，并进入迭代复核。
- **攻击树**：根节点是攻击者目标（如“读取 `<DATA_ASSET>`”），子节点为达成方式，OR 表示任一子路径即可达成，AND 表示需同时满足多个条件；叶节点对应可观测行为或前提条件。防守侧用攻击树确定“在哪一层切断最有效、在哪一层必须留检测点”，不记录可执行的攻击步骤。
- **攻击面基线**：记录对外监听端口、协议、认证入口、API 端点、第三方集成、管理接口与信任边界变化；字段含 `asset_id`、`zone`、`protocol`、`auth_required`、`exposure`、`owner`、`last_review`。

## 权限与前提

- 只读读取本地建模文件 `<THREAT_MODEL_JSON>`；脚本仅解析 JSON，不执行建模内容、不访问网络。
- 占位符：`<THREAT_MODEL_JSON>`、`<REPORT_PATH>`、`<DATA_ASSET>`、`<DOMAIN>`、`<LOG_PATH>`、`<EVENT_ID>`、`<ASSET_ID>`、`<CONTROL_ID>`、`<DETECTION_ID>`。资产、账号与地址全部使用占位符或合成示例值。

## 威胁到控制与检测映射模板

`<THREAT_MODEL_JSON>` 结构示例（全部为合成值；`stride` 取 S/T/R/I/D/E 单字母，`control_ids`/`detection_ids` 引用组织控制目录与检测规则目录）：

```json
{
  "system": "<SYSTEM_NAME>",
  "assets": [
    {"asset_id": "<ASSET_ID>", "element": "Process", "zone": "AppTier", "auth_required": true, "owner": "<USER>"}
  ],
  "controls": [
    {"control_id": "CTL-AUTH-01", "description": "强制 MFA 与短期令牌"},
    {"control_id": "CTL-LOG-01", "description": "集中采集认证与关键操作日志"}
  ],
  "detections": [
    {"detection_id": "DET-AUTH-01", "log_path": "<LOG_PATH>", "event_id": "<EVENT_ID>", "signal": "认证失败突增"}
  ],
  "threats": [
    {
      "threat_id": "T-001",
      "element": "Process",
      "stride": "S",
      "goal": "伪造合法身份访问 <DATA_ASSET>",
      "attack_tree_gate": "OR",
      "control_ids": ["CTL-AUTH-01"],
      "detection_ids": ["DET-AUTH-01"],
      "residual_risk": "low"
    }
  ]
}
```

映射判据：
- 每个 `threat_id` 至少映射 1 个预防/纠正控制与 1 个检测项；只有控制没有检测意味着失效不可见，只有检测没有控制意味着风险未收敛。
- `attack_tree_gate` 记录 AND/OR 用于判断切断哪条叶节点能使整条路径失效；AND 路径下只封堵一个叶节点不足以消除风险。
- `residual_risk` 必须与控制覆盖率、检测覆盖率和恢复能力一并评价，不能仅凭存在控制项判为低风险。

## 完整命令

1. 校验模板 JSON 语法（只读，不输出敏感字段）：

```bash
python -m json.tool <THREAT_MODEL_JSON> > /dev/null && echo "threat_model_json=ok"
```

2. 离线自检脚本（保存为 `<SCRIPT_DIR>/check_threat_model.py`，Python 3 标准库；检查 STRIDE 覆盖、映射引用完整性与检测字段占位）：

```python
#!/usr/bin/env python3
"""check_threat_model.py: 检查威胁建模模板的 STRIDE 覆盖与控制/检测引用完整性。
输入: <THREAT_MODEL_JSON>；输出: <REPORT_PATH> 的 coverage JSON；不联网、不执行模板内容。
"""
import json
import sys
from collections import Counter
from pathlib import Path

STRIDE = set("STRIDE")
ELEMENT_MAP = {
    "External Entity": set("SR"),
    "Process": set("STRIDE"),
    "Data Store": set("TID"),
    "Data Flow": set("TID"),
}


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("assets", "controls", "detections", "threats"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"字段缺失或不是列表: {key}")
    return data


def check(data):
    controls = {c["control_id"] for c in data["controls"]}
    detections = {d["detection_id"] for d in data["detections"]}
    errors = []
    by_stride = Counter()
    for t in data["threats"]:
        tid, stride, element = t["threat_id"], t["stride"], t["element"]
        # 逐元素核对 STRIDE 适用性，避免对数据存储写 Spoofing 之类无效条目
        if stride not in ELEMENT_MAP.get(element, STRIDE):
            errors.append(f"{tid}: STRIDE={stride} 不适用于元素={element}")
        by_stride[stride] += 1
        missing_c = set(t.get("control_ids", [])) - controls
        missing_d = set(t.get("detection_ids", [])) - detections
        if missing_c:
            errors.append(f"{tid}: 未定义控制引用 {sorted(missing_c)}")
        if missing_d:
            errors.append(f"{tid}: 未定义检测引用 {sorted(missing_d)}")
        if not t.get("control_ids") or not t.get("detection_ids"):
            errors.append(f"{tid}: 控制或检测映射为空")
    for d in data["detections"]:
        if not d.get("log_path") or not d.get("event_id"):
            errors.append(f"{d['detection_id']}: 缺少 log_path 或 event_id")
    missing_stride = sorted(STRIDE - set(by_stride))
    if missing_stride:
        errors.append("STRIDE 未覆盖: " + ",".join(missing_stride))
    return {
        "threat_count": len(data["threats"]),
        "stride_counts": dict(sorted(by_stride.items())),
        "control_count": len(controls),
        "detection_count": len(detections),
        "errors": errors,
        "coverage": "pass" if not errors else "fail",
    }


def main():
    if len(sys.argv) != 3:
        raise SystemExit("用法: check_threat_model.py <THREAT_MODEL_JSON> <REPORT_PATH>")
    report = check(load(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["coverage"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

运行：

```bash
python <SCRIPT_DIR>/check_threat_model.py <THREAT_MODEL_JSON> <REPORT_PATH>
```

## 预期输出或字段样例

自检报告样例（合成值）：

```json
{
  "threat_count": 6,
  "stride_counts": {"D": 1, "E": 1, "I": 1, "R": 1, "S": 1, "T": 1},
  "control_count": 2,
  "detection_count": 1,
  "errors": [],
  "coverage": "pass"
}
```

当存在缺映射条目时 `coverage` 为 `"fail"`，`errors` 逐条列出 `T-xxx: 控制或检测映射为空` 或 `STRIDE 未覆盖: ...`，脚本退出码为 1。

## 失败或空结果判据

| 现象 | 含义与下一步 |
| --- | --- |
| `python -m json.tool` 报解析错误或 `threats: []` | 模板未完成或 JSON 语法错误；补全资产分解与威胁条目后再跑自检。 |
| `coverage: "fail"` 且提示未定义引用 | 控制目录或检测目录与威胁表不同步；补齐目录项或修正拼写，不删除威胁。 |
| `STRIDE 未覆盖` | 建模只覆盖了部分安全属性；按 DFD 元素重新逐项套用 STRIDE-per-Element。 |
| 提示 `STRIDE 不适用于元素` | 威胁类别与 DFD 元素错配；按元素映射表调整或补充新的 DFD 元素说明。 |
| `detections` 缺 `log_path`/`event_id` | 检测项无法落地核对；写明日志路径占位符与事件 ID（无把握写“写卡时核对”）。 |

## 对应事件与日志字段

| 映射对象 | 路径/通道占位符 | 字段 / `<EVENT_ID>` | 用途 |
| --- | --- | --- | --- |
| Windows 身份与进程 | `<LOG_PATH>`（如 `Security`）、`<EVENT_ID>` 4624/4672/4688 | `TargetUserName`、`LogonType`、`IpAddress`、`CommandLine`、`ParentProcessName` | 对应 S（身份伪造）与 E（权限提升）检测项 |
| Sysmon 进程与网络 | `<LOG_PATH>`、事件 1/3/11 | `Image`、`CommandLine`、`SourceIp`、`DestinationIp`、`TargetFilename` | 对应 T/I 与执行链观测 |
| Linux 认证与执行 | `/var/log/audit/audit.log`、`/var/log/auth.log` | `type=USER_AUTH/EXECVE`、`auid`、`exe`、`res` | 对应主机侧认证与命令审计 |
| 网络旁路 | `<LOG_PATH>`（`eve.json`）、`<EVENT_ID>` = `alert.signature_id` | `event_type`、`src_ip`、`dest_ip`、`dest_port`、`alert.signature` | 对应边界 T/I/D 检测项 |
| 建模产物自身 | `<THREAT_MODEL_JSON>`、`<REPORT_PATH>` | `threat_id`、`stride`、`control_ids`、`detection_ids`、`residual_risk` | 版本化追踪威胁到控制与检测的覆盖关系 |

## 来源与许可

- Microsoft *STRIDE* / *Threat Modeling*（Microsoft Learn，SDL 系列文档），`https://learn.microsoft.com/`；许可见 Microsoft 文档使用条款。
- OWASP *PASTA: Process for Attack Simulation and Threat Analysis*（OWASP，版本以 OWASP 页面核对），`https://owasp.org/`；许可见 OWASP 内容许可。
- 库内参考：[规则工程覆盖矩阵](../../检测响应/检测工程与证据/规则工程/覆盖矩阵.md)、[Windows 安全事件字段](../../检测响应/检测工程与证据/字段与事件/Windows安全事件.md)。
- 本卡模板、自检脚本与字段映射为项目补写，MIT；取得 2026-12-24；脚本仅做本地静态一致性校验，未连接被测系统、未做真实攻防演练验证。
