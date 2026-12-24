# MPC 与 PSI 机制、日志字段与隐私边界

适用系统与版本：多方安全计算（MPC）与隐私集合求交（PSI）协议与框架，固定版本示例为 SecretFlow 1.x（示例锁定 `v1.8.0`，以部署清单核对）与 OpenMined 生态（OpenMined/psi 0.4.x、PySyft 0.8.x，版本以锁定清单核对）；涵盖秘密共享、不经意传输（OT）、乱码电路/GMW/SPDZ 类协议与 ECDH/KKRT 等 PSI 协议 ｜ 权限与前提：只读核对任务配置（协议、参与方、接收方）、运行日志导出与审计字段；不接触参与方原始输入输出、不执行真实 PSI 任务、不导出交集明细 ｜ 完整命令：见 `## 完整命令`（`pip show`/`python -c` 核对版本、`jq` 聚合任务日志、离线 Python 检查日志是否含明文输入与隐私边界字段） ｜ 预期输出或字段样例：任务 ID、协议、角色、输入/输出行数、交集计数、接收方、耗时/轮数/通信量、输入承诺哈希、结果状态；合成 JSON 样例 ｜ 失败或空结果判据：`intersection_count=0` 可能是集合无交集、编码/哈希域不一致或输入为空，不代表实现失败；日志缺字段可能是埋点未开；日志中出现原始值/盐/中间份额属隐私边界违规而非「调试方便」；小交集时交集大小泄露与成员推断风险需结合 DP 或无结果策略评估 ｜ 对应事件与日志字段：`<MPC_LOG_JSONL>`（`time`、`job_id`、`party_id`、`peer_party_id`、`protocol`、`role`、`input_rows`、`output_rows`、`intersection_count`、`output_recipient`、`result`、`elapsed_ms`、`round_count`、`comm_bytes`、`input_commitment`、`config_hash`）；框架审计/调度日志 `<LOG_PATH>` 与参与方接入日志；OT/PSI 服务审计字段 ｜ 来源与许可：SecretFlow 官方文档与论文（隐语/SecretFlow 开源项目）、OpenMined PSI/PySyft 仓库文档、OT/PSI 经典论文与 RFC/协议说明；自写脚本 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-130`，沉淀 MPC/PSI 机制要点、参与方输入/输出日志字段与隐私边界说明，并给出可离线核对日志字段的检查命令。协议实现细节与 API 以固定版本官方文档与源码为准（写卡时核对）；本卡未运行 SecretFlow 或 OpenMined 任务。

## 适用系统与版本

- **秘密共享（Secret Sharing）**：
  - **加法秘密共享**：将秘密 `x` 拆成 `n` 份，使 `x = x_1 + ... + x_n mod p`（或按位 XOR 共享）；单个参与方无法恢复秘密，加法与线性运算可在本地份额上进行，乘法需要交互（如 Beaver 三元组）。
  - **Shamir 秘密共享**：在有限域上用次数 `t-1` 的多项式 `f` 使 `f(0)=x`，分发 `f(i)` 给参与方；任意 `t` 方恢复，少于 `t` 方无信息。需要可信分发者生成多项式，可通过重分享（resharing）支持动态参与方。
  - **复制秘密共享（Replicated Secret Sharing）**：常见于诚实多数（honest-majority）3 方协议（如 ABY3），每方持有多个份额副本，通信/计算效率较高。
- **不经意传输（Oblivious Transfer, OT）**：
  - **1-out-of-2 OT**：发送方有 `(m0, m1)`，接收方有选择位 `b`，执行后接收方仅得到 `m_b`，发送方不知 `b`；是 GMW、OT-based PSI 与混淆电路的基础工具。
  - **OT 扩展（OT Extension，如 IKNP/ALSZ）**：用少量基础 OT（base OT，依赖公钥操作）扩展为大量对称密码学 OT，降低通信/计算成本；base OT 的安全依赖 STD/DDH 等假设。
  - **隐私含义**：OT 保证接收方不能得知未选消息（半诚实模型下），发送方不能得知接收方选择；恶意安全需要认证/一致性检查（如 SPDZ 的 MAC 份额）。
- **MPC 协议族与安全边界**：
  - **混淆电路（Yao's Garbled Circuits）**：适合两方函数求值，混淆表与 OT 结合；主要半诚实安全，恶意安全需要认证混淆（如 Authenticated Garbled Circuit）与额外轮次。
  - **GMW/BGW/SPDZ**：GMW 支持多方/布尔电路；BGW 基于 Shamir 共享支持诚实多数；SPDZ 系列使用 MAC 认证份额，适用于不诚实多数（dishonest majority）下的恶意模型，代价是份额与通信开销增加。
  - **安全模型与威胁模型**：必须明确记录半诚实（semi-honest）/恶意（malicious）、容忍腐败参与方数量（`t < n` 或 `t < n/3`）、是否允许中止（abort）、是否隐藏参与方身份；**合成输出/输出可见性**也是协议设计的一部分（仅接收方获得交集还是所有方获得），日志需与之对应。
- **PSI（Private Set Intersection）与 PSI-CA**：
  - **哈希/朴素交集**：直接对元素做哈希后交换，若输入空间小（手机号、身份证号、邮箱）可被字典枚举或彩虹表还原，**不能视为安全 PSI**，只适用于高熵随机标识并在受控环境验证。
  - **DH/ECDH PSI（如基于交换加密的 PSI）**：双方对集合元素做 `H(x)^a` 与 `H(x)^ab` 交换，接收方得到交集；通常半诚实安全，需明确曲线/群参数与哈希到群规则。
  - **OT-based PSI（如 KKRT/BKKRT）**：基于 OT 扩展与 OPRF，适合较大集合，通信开销随集合规模增长；需核对参数（安全参数、桶数/哈希数）与实现版本。
  - **OPRF-based PSI**：客户端对输入做盲化后请求 OPRF 评估，适合不平衡集合/移动端场景；需核对是否允许服务端看到客户端 OPRF 请求的历史链接性。
  - **PSI-CA（Cardinality）与输出边界**：PSI 本身泄露交集内容（以及交集大小），PSI-CA 只输出交集大小；小交集或空交集的计数本身也可能泄露成员信息，必要时叠加差分隐私或仅对授权方输出。
- **框架固定版本与配置要点**（版本按部署锁定清单核对）：
  - **SecretFlow 1.x（示例 `v1.8.0`）**：由 `SPU`（安全计算单元，支持多种 MPC 协议/半诚实与恶意配置）与 `PSI` 组件组成，PSI 支持 ECDH、KKRT 等协议以及由可信第三方节点编排的模式；部署形态含单机模拟（`alice`/`bob`）与集群（`ray`/`kuscia`）。任务配置中的 `protocol`、`receiver`/`output_owner`、`input_party`、连接与证书、日志与审计开关会决定泄露面与观测字段；具体类名、参数名与默认协议以该版本官方文档/源码核对。
  - **OpenMined PSI / PySyft**：OpenMined PSI 提供 C++/Python 绑定的 PSI 实现与示例，PySyft 提供联邦协作与数据隐私实验框架；示例版本号以仓库 tag/依赖锁文件核对。其日志/审计能力与 SecretFlow 不同，接入时应单独核对哪些字段落在本地、哪些会进中心调度日志。

## 权限与前提

- 只读访问脱敏后的任务配置、调度日志、参与方审计导出 `<MPC_LOG_JSONL>` 与 `<CONFIG_FILE>`；日志中只应有计数、哈希承诺与状态，不应有原始输入/输出值。
- 不运行真实 PSI/MPC 任务、不读取参与方原始数据集、不解密交集结果；如需验证检测脚本，使用合成占位数据并放在隔离目录。
- 占位符：`<MPC_LOG_JSONL>`、`<CONFIG_FILE>`、`<OUTPUT_JSON>`、`<JOB_ID>`、`<PARTY_ID>`、`<PEER_PARTY_ID>`、`<PROTOCOL>`、`<INPUT_PARTY>`、`<OUTPUT_RECIPIENT>`、`<LOG_PATH>`、`<HOSTNAME>`、`<USER>`、`<EVENT_ID>`。

## 完整命令

1. 版本与依赖只读核对（在隔离虚拟环境或只读检查依赖清单；不启动任务）：

```bash
# 查看已安装版本与分发来源，确认锁定的 SecretFlow/OpenMined 版本与配置一致
python3 -m pip show secretflow 2>/dev/null | sed -n '1,12p'
python3 -m pip show openmined-psi 2>/dev/null | sed -n '1,12p'
python3 -m pip show syft 2>/dev/null | sed -n '1,12p'
# 读锁文件/镜像标签中的版本号（部署清单占位）
jq -r '.packages[]? | select(.name|test("secretflow|psi|syft";"i")) | "\(.name)==\(.version)"' <CONFIG_FILE> 2>/dev/null | sort -u
```

2. 检查任务配置是否明确协议、参与方、输出归属与安全模型（只读 `grep`/`jq`，字段名按实际配置格式核对）：

```bash
# YAML/JSON 配置关键字段检索：输出接收方、协议、安全模型、日志/审计开关
grep -n -iE 'protocol|secure_mode|semi_honest|malicious|receiver|output_owner|output_recipient|audit|log_level|input_party|role' <CONFIG_FILE> | head -n 80

