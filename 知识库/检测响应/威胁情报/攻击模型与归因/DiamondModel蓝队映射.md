# Diamond Model 蓝队映射：四元模型、事件聚类与检测观测

适用系统与版本：Diamond Model of Intrusion Analysis（Caltagirone、Pendergast、Betz，2013 公开论文模型），事件时间统一归一 UTC ISO 8601；离线分析脚本需 Python 3.10+（仅标准库）；日志样例对应 Windows 10/11、Windows Server 2016+（Sysmon 与 Windows 审计）、Zeek（`dns.log`/`conn.log`）与常见 HTTP 代理日志字段 ｜ 权限与前提：读取本地合成或已授权采集的事件 JSON 文件 `<EVENTS_JSON>`，脚本不访问外部网络、不主动探测任何基础设施；聚类结论仅作线索聚合，不直接作为对现实组织或个人的归因 ｜ 完整命令：见 `## 完整命令`（Diamond 四元事件读取、并查集聚类、置信度分档脚本）｜ 预期输出或字段样例：JSON 输出簇数量、每簇成员事件 ID 集合、四顶点代表值集合、命中的元特征与置信度等级（`high`/`medium`/`low`） ｜ 失败或空结果判据：时间字段缺失或解析失败的事件被隔离计入 `unclustered_errors`；共享托管 IP、CDN、公共样本库哈希会造成跨主体错误合并；单 IOC 聚出的大簇不代表同一攻击者；0 个簇通常表示输入为空或字段全空 ｜ 对应事件与日志字段：Sysmon 1（`Image`、`CommandLine`、`ParentImage`、`Hashes`、`ProcessGuid`）、Sysmon 3（`SourceIp`、`DestinationIp`、`DestinationPort`、`ProcessGuid`）、Sysmon 11（`TargetFilename`、`ProcessGuid`、`Hashes`）、Sysmon 22（`QueryName`、`QueryResults`）、Windows Security 4688（`NewProcessName`、`CommandLine`、`ProcessId`）、4624（`TargetUserName`、`IpAddress`、`LogonType`、`LogonId`）、PowerShell 4104（`ScriptBlockText`）、Zeek `conn.log`（`id.orig_h`、`id.resp_h`、`id.resp_p`）/`dns.log`（`query`、`answers`）、代理 `cs-host`/`cs-uri`、CloudTrail `eventSource`/`eventName`/`userIdentity.principalId`/`sourceIPAddress`；通用占位 `<LOG_PATH>` / `<EVENT_ID>` ｜ 来源与许可：The Diamond Model of Intrusion Analysis 原论文（2013）、ATT&CK v20.2 公开 STIX 结构、库内 Sysmon/Windows 事件字段卡；自写正文与脚本 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

Diamond Model 把一次入侵事件（event）拆成四个核心顶点：**Intruder / Adversary（攻击者，本文记作 Intruder）**、**Capability（能力，即恶意软件、漏洞利用、脚本、工具等）**、**Infrastructure（基础设施，即承载能力的域名、IP、托管、邮件中继等）**、**Victim（受害者，即被针对的资产、账号、单位或业务角色）**，四个顶点边两两相连构成菱形，外圈再挂上元特征（meta-features）。蓝队的价值不在于「画出菱形」，而在于把日志里的离散告警投影成四元组后，用**可解释的共享特征做事件聚类（event clustering）**，同时把「聚成一串活动（activity thread / group）」与「归属于某个主体（attribution）」严格分开。

相关入口：[APT 追踪与归因](APT追踪与归因.md)、[Kill Chain 蓝队断点](KillChain蓝队断点.md)、[ATT&CK 四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md)、[Windows 安全事件字段](../../检测工程与证据/字段与事件/Windows安全事件.md)、[Sysmon 事件字段](../../检测工程与证据/字段与事件/Sysmon事件.md)。

## 适用系统与版本

### 四顶点、元特征与日志映射

