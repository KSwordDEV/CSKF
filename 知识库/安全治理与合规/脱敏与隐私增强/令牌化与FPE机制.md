# 令牌化与 FPE 机制

适用系统与版本：NIST SP 800-38G Rev.1（格式保留加密 FF1 与 FF3-1）标准文本口径（2019 年 Rev.1，按 NIST 官方 PDF 核对）；令牌化保管库（token vault）与无库（vaultless）实现；示例配置为通用 YAML/JSON 与云 KMS/HSM 策略模板，不绑定具体产品版本 ｜ 权限与前提：只读核对密钥策略、令牌化服务配置与映射表访问审计；不接触生产明文、不导出令牌映射表明文、不在文档中保存真实密钥或 KEK ｜ 完整命令：见 `## 完整命令`（`jq`/`grep` 只读配置检查、`aws kms get-key-policy`/`list-grants` 只读核对、映射表审计字段汇总） ｜ 预期输出或字段样例：FPE 算法/域参数与密钥分离检查项、KEK/DEK 轮换与授权主体、令牌映射表访问/解密审计字段样例、失败分支与回滚判据 ｜ 失败或空结果判据：密钥策略全为 `Principal:*` 或同一角色同时具备加密/解密/改策略权限说明隔离失效；审计无 `detokenize` 事件可能是埋点缺失或直接查表绕过服务；FF1/FF3-1 域大小/基数不满足标准要求时实现会报错或退化为不安全实现 ｜ 对应事件与日志字段：令牌化服务审计 `<LOG_PATH>`（`time`、`actor`、`op`=`tokenize`/`detokenize`、`token_format`、`key_id`、`table`/`column`、`purpose`、`request_id`、`result`）；云 KMS 审计（CloudTrail `Decrypt`/`GenerateDataKey`/`CreateGrant`/`PutKeyPolicy` 等，写卡时核对）；数据库映射表访问审计（`SELECT`/`UPDATE` 等） ｜ 来源与许可：NIST SP 800-38G Rev.1（NIST 官方出版物，公共领域/按 NIST 条款）；NIST SP 800-57 密钥管理主题；工具与云文档（AWS KMS 等）；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-123`，补充 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) 的敏感字段保护，并衔接 [数据库与应用脱敏对照](../脱敏与隐私增强/数据库与应用脱敏对照.md) 的静态/动态脱敏与 [Presidio 敏感信息识别与匿名化](../../安全开发/应用安全工程/数据安全与隐私/Presidio敏感信息识别与匿名化/机制与源码拆解.md) 的识别后处理。标准正文未随库归档，FF1/FF3-1 的精确约束（基数范围、域大小、tweak 长度、测试向量）写卡时按 NIST 官方原文核对。

## 适用系统与版本

- **NIST SP 800-38G Rev.1**：规定两种基于分组密码（通常 AES）的格式保留加密（FPE）模式：
  - **FF1**：基于 Feistel 结构、使用 AES 的分层构造，支持可配置字母表基数的格式保留加密；
  - **FF3-1**：FF3 的修订版。原 FF3 在 Rev.1 中已被更新（公开密码分析显示原 FF3 的安全问题），FF3-1 调整了 tweak 处理与参数限制；后续 NIST 对 FF3-1 的适用限制/征求意见情况以 NIST 官方现行公告与标准文本核对（写卡时核对）。
  - 标准对**基数、最小/最大输入长度、域大小、tweak 长度与随机化要求**有最低安全条件（例如域大小下限），实现须按标准校验并在不满足时拒绝，而非静默截断/填充。不要把「支持任意长度/任意基数」当作卖点，具体数值与测试向量按 SP 800-38G Rev.1 原文核对。
- **令牌化（Tokenization）**：
  - **有库令牌化**：用随机/伪随机令牌替换敏感值，令牌与明文的映射保存在隔离的 token vault（数据库/HSM 加密存储），业务库只存令牌；可逆（经授权 detokenize）或不可逆（仅一致性匹配）。
  - **无库令牌化（Vaultless/FPE 型）**：不保存映射表，直接以密钥对原值做格式保留加密得到令牌（如 FF1/FF3-1），可通过同一密钥解密；密钥泄露即等价于全部令牌可逆，密钥隔离与轮换更关键。
  - **混合做法**：FPE 生成令牌、独立密钥/盐或映射表做域隔离（同一卡号在不同业务域不可关联）；对外展示仍可叠加掩码（如仅保留后四位）。
- **密钥隔离**：根密钥/KEK 放 HSM 或云 KMS，数据密钥/令牌密钥按域或表分离（一表一密钥或按分类等级分离），加密与解密权限分离（应用仅有 encrypt/tokenize，detokenize 仅受控服务/特权角色并按工单放行），密钥轮换与版本号写入令牌或密文头，避免轮换后旧数据不可解。

## 令牌映射表与审计字段

有库令牌化的映射表（如 `token_map`）建议字段与保护：

| 字段 | 说明 | 保护要求 |
| --- | --- | --- |
| `token` | 令牌值（唯一索引） | 可作为业务主键；不可含明文片段 |
| `ciphertext` / `hash` | 明文的认证加密密文或不可逆哈希（用于一致性匹配） | 用独立 DEK 加密；哈希需加盐防字典攻击 |
| `key_version` | 密钥版本/轮换标记 | 与 KMS/HSM 密钥版本对应 |
| `domain` | 业务域/租户标识（防止跨域关联） | 不同域令牌空间隔离 |
| `created_at` / `rotated_at` | 创建/轮换时间 | 用于生命周期与重放排查 |
| `schema_version` | 令牌格式版本 | 支持新旧格式并存与回滚 |

令牌化服务与映射表访问审计日志字段：`time`、`request_id`、`actor`（服务账号/用户）、`op`（`tokenize`/`detokenize`/`batch_tokenize`/`rekey`）、`key_id`/`key_version`、`domain`、`table`/`column`、`purpose`、`ticket_id`、`result`（`ok`/`denied`/`error`）、`error_code`、`row_count`。**审计日志不得记录明文原值或完整令牌映射对**；必要时只记令牌/请求 ID 的 HMAC 或前缀用于关联。

## 权限与前提

- 只读核对：令牌化服务配置（不读取密钥明文）、密钥策略/授权列表、映射表审计日志导出、样本令牌格式统计（抽样前先脱敏）。
- 占位符：`<TOKEN_VAULT_CONFIG>`、`<KMS_KEY_ID>`、`<HSM_KEY_LABEL>`、`<AUDIT_JSONL>`、`<LOG_PATH>`、`<EVENT_ID>`、`<USER>`、`<ROLE_ARN>`、`<TABLE>`、`<DOMAIN>`、`<TOKEN_FORMAT>`。
- 不在本卡执行 `ksk`/换密钥、不导出映射表明文、不写任何真实密钥、KEK/DEK、盐值或真实卡号/证件号。

## 完整命令

1. 只读检查令牌化服务策略中的密钥隔离与权限分离（配置文件示例，按现场配置路径替换）：

```bash
# 检查配置文件是否把 KEK/DEK 明文或同一角色同时授予 tokenize 与 detokenize
grep -n -E 'kms_key|key_id|dek|kek|token|detoken|role|principal|allow|deny' <TOKEN_VAULT_CONFIG> | head -n 60
# 校验配置文件中的权限段：是否存在 "*" 主体或 encrypt+decrypt+admin 同角色（只输出匹配行，不输出密钥值）
grep -n -E '(principal|role).*(\*|admin)|(tokenize|encrypt).*(detokenize|decrypt)' <TOKEN_VAULT_CONFIG> | head -n 40
```

2. 云 KMS/HSM 只读核对（以 AWS KMS 为例；只读调用，不修改策略）：

```bash
# 查看密钥元数据（是否启用轮换、密钥类型/用途、状态）
aws kms describe-key --key-id <KMS_KEY_ID>
aws kms get-key-rotation-status --key-id <KMS_KEY_ID>
# 查看密钥策略（关注 Principal:"*"、允许改策略/授予许可的主体）
aws kms get-key-policy --key-id <KMS_KEY_ID> --policy-name default
# 查看临时授权（grants），核对解密权限是否被临时放开给非预期角色
aws kms list-grants --key-id <KMS_KEY_ID>
# 审计日志里检索该 KEK 的关键调用（需 CloudTrail 管理事件覆盖；数据事件需另行开启）
aws cloudtrail lookup-events \
  --lookup-attributes AttributeKey=ResourceName,AttributeValue=<KMS_KEY_ID> \
  --max-results 50