# 示例配置片段（仅示意，具体字段名按 SecretFlow 固定版本文档核对；不写入真实地址与密钥）
cat <<'EOF' >/dev/null
job:
  name: <JOB_ID>
  protocol: <PROTOCOL>          # 例：ecdh / kkrt；必须与版本支持的能力一致
  security_model: semi_honest   # semi_honest / malicious；恶意模型需协议支持
parties:
  - id: <PARTY_ID>              # 输入方
  - id: <PEER_PARTY_ID>         # 对方
output:
  recipient: <OUTPUT_RECIPIENT> # 仅授权接收方可见交集结果
  cardinality_only: false       # true 时只输出交集计数（PSI-CA）
audit:
  log_input_values: false       # 禁止将原始输入写入日志
  log_output_values: false      # 禁止将交集明细写入日志
  log_level: INFO
EOF
```

3. 用 `jq` 聚合日志中的任务规模、输出归属与异常（只读）：

```bash
# 按协议/结果汇总任务数与交集计数分布（仅看字段，不展开原始输入）
jq -r '[.protocol // "<UNKNOWN>", .result // "<NONE>"] | @tsv' <MPC_LOG_JSONL> \
  | sort | uniq -c | sort -nr

# 找出交集计数大于 0 但输出接收方不在授权清单中的记录
jq -c 'select(.intersection_count > 0 and (.output_recipient // "") != "") |
       {job_id, party_id, protocol, intersection_count, output_recipient, result}' <MPC_LOG_JSONL> \
  | head -n 50