| 模型元素 | 防守侧含义与判别问题 | 主要日志源与字段 | 常见陷阱 |
| --- | --- | --- | --- |
| Intruder（攻击者） | 谁在发起或受益于这次活动？蓝队通常只能观测到**操作特征**（作息时段/时区、语言/键盘布局、手法熟练度、使用的别名），而非真实身份 | 身份审计 `user.name`（被冒用的内部账号不等于 Intruder 身份！）、外部登录 `source.ip`、操作命令风格 `process.command_line`、时间戳 `timestamp` | 把被入侵的内部账号当 Intruder；把 VPS 地理位置当时区/国籍 |
| Capability（能力） | 用了什么工具、载荷、漏洞、命令序列？区分**公开通用工具**与**独有实现特征** | Sysmon 1 `Hashes`/`CommandLine`、Sysmon 11 `Hashes`/`TargetFilename`、Sysmon 7 `ImageLoaded`（需开启 ImageLoad 采集）、PowerShell 4104 `ScriptBlockText`、文件 SHA-256、ATT&CK technique ID（如 `T1059`） | 只存文件名（`svchost.exe` 仿冒）不算 Capability 指纹；SHA-256 随加壳/重编译即变 |
| Infrastructure（基础设施） | 承载、投递或控制流量的网络与托管节点：域名、IP、URL、证书、邮箱中继、云存储桶 | Sysmon 3 `DestinationIp`/`DestinationPort`、Sysmon 22 `QueryName`/`QueryResults`、DNS `query`/`answers`、Zeek `conn.log` `id.resp_h`/`id.resp_p`、代理 `cs-host`/`cs-uri`/`tls-sni`、邮件头 `Received`/`Authentication-Results` | CDN、公共 DDNS、共享云主机、Tor 出口被多主体复用，单 IP 关联极易误并 |
| Victim（受害者） | 被针对的具体对象：主机资产标签、部门/业务角色、邮箱收件人、外部客户系统（跨单位数据受共享许可限制） | EDR 资产 ID `host.id`/`host.name`、身份目录 `user.name`/组标签、邮件网关收件人域/部门标签、CMDB `asset_criticality` | 把「中招主机」当全部受害者；忽略横向移动后的二次受害目标 |
| Meta：timestamp / phase / result / direction / methodology | `timestamp`（事件发生时间，区分 `ts` 与 `ingest_time`）；`phase`（Kill Chain 阶段或 ATT&CK tactic）；`result`（成功/失败/未知）；`direction`（如 attacker→victim、victim→infrastructure）；`methodology`（钓鱼/漏洞利用/凭据滥用等） | `TimeCreated`/`ts`/`eventTime`；Sysmon `EventID`；EDR 阻断状态字段 `action`/`outcome`；Zeek `conn_state`（如 `SF` vs `REJ`） | 事件时间未归一时区就把跨天活动拆成两段或硬并在一起 |

### 事件聚类与置信度分级

1. **特征权重分层**：高区分度特征（独有载荷配置、特定代码签名证书、独有脚本混淆结构、特定组合 procedure）适合做强边；中区分度特征（域名+解析时间窗重叠、非公共证书指纹）适合条件边；低区分度特征（单一 VPS IP、常见开源 C2 默认端口、通用工具名）只做弱提示，不单独触发合并。
2. **本卡聚类规则（可复现示例）**：输入事件中的 `capabilities`（样本/脚本 SHA-256 列表）与 `infrastructure`（域名或 IP 字符串列表）提取精确值，用**并查集（Union-Find）**做连通分量：两条事件若共享任一 `capabilities` 精确值则合并；若仅共享 `infrastructure` 值且时间差在 `infra_window_hours`（默认 72 小时）内则合并。合并后簇内聚合四顶点的去重值集合。该规则确定性高、便于离线审计，但共享基础设施仍会产生误并，故输出强制附带 `shared_infra_only` 标志提示人工复核。
3. **置信度分级（本卡自定义工程分档，区别于 STIX `confidence` 字段）**：
   - `high`：簇内至少覆盖 3 个不同核心顶点的观测（例如同时具备 Capability 哈希、Infrastructure 域名、Victim 目标面），且支撑观测来自 ≥2 个独立日志源/来源；高置信**聚类**仍不等于高置信主体归因。
   - `medium`：簇内覆盖 2 个顶点，或仅有单一顶点但多事件交叉时间窗一致、独立来源 ≥2。
   - `low`：仅靠单一 IOC/单顶点值串联（如只共享一个 IP 或一个哈希但无其他上下文佐证）。