```

3. 离线汇总令牌化审计日志（`detokenize` 高频/非授权主体/无工单调用；只输出汇总与占位样例，不打印令牌或明文）：

```bash
# 输入为脱敏导出的 JSONL；字段名按现场审计 schema 替换
python3 - "<AUDIT_JSONL>" <<'PY'
import json, sys
from collections import Counter
ops = Counter(); detok_by_actor = Counter(); denied = 0; unticketed = 0; total = 0
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        continue
    total += 1
    op = str(ev.get("op", "")); actor = str(ev.get("actor", "<UNKNOWN>"))
    ops[op] += 1
    if str(ev.get("result", "")).lower() != "ok":
        denied += 1
    if op == "detokenize":
        detok_by_actor[actor] += 1
        if not str(ev.get("ticket_id", "")).strip() and not str(ev.get("purpose", "")).strip():
            unticketed += 1
print(json.dumps({
    "events": total, "ops": dict(ops), "failed_or_denied": denied,
    "detokenize_top_actors": detok_by_actor.most_common(10),
    "detokenize_without_ticket_or_purpose": unticketed
}, ensure_ascii=False, indent=2))
PY
```

## 配置拆解

令牌化服务最小策略示例（YAML 示意，字段名按实际部署工具调整；不代表可直接上线的产品配置）：

```yaml
tokenization:
  service_name: "<SERVICE_NAME>"
  token_format: "fpe_ff1"
  alphabet: "0123456789"          # 数字字母表；基数与长度约束须满足 NIST SP 800-38G Rev.1（写卡时核对）
  domain: "<DOMAIN>"              # 不同业务域隔离令牌空间
  keys:
    kek_ref: "kms://<KMS_KEY_ID>" # 只存引用，不存密钥材料
    dek_ref: "kms://<DEK_KEY_ID>"
    rotation_days: 90
  roles:
    - name: "app_tokenize"
      allow: ["tokenize"]         # 应用只允许令牌化与必要匹配
    - name: "vault_detokenize"
      allow: ["detokenize"]       # 仅受控服务可解密，调用需工单/用途字段
      require_ticket: true
  audit:
    log_ops: ["tokenize", "detokenize", "rekey"]
    forbidden_fields: ["plaintext", "ciphertext", "full_token_map"]
    sink: "<AUDIT_SINK>"