# 检查哪类协议/任务未带审计字段（commitment/config_hash/round_count）
jq -r 'select((.input_commitment // "") == "" or (.config_hash // "") == "") |
       [.job_id // "<MISSING_JOB>", .protocol // "", .party_id // ""] | @tsv' <MPC_LOG_JSONL> | head -n 30
```

4. 离线隐私边界与日志字段核对脚本。保存为 `<PSI_LOG_CHECK>`，命令 `python <PSI_LOG_CHECK> <MPC_LOG_JSONL> <OUTPUT_JSON>`：

```bash
python3 - <MPC_LOG_JSONL> <OUTPUT_JSON> <<'PY'
# psi_log_boundary_check.py：检查 MPC/PSI 日志字段完整性、输出归属与疑似明文泄露
import json, re, sys

# 仅用于检测日志中是否出现高熵/长明文或已知敏感模式；命中只报计数与字段名，不回显原值
SUSPICIOUS_FIELDS = ("input", "output", "intersection", "values", "plaintext",
                     "phone", "email", "id_number", "raw", "records", "share")
SENSITIVE_PATTERN = re.compile(
    r"(?:\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b)|"
    r"(?:\b1[3-9]\d{9}\b)|"
    r"(?:\b\d{17}[\dXx]\b)|"
    r"(?:eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"
)
REQUIRED = ("time", "job_id", "party_id", "protocol", "role", "input_rows",
            "output_rows", "intersection_count", "result")

def load_jsonl(path):
    rows, bad = [], 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    return rows, bad

def walk_strings(obj, prefix=""):
    # 递归遍历 JSON 值，仅输出字段路径与命中的模式类型，不输出值本身
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, f"{prefix}[{i}]")
    elif isinstance(obj, str):
        yield prefix, obj