4. **到 ATT&CK 的映射**：把每条事件的 `techniques` 字段汇总为簇级 ATT&CK 技术集合（编号体系对齐 `v20.2`；v19 起 `T1562` 拆分为 `TA0112` 下 `T1685`–`T1690` 等，跨版本合并旧报告时先查 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) §1.4 的改号表）。技术重叠只反映手法相似，不作为 Intruder 唯一标识。

### 四顶点 → ATT&CK 战术与观测对照表

| Diamond 顶点/边 | 典型观测事件 | 对应 ATT&CK 战术示例（ID 写卡时核对） | 日志字段落点 |
| --- | --- | --- | --- |
| Intruder → Victim（钓鱼/直接投递） | 邮件附件落盘、子进程从 Office 启动 | Initial Access（TA0001，`T1566`）、Execution（TA0002，`T1059`） | 邮件网关 `message-id`/附件 SHA-256；Sysmon 1 `ParentImage`/`CommandLine` |
| Capability → Infrastructure（外联） | 非浏览器进程建立外部连接、解析新发域名 | Command and Control（TA0011，`T1071`） | Sysmon 3 `Image`/`DestinationIp`/`DestinationPort`；Sysmon 22 `QueryName`/`QueryResults` |
| Capability 在 Victim 驻留 | 服务安装、自启动键写入、计划任务创建 | Persistence（TA0003，`T1547`）、Stealth（TA0005） | Sysmon 11 `TargetFilename`、Sysmon 13 `TargetObject`、Security 4698 `TaskName` |
| Infrastructure 内横向扩展（Victim 间） | 远程服务登录、SMB 管理共享写入 | Lateral Movement（TA0008，`T1021`） | Security 4624 `LogonType=3`、5140 `ShareName`；EDR 远程进程 `ProcessGuid` |

## 权限与前提

- 离线只读 `<EVENTS_JSON>`（UTF-8 JSON 数组），不访问被动 DNS、威胁情报平台或沙箱 API；外部富化数据需事先导出到本地并遵守其许可与 TLP 约束。
- 每条事件建议字段：`event_id`（字符串）、`timestamp`（ISO 8601，如 `2026-12-20T10:15:00Z`）、`capabilities`（字符串数组，如 SHA-256 或内部能力标签 `<CAP_ID>`）、`infrastructure`（字符串数组，如域名或 IP 占位值）、`victims`（字符串数组，资产标签 `<ASSET_TAG>`，勿写个人真实姓名）、`intruder_hint`（字符串或空，脱敏标签 `<ACTOR_ALIAS>`）、`techniques`（字符串数组，如 `T1059`）、`source_log`（来源日志类型，如 `sysmon`、`proxy`、`edr`）、`success`（布尔或 `null`）。
- 脚本只输出聚合值与来源统计；真实受害主机名/账号如需脱敏，在导出前映射为 `<HOSTNAME>` / `<ASSET_TAG>` 占位编号。

## 完整命令

运行命令：`python <DIAMOND_SCRIPT> <EVENTS_JSON> <CLUSTERS_JSON> [INFRA_WINDOW_HOURS]`（默认窗口 72 小时；保存为 `<DIAMOND_SCRIPT>`）：