```

KMS 密钥策略要点（JSON 结构示意，真实策略需按 AWS KMS 语法写卡时核对）：

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "AllowKeyAdminOnlyViaBreakGlassRole", "Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::<ACCOUNT_ID>:role/<KMS_ADMIN_ROLE>"}, "Action": ["kms:Create*", "kms:PutKeyPolicy", "kms:ScheduleKeyDeletion"], "Resource": "*"},
    {"Sid": "AllowTokenServiceEncryptDecrypt", "Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::<ACCOUNT_ID>:role/<TOKEN_SERVICE_ROLE>"}, "Action": ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey"], "Resource": "*"},
    {"Sid": "DenyOtherPrincipals", "Effect": "Deny", "Principal": "*", "Action": "kms:*", "Resource": "*", "Condition": {"StringNotEquals": {"aws:PrincipalArn": ["arn:aws:iam::<ACCOUNT_ID>:role/<KMS_ADMIN_ROLE>", "arn:aws:iam::<ACCOUNT_ID>:role/<TOKEN_SERVICE_ROLE>"]}}}
  ]
}
```

实际 KMS 策略默认拒绝未授权主体，显式 `Deny` 可用于防止通过宽泛 IAM 策略放大权限，但需避免把 AWS 服务主体/审计角色锁死（写卡时按 AWS KMS 策略语法与账户架构核对）。

## 预期输出或字段样例

审计汇总合成输出：

```json
{
  "events": 4200,
  "ops": {"tokenize": 3100, "detokenize": 900, "match": 200},
  "failed_or_denied": 12,
  "detokenize_top_actors": [["<SERVICE_ACCOUNT>", 850]],
  "detokenize_without_ticket_or_purpose": 3
}
```

令牌样本格式（占位，真实令牌不写入文档）：

```text
<TABLE>.<COLUMN>  token_prefix=<TOKEN_PREFIX>  token_length=<LENGTH>  key_version=<KEY_VERSION>
```

## 失败或空结果判据

- 配置中找不到 `kms:` 引用而出现明文 `key`/`secret`：说明密钥可能内嵌在配置或环境变量中，应立即标记高风险并核对是否在密钥管理服务之外保存；不要在本卡中读取或打印其值。
- 审计中 `detokenize=0` 但业务确有解密调用：可能是应用直连映射表/数据库绕过令牌化服务，或埋点未覆盖 SDK/缓存；应检查数据库访问审计与映射表权限，不能以「无 detokenize 日志」证明无解密。
- `detokenize_without_ticket_or_purpose>0`：若制度要求按工单放行，则说明用途/工单校验缺失；若为内部报表服务账号常驻调用，应将其纳入服务白名单并单独记录用途枚举，避免把正常任务当违规。
- FPE 参数检查失败：基数/长度/域大小不满足标准要求时，正确实现应拒绝或报错；若系统仍输出结果，说明实现可能用了非标准截断/填充/自制 Feistel，需核对代码与测试向量（SP 800-38G 官方样例向量），不要仅凭「看起来格式正确」验收。
- 密钥轮换后无法解密旧令牌：检查令牌/密文的 `key_version` 是否保留、旧密钥是否被提前删除/禁用；回滚或恢复旧密钥版本前先冻结相关写操作，保留审计证据。
- 映射表大小/访问量突变：大批量 `SELECT`/导出映射表是高风险信号（等价于明文库泄露）；正常批量迁移/重密钥需在变更窗口并有双人复核。