def main(path, out_path):
    rows, bad = load_jsonl(path)
    missing_fields, suspicious_field_hits, sensitive_hits = [], [], []
    output_recipient_gaps, negative_or_null_counts, high_comm = [], [], []
    protocols = {}
    for r in rows:
        jid = str(r.get("job_id", "<MISSING_JOB>"))
        absent = [k for k in REQUIRED if r.get(k) in (None, "")]
        if absent:
            missing_fields.append({"job_id": jid, "missing": absent})
        for path_, value in walk_strings(r):
            leaf = path_.split(".")[-1].split("[")[0].lower()
            if leaf in SUSPICIOUS_FIELDS and value not in ("", "false", "true"):
                # 允许哈希/承诺字段名以 hash/commitment 结尾的路径；其余原始数组/大字符串列为可疑
                if not leaf.endswith(("hash", "commitment", "digest")):
                    suspicious_field_hits.append({"job_id": jid, "field": path_})
            if isinstance(value, str) and SENSITIVE_PATTERN.search(value):
                # 只记录字段路径与模式名，避免把敏感值写进报告
                sensitive_hits.append({"job_id": jid, "field": path_})
        ic = r.get("intersection_count")
        if ic is None or (isinstance(ic, int) and ic < 0):
            negative_or_null_counts.append({"job_id": jid, "intersection_count": ic})
        if ic and not str(r.get("output_recipient", "")).strip():
            output_recipient_gaps.append({"job_id": jid, "intersection_count": ic})
        if isinstance(r.get("comm_bytes"), int) and r.get("comm_bytes") > 1024 * 1024 * 1024:
            high_comm.append({"job_id": jid, "comm_bytes": r.get("comm_bytes")})
        protocols[str(r.get("protocol", "<UNKNOWN>"))] = protocols.get(str(r.get("protocol", "<UNKNOWN>")), 0) + 1
    result = {
        "rows": len(rows), "malformed_lines": bad,
        "protocols": protocols,
        "missing_required_fields": missing_fields[:30],
        "suspicious_raw_field_paths": suspicious_field_hits[:50],
        "sensitive_pattern_hits": sensitive_hits[:50],
        "intersection_without_output_recipient": output_recipient_gaps[:30],
        "invalid_intersection_count": negative_or_null_counts[:30],
        "very_large_comm_bytes": high_comm[:20],
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python psi_log_boundary_check.py <MPC_LOG_JSONL> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2])
PY
```

参数就地说明：`purpose` 检查只识别常见邮箱/手机号/身份证/ JWT 形态，命中不代表一定泄露真实数据（可能是合成测试值或哈希文本误匹配），需复核字段语义；`suspicious_raw_field_paths` 可能把 `input_rows` 之外的自定义统计字段误列，需结合 Schema 排除；脚本不输出命中的具体敏感值，便于在受控环境运行。

## 预期输出或字段样例

任务日志单行（占位与合成值）：

```json
{"time":"2026-12-24T03:00:00Z","job_id":"<JOB_ID>","party_id":"<PARTY_ID>","peer_party_id":"<PEER_PARTY_ID>","protocol":"ecdh","role":"receiver","security_model":"semi_honest","input_rows":1200,"output_rows":37,"intersection_count":37,"output_recipient":"<PARTY_ID>","result":"ok","elapsed_ms":840,"round_count":3,"comm_bytes":5242880,"input_commitment":"<HASH>","config_hash":"<CONFIG_HASH>"}
```

离线脚本合成输出：

```json
{
  "rows": 42,
  "malformed_lines": 0,
  "protocols": {"ecdh": 30, "kkrt": 12},
  "missing_required_fields": [{"job_id":"<JOB_ID_2>","missing":["output_recipient"]}],
  "suspicious_raw_field_paths": [{"job_id":"<JOB_ID_3>","field":"debug.sample_value"}],
  "sensitive_pattern_hits": [],
  "intersection_without_output_recipient": [{"job_id":"<JOB_ID_4>","intersection_count":3}],
  "invalid_intersection_count": [{"job_id":"<JOB_ID_5>","intersection_count":-1}],
  "very_large_comm_bytes": [{"job_id":"<JOB_ID_6>","comm_bytes":2147483648}]
}
```

## 失败或空结果判据

- **`intersection_count=0` 或 `output_rows=0`**：可能真实无交集、输入为空、空字符串/大小写/编码（UTF-8 归一化、电话号码格式、去空格）不一致，或两侧使用不同的哈希盐/域。先核对 `input_rows` 与配置中的编码/哈希规则，再判断实现是否异常；空交集也会泄露「无匹配」信息，是否可输出需按制度确认。
- **`missing_required_fields`**：可能是日志埋点未覆盖该路径（如只在中心调度记录、参与方日志缺省），需补日志 Schema，不能据此断言任务未发生。若 `job_id` 缺失则无法关联各参与方记录，优先整改。
- **`suspicious_raw_field_paths`**：若确认是原始输入/输出明细或中间份额落入日志，属于隐私边界违规：应停止该任务日志外传、轮换相关会话/密钥、按事件流程清理日志副本，并在配置中关闭调试字段。若只是字段名误匹配（如 `input_rows` 被自定义规则命中），更新检查白名单。
- **`intersection_without_output_recipient`**：只在 `intersection_count>0` 但未记录接收方时报告；若协议设计为双方都获得交集（对称 PSI）则接收方应为双方，需补记；若日志仅写计数而未记录谁收到明细，需结合框架审计补证。
- **`invalid_intersection_count`**：`-1`/空值可能表示任务失败或中止（abort）状态编码，应优先看 `result`/`error_code`；不能当作负交集。
- **`very_large_comm_bytes`**：可能是大集合正常开销（OT 扩展/KKRT 通信量随规模增长），也可能是协议参数或对端异常导致通信放大；结合 `input_rows`、协议预期与网络监控核对，不直接定性为攻击。
- **版本差异与协议不支持**：SecretFlow 不同版本对恶意安全、PSI 协议（ECDH/KKRT 等）与输出归属参数支持不同；配置字段缺失或报「unsupported protocol」时按固定版本文档核对，不要按其他版本参数硬套。
- **权限/空日志**：日志文件权限不足、任务调度器未开启审计或导出空文件时，脚本输出 `rows=0` 仅表示未观测到，需核对日志采集链路与保留期，而不是写「无 MPC 任务」。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 隐私边界与注意点 |
| --- | --- | --- | --- |
| 参与方/调度审计 `<MPC_LOG_JSONL>` / `<LOG_PATH>` | `time`、`job_id`、`party_id`、`peer_party_id`、`protocol`、`role`（`sender`/`receiver`/`participant`）、`security_model`、`input_rows`、`output_rows`、`intersection_count`、`output_recipient`、`result`、`error_code`、`elapsed_ms`、`round_count`、`comm_bytes`、`input_commitment`、`config_hash` | 证明任务按约定协议执行、输出只给授权方、可追溯与容量观测 | 严禁记录原始输入/输出元素、未加盐哈希、Secrets、中间秘密份额、OT 选择位与 Beaver 三元组；`input_commitment` 用随机盐 HMAC 或承诺值，避免可枚举还原 |
| 配置 `<CONFIG_FILE>` | `protocol`、`security_model`、`receiver`/`output_recipient`、`input_party`、`cardinality_only`、`audit.log_input_values=false`、`log_level` | 核对隐私边界与协议选择 | 配置中不放明文凭证；密钥/证书放密钥管理系统并只引用 ID |
| 任务输出（受控） | 交集明细/交集计数、输出接收方、交付时间戳 | 业务交付 | 交集明细仅在授权接收方可见，传输加密并限定保存期限；同意与用途绑定，避免二次使用超出原目的 |
| 框架/调度服务日志 `<LOG_PATH>` | 任务创建/取消/失败、参与方注册、连接/证书校验、`user`、`source_ip`、`result` | 核对谁发起/取消任务、是否有未授权参与方 | 只记录主体 ID 与来源，不记录请求体；取消/失败任务也要留审计 |
| OT/PSI 网络与性能监控 | `round_count`、`comm_bytes`、`elapsed_ms`、连接目标 `<PEER_PARTY_ID>`、TLS 握手信息 | 异常通信放大、拒绝服务与参与方异常 | 只保留元数据；不要抓取包含协议载荷的 pcap 入库 |
| 密钥/证书系统 `<EVENT_ID>` | 参与方证书签发/吊销、任务证书加载、密钥轮换 | 证明参与方身份与生命周期 | 证书私钥不入日志；吊销后应拒绝新任务 |

检测规则方向（静态摘录级，未实测）：(1) 日志字段路径命中原始值/敏感模式（上述扫描）或调试级别被切换为 `DEBUG` 且开启输入采样，按隐私边界违规告警；(2) `output_recipient` 与配置授权不一致、非预期 `party_id` 加入任务或证书校验失败后重试成功；(3) `intersection_count` 在无业务变更时反复为 1 或极小值（成员推断风险，需结合业务与 DP 策略复核，不直接定性）；(4) 单任务 `comm_bytes`/`round_count` 异常放大或任务取消率突增（可能的资源耗尽或协议滥用）。误报来源：任务变更窗口、合法新增参与方、日志聚合重复。

## 来源与许可

- SecretFlow（隐语）官方文档与仓库：<https://secretflow.readthedocs.io/>、<https://github.com/secretflow/secretflow>（Apache-2.0；示例固定版本 `v1.8.0`，实际协议名、参数与审计功能以所选版本源码/文档核对）；SPU 与 PSI 组件文档（同上仓库）。
- OpenMined：OpenMined PSI 仓库 <https://github.com/OpenMined/psi> 与 PySyft 文档 <https://docs.openmined.org/>（开源许可按仓库 LICENSE 核对；版本示例 `OpenMined/psi 0.4.x`、`PySyft 0.8.x`，以锁定清单核对）。
- 协议与论文背景：Shamir 秘密共享（1979）、Yao 乱码电路（1986）、Goldreich-Micali-Wigderson（GMW, 1987）、Beaver 三元组（1991）、IKNP OT 扩展（2003）、DPSZ/SPDZ（2012）、KKRT PSI（CRYPTO 2016）、OPRF/DH-PSI 相关公开论文与 RFC/标准草案（作为机制背景引用，未复制原文；具体安全假设与参数以原论文/实现文档核对）。
- 库内关联：[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)、[差分隐私预算审计](../脱敏与隐私增强/差分隐私预算审计.md)、[TEE 远程证明与审计](TEE远程证明与审计.md)、[FHE 参数与密钥基线](FHE参数与密钥基线.md)。
- 版本与取得时间：2026-12-24；未运行 SecretFlow/OpenMined 任务，未取得真实日志或交集结果；版本号与 API 写卡时按固定版本核对。
- 许可：本卡自写正文、日志字段模型与 Python 脚本采用 MIT；SecretFlow/OpenMined 与论文按各自许可引用。适用条件：授权范围内 MPC/PSI 部署自查、日志 Schema 设计与隐私边界检查，不构成协议安全性证明或法律意见。
- 证据状态：静态摘录