```python
import json, sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

def parse_ts(s):
    # 支持 Z 结尾的 ISO 8601，统一转 UTC 秒级浮点；无时区按 UTC 处理并建议上游先归一
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()

class DSU:
    def __init__(self, n):
        self.p = list(range(n))
    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra

def union_values(index_map, items):
    # 把共享同一非空值的元素两两连通；空字符串不合并（避免「未知字段」粘成一团）
    groups = defaultdict(list)
    for idx, vals in items:
        for v in vals:
            if isinstance(v, str) and v.strip():
                groups[v.strip()].append(idx)
    for members in groups.values():
        for m in members[1:]:
            yield members[0], m

def main(in_p, out_p, win_h=72):
    win_s = float(win_h) * 3600
    raw = json.loads(Path(in_p).read_text(encoding="utf-8-sig"))
    events, errors = [], []
    for i, e in enumerate(raw):
        try:
            if not e.get("timestamp"):
                raise ValueError("missing timestamp")
            ts = parse_ts(e["timestamp"])
            events.append((i, e, ts))
        except Exception as ex:
            errors.append({"index": i, "event_id": e.get("event_id"), "error": str(ex)})
    dsu = DSU(len(events))
    cap_items = [(k, e.get("capabilities") or []) for k, (i, e, ts) in enumerate(events)]
    for a, b in union_values(None, cap_items):
        dsu.union(a, b)
    # 基础设施边额外要求时间差在窗口内，降低历史解析记录把无关活动串起来的概率
    infra_groups = defaultdict(list)
    for k, (i, e, ts) in enumerate(events):
        for v in e.get("infrastructure") or []:
            if isinstance(v, str) and v.strip():
                infra_groups[v.strip()].append((k, ts))
    for v, members in infra_groups.items():
        members.sort(key=lambda x: x[1])
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                if members[b][1] - members[a][1] <= win_s:
                    dsu.union(members[a][0], members[b][0])
                else:
                    break
    clusters = defaultdict(list)
    for k in range(len(events)):
        clusters[dsu.find(k)].append(k)
    out_clusters = []
    for root, members in clusters.items():
        cap, infra, vic, tech, srcs, hints = set(), set(), set(), set(), set(), set()
        edge_types = set()
        for a in range(len(members)):
            ia, ea, _ = events[members[a]]
            for b in range(a + 1, len(members)):
                _, eb, _ = events[members[b]]
                if set(ea.get("capabilities") or []) & set(eb.get("capabilities") or []):
                    edge_types.add("capability")
                if set(ea.get("infrastructure") or []) & set(eb.get("infrastructure") or []):
                    edge_types.add("infrastructure")
        for k in members:
            _, e, _ = events[k]
            cap.update(x for x in (e.get("capabilities") or []) if x)
            infra.update(x for x in (e.get("infrastructure") or []) if x)
            vic.update(x for x in (e.get("victims") or []) if x)
            tech.update(x for x in (e.get("techniques") or []) if x)
            srcs.add(e.get("source_log") or "unknown")
            if e.get("intruder_hint"):
                hints.add(e["intruder_hint"])
        vertices = sum([bool(cap), bool(infra), bool(vic), bool(hints)])
        if vertices >= 3 and len(srcs) >= 2:
            conf = "high"
        elif vertices >= 2 or (vertices >= 1 and len(srcs) >= 2):
            conf = "medium"
        else:
            conf = "low"
        out_clusters.append({
            "cluster_id": f"DM-{len(out_clusters) + 1:04d}",
            "event_ids": [events[k][1].get("event_id", events[k][0]) for k in sorted(members)],
            "event_count": len(members),
            "capabilities": sorted(cap), "infrastructure": sorted(infra), "victims": sorted(vic),
            "intruder_hints": sorted(hints), "techniques": sorted(tech), "sources": sorted(srcs),
            "link_basis": sorted(edge_types) or ["single_event"],
            "shared_infra_only": ("infrastructure" in edge_types and "capability" not in edge_types and len(members) > 1),
            "confidence": conf
        })
    out_clusters.sort(key=lambda c: -c["event_count"])
    out = {"input_events": len(raw), "cluster_count": len(out_clusters),
           "unclustered_errors": errors, "clusters": out_clusters}
    Path(out_p).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 72)
```