## 对应事件与日志字段

| 来源与占位 | 事件/字段 | 用途 | 注意点 |
| --- | --- | --- | --- |
| 令牌化服务审计 `<LOG_PATH>` | `time`、`actor`、`op`、`key_id`、`key_version`、`domain`、`table`/`column`、`purpose`、`ticket_id`、`request_id`、`result`、`error_code`、`row_count` | 核对令牌化/解密调用、越权与异常批量操作 | 禁止写明文、密文完整值或完整映射对；日志本身需防篡改与最小权限 |
| 映射表数据库审计 `<LOG_PATH>` | `SELECT`/`UPDATE`/`DELETE`/`COPY`/导出（各数据库审计事件名写卡时核对） | 发现绕过服务直查映射表、批量导出、非工作时间访问 | 映射表应独立库/账号/网络区域，只允许服务账号访问 |
| 云 KMS/HSM 审计 `<LOG_PATH>` | AWS CloudTrail `Decrypt`、`Encrypt`、`GenerateDataKey`、`CreateGrant`、`RetireGrant`、`PutKeyPolicy`、`ScheduleKeyDeletion`、`DisableKey` 等（写卡时核对） | 密钥使用与策略变更、轮换/禁用/删除风险 | KMS 数据调用通常记管理事件；高频解密产生大量日志，按主体聚合与告警；HSM 审计以厂商日志为准 |
| 配置/密钥版本变更 | 部署系统变更事件、配置 Git 提交记录、KMS 密钥版本状态 | 核对密钥轮换、算法/域参数变更是否有审批与回滚方案 | 配置文件本身不应含密钥材料；变更需双人复核 |

规则方向（静态摘录级，未实测）：

1. **绕过服务直查映射表**：数据库审计出现服务账号以外的 `SELECT * FROM token_map`/`COPY ... TO` 或单次 `row_count` 超阈值；误报来自经批准的迁移/修复任务，应有变更单与时间窗。
2. **解密权限滥用**：`detokenize` 调用量按主体/小时突增、来源 IP 异常、`ticket_id` 为空，或 KMS `Decrypt` 来自非令牌服务角色；报表批处理可用调度表与角色白名单排除。
3. **密钥策略放宽/密钥删除**：KMS `PutKeyPolicy` 新增宽泛主体、`CreateGrant` 给外部账号、`ScheduleKeyDeletion`/`DisableKey` 无变更单；这类事件一旦发生影响面大，应优先核实。
4. **FPE 配置不安全**：算法改为 `ff3`（原始版）或自定义模式、域大小/基数低于标准、同一密钥跨多个业务域复用；上线前配置评审拦截，运行期变更告警。

## 来源与许可

- NIST SP 800-38G Rev.1, *Recommendation for Block Cipher Modes of Operation: Methods for Format-Preserving Encryption*（NIST 官方出版物，2019 年 Rev.1；<https://csrc.nist.gov/pubs/sp/800/38/g/r1/final>，美国联邦政府作品/按 NIST 使用条款；FF1/FF3-1 参数、tweak 处理与测试向量写卡时按原文核对；FF3-1 后续限制以 NIST 现行公告核对）。
- NIST SP 800-57 Part 1 Rev.5 密钥管理主题（<https://csrc.nist.gov/pubs/sp/800/57/pt1/r5/final>，NIST 出版物）；密钥分离、轮换与加密周期作为工程原则引用，具体条款写卡时核对。
- 云与工具文档：AWS KMS 密钥策略、授权、轮换与 CloudTrail 集成（<https://docs.aws.amazon.com/kms/latest/developerguide/>，AWS 文档许可；命令与字段名按当前 API 核对）；token vault 审计字段为工程自写模板。
- 取得时间与版本：2026-12-24；按公开标准与官方文档结构静态整理，未在靶场或生产运行，未核验任何真实密钥/令牌/加密实现，未包含真实密钥材料。
- 许可：本卡自写正文、配置模板与命令片段采用 MIT；NIST 文档与第三方文档沿用各自许可。适用条件：授权环境中的令牌化/FPE 方案评审与只读审计设计，不构成密码学认证或合规结论。
- 证据状态：静态摘录