说明：`edge_types` 以簇内是否存在共享顶点对判定（O(n²) 比较成员对，单簇事件数极大时可改为倒排集合优化）；`shared_infra_only: true` 表示多事件簇仅靠基础设施连接，未共享样本/能力值，是重点人工复核对象。

## 预期输出或字段样例

合成 `<EVENTS_JSON>`（示例域名与 IP 用保留域/文档网段）：

```json
[
  {"event_id": "EV-1", "timestamp": "2026-12-20T10:00:00Z", "capabilities": ["sha256:<HASH_A>"], "infrastructure": ["cdn.example.invalid"], "victims": ["<ASSET_1>"], "techniques": ["T1059"], "source_log": "sysmon"},
  {"event_id": "EV-2", "timestamp": "2026-12-20T11:00:00Z", "capabilities": ["sha256:<HASH_A>"], "infrastructure": ["203.0.113.10"], "victims": ["<ASSET_2>"], "techniques": ["T1071"], "source_log": "edr"},
  {"event_id": "EV-3", "timestamp": "2026-12-22T12:00:00Z", "capabilities": [], "infrastructure": ["cdn.example.invalid"], "victims": ["<ASSET_3>"], "techniques": ["T1071"], "source_log": "proxy"}
]
```

脚本输出结构样例（`clusters` 首簇）：

```json
{
  "input_events": 3,
  "cluster_count": 1,
  "unclustered_errors": [],
  "clusters": [
    {
      "cluster_id": "DM-0001",
      "event_ids": ["EV-1", "EV-2", "EV-3"],
      "event_count": 3,
      "capabilities": ["sha256:<HASH_A>"],
      "infrastructure": ["203.0.113.10", "cdn.example.invalid"],
      "victims": ["<ASSET_1>", "<ASSET_2>", "<ASSET_3>"],
      "intruder_hints": [],
      "techniques": ["T1059", "T1071"],
      "sources": ["edr", "proxy", "sysmon"],
      "link_basis": ["capability", "infrastructure"],
      "shared_infra_only": false,
      "confidence": "high"
    }
  ]
}
```

（`confidence` 为 `high` 因簇覆盖 Capability、Infrastructure、Victim 三个顶点且来源 ≥2；但这只说明三条事件很可能属于同一技术活动簇，`intruder_hints` 为空，**不可**据此声称已知具体 Intruder 身份。）

## 失败或空结果判据

- **报 `ValueError` 或 `KeyError` 在输入解析层**：脚本对单条坏时间戳容错记入 `unclustered_errors`，但若顶层 JSON 不是数组（例如包了一层 `{"events": [...]}`），`for i, e in enumerate(raw)` 会迭代字典 key 字符串并在 `e.get` 处抛 `AttributeError`。先把输入整理成 JSON 数组再运行。
- **全部事件各成一个单事件簇**：常见原因是 `capabilities`/`infrastructure` 写成了字符串而非数组（字符串会被当成可迭代字符逐字拆散！脚本里 `for v in "abc"` 会把 `'a'`、`'b'`、`'c'` 当值合并或漏合并）——必须保证字段是 JSON 数组，或者上游先做字段类型校验。
- **出现 `cluster_count: 0` 且 `input_events: 0`**：输入为空数组；检查上游日志导出时间窗或查询过滤条件（参照 [事件缺失判据](../../检测工程与证据/字段与事件/事件缺失判据.md) 排查「未发生 / 未采集 / 丢失 / 查询过滤」）。
- **单个大簇吞并大量无关事件**：通常因基础设施里混入公共递归 DNS（如运营商 DNS 地址）、公共 CDN 域、代理出口或公共下载站 URL。先在输入侧剔除已知公共基础设施清单（内部白名单表 `<BENIGN_INFRA_CSV>`）再跑聚类。
- **`unclustered_errors` 非空**：检查时间格式（`2026-13-40` 非法日期、Windows 文件时间或 epoch 秒被当 ISO 字符串传入）。epoch 秒须先转换，跨源时间偏差参考 [跨源对齐](../../检测工程与证据/字段与事件/跨源对齐.md)。
- **`shared_infra_only: true` 且置信度为 `low`**：不可直接派单升级或对客户通报为同一组织行为，需补 Capability（样本哈希/命令特征）或更高区分度的证据（证书、特定路径 pattern）。

## 对应事件与日志字段

| 模型落点 | 数据源/事件 ID | 原始字段 → 归一字段 | 备注与 ATT&CK 映射核对 |
| --- | --- | --- | --- |
| Capability 进程/脚本 | Sysmon 1、Windows 4688、PowerShell 4104、Sysmon 11 | `Hashes`（取 `SHA256=` 项）→ `capabilities`；`CommandLine` → procedure 特征；`TargetFilename` → 文件路径证据 | ATT&CK Execution `T1059`（Command and Scripting Interpreter）；`CommandLine` 需开启 4688 命令行审核策略，否则字段为空 |
| Capability 网络行为 | Sysmon 3、Sysmon 22、Zeek `conn.log`/`dns.log` | `DestinationIp`/`DestinationPort`/`id.resp_h`/`id.resp_p` → `infrastructure`；`QueryName`/`query` → 域名字段 | ATT&CK Command and Control `T1071`（Application Layer Protocol）；ICMP/DNS 隧道另映射对应技术，编号写卡时核对 |
| Intruder 操作时段与账号上下文 | Security 4624/4625/4648、VPN/SSO 登录日志 | `TimeCreated` → `timestamp`（UTC 归一）；`IpAddress`（外部来源 IP）→ `infrastructure`；`TargetUserName` → 被冒用的 Victim 账号而非 Intruder | `LogonType`、`LogonId` 用于把同一会话的进程事件串到同一入侵事件下 |
| Victim 资产标签 | CMDB / EDR 资产清单 | `asset_id`、`business_unit`、`criticality` → `victims` 聚合标签 | 聚类键用稳定 `asset_id` 占位而非主机名模糊匹配 |
| 情报置信与标注 | STIX 2.1 `confidence` / 平台标签 | 0–100 整数（创建者对数据正确性的信心） | 与本卡 `high/medium/low` 聚类置信度分开存字段（如 `cti_confidence` vs `cluster_confidence`），不混写 |

## 来源与许可

- 原论文：Sergio Caltagirone、Andrew Pendergast、Christopher Betz, *The Diamond Model of Intrusion Analysis*, Center for Cyber Intelligence Analysis and Threat Research, 2013-07-01，公开 PDF 地址 `https://www.threatintel.com/wp-content/uploads/2013/07/diamond.pdf`（作者公开论文；原文版权归作者，模型思想引用注明出处），取得时间 2026-12-24。
- ATT&CK 编号与战术对照：`mitre-attack/attack-stix-data` `v20.2`（提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`，MITRE ATT&CK 许可），本地结构与改号核对见 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) 及其归档 LICENSE（MITRE ATT&CK 许可，独立归档，不并入本卡 MIT 内容）；取得时间 2026-12-24。
- Windows / Sysmon 事件字段核对：库内 [Windows 安全事件字段](../../检测工程与证据/字段与事件/Windows安全事件.md)、[Sysmon 事件字段](../../检测工程与证据/字段与事件/Sysmon事件.md) 及 Microsoft Learn 事件文档、`https://learn.microsoft.com/sysinternals/downloads/sysmon`（Sysinternals 许可）；取得时间 2026-12-24。
- 本卡正文与 Python 聚类脚本为项目自写，采用 MIT；适用条件：用于自有或授权环境的事件聚类、教学与检测映射，不把自动聚类结果直接当作对具体现实主体或地域的归因结论。证据状态：**文档核对**（脚本经本地合成样例逻辑核对，未在真实靶场或生产 SIEM 上运行）。
