# 零信任架构与 ZTNA：PE/PA/PDP、姿态评估与策略决策日志

适用系统与版本：NIST SP 800-207（2020）与 SP 800-207A（云原生/多云有限信任环境访问模型，版本以 NIST 现行发布核对）；面向 OIDC/OAuth 2.0、mTLS 与 ZTNA 代理架构，命令示例用 Linux bash/curl/openssl 与 Windows PowerShell ｜ 权限与前提：只读访问策略决策端点、代理服务日志与本地配置文件，需已获授权的测试主体凭据与客户端证书；不修改生产策略、不绕过 MFA ｜ 完整命令：见 `## 完整命令`（策略决策查询、mTLS 握手核对、代理日志筛选、Windows 事件读取） ｜ 预期输出或字段样例：`decision`、`policy_id`、`device_posture`、`obligations`、`session_id`、`evaluated_at` 等合成决策字段 ｜ 失败或空结果判据：HTTP 401/403、TLS `Verify return code` 非 0、空决策日志或无 `policy_id` 时先核对身份、证书链与日志采集，不得推断为“默认允许” ｜ 对应事件与日志字段：ZTNA 控制器/代理 JSON 日志 `<LOG_PATH>` 的 `subject`/`resource`/`decision`/`policy_id`/`device_posture`/`obligations`/`session_id`，Windows `<EVENT_ID>`（写卡时核对，如 4624/4672 作为身份侧关联） ｜ 来源与许可：NIST SP 800-207、SP 800-207A、RFC 6749/7636 与库内 SPIRE 拆解（原文许可各从原出处；本卡为项目补写，MIT）；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应 `B-DEEP-164`，用机制说明加配置拆解回答“零信任组件怎么分工、策略决策依据哪些字段、决策结果落在哪些日志”。工作负载身份与 SPIFFE/SPIRE 的签发、轮换和 SVID 细节见 [SPIRE 零信任工作负载身份机制与源码拆解](../../身份权限/凭据获取与身份攻击/企业身份与信任关系/SPIRE零信任工作负载身份/机制与源码拆解.md) 与 [检测映射](../../身份权限/凭据获取与身份攻击/企业身份与信任关系/SPIRE零信任工作负载身份/检测映射.md)，本卡不重复其源码分析。

## 适用系统与版本

- **原则口径**：NIST SP 800-207 的零信任核心是“从不默认信任、始终显式验证”，用单次访问请求为单位做身份、设备、上下文与策略评估，而不是以网络位置（内网/VPN）作为授权依据。SP 800-207A 进一步讨论云原生与多云有限信任环境中的工作负载访问模型。
- **逻辑组件**：SP 800-207 中 **PDP（Policy Decision Point，策略决策点）** 由 **PE（Policy Engine，策略引擎）** 与 **PA（Policy Administrator，策略管理员）** 组成：PE 负责依据策略、身份与态势计算允许/拒绝；PA 负责生成会话或令牌、向执行点下发规则并撤销会话。**PEP（Policy Enforcement Point，策略执行点）** 是数据流经过的网关、代理或主机代理，只执行 PA 下发的决策并上报遥测。工程上常把“PDP”直接指 PE+PA 的决策服务，本卡沿用这种对应。
- **身份与态势来源**：主体身份（IdP/OIDC 令牌或 SPIFFE SVID）、设备态势（MDM 合规、磁盘加密、EDR 在线、补丁等级、证书有效性）、资源标签与请求上下文（时间、源 IP、地理、请求方法）共同进入 PE；策略输出除 `allow`/`deny` 外还可带 `obligations`（例如强制 MFA、只读、限时会话、水印）。
- **版本差异**：不同 ZTNA 产品对 PE/PA/PEP 的命名与 API 路径并不统一；下文 `<PDP_API_URL>`、`<LOG_PATH>`、`<POLICY_FILE>` 与 JSON 键名是通用模型字段，实际部署需按产品文档与日志 schema 核对。

## 权限与前提

- 需要一个已授权的测试主体 `<USER>`、测试资源 `<RESOURCE>`、客户端证书 `<CLIENT_CERT>`/`<CLIENT_KEY>`、CA 证书 `<CA_CERT>` 与短期访问令牌 `<TOKEN>`；令牌从本地安全管理文件 `<TOKEN_FILE>` 读取，不写入命令历史或正式卡。
- 只读查看策略文件 `<POLICY_FILE>`、代理服务日志 `<LOG_PATH>` 与 Windows 事件日志；`openssl s_client` 仅建立 TLS 握手并立即关闭，不发送业务数据。
- 占位符：`<USER>`、`<RESOURCE>`、`<PDP_HOST>`、`<PDP_PORT>`、`<PDP_API_URL>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<CA_CERT>`、`<TOKEN_FILE>`、`<ZTNA_AGENT_SERVICE>`、`<LOG_PATH>`、`<POLICY_FILE>`、`<LOG_NAME>`、`<EVENT_ID>`、`<HOSTNAME>`。示例地址使用 `192.0.2.10`、`198.51.100.20` 等文档网段。

## 机制与配置拆解

一次 ZTNA 访问的决策链为：PEP 拦截请求 → 上报主体令牌、设备态势证明与资源标识 → PE 用策略与风险评分求值 → PA 生成受限会话凭据或短期令牌并下发 PEP → PEP 放行并按 `obligations` 执行 → PEP 与 PDP 各自写决策与会话日志。决策必须可被独立重放核对：日志里至少保留 `policy_id`、输入摘要（而非完整敏感令牌）与最终 `decision`。

下面是一份合成策略片段（`<POLICY_FILE>`，JSON，只表达结构与字段语义，不是任何产品的真实策略语法）：

```json
{
  "policy_id": "ztna-policy-example-001",
  "subject": { "group": "<DOMAIN>\\<USER>", "auth_context": "oidc+mfa" },
  "resource": { "app_id": "<RESOURCE>", "tags": ["tier:internal", "data:restricted"] },
  "device_posture": {
    "require_mdm_compliant": true,
    "require_disk_encryption": true,
    "require_edr_online": true,
    "max_patch_age_days": 14
  },
  "context": { "allowed_source_cidrs": ["192.0.2.0/24"], "allowed_hours": "08:00-20:00" },
  "decision": { "default": "deny", "on_match": "allow" },
  "obligations": { "mfa_step_up": true, "session_ttl_minutes": 30, "readonly": false }
}
```

- `default: "deny"` 与显式 `on_match` 配合，避免规则缺失或求值异常时落入允许。
- `device_posture` 里的布尔条件须来自可核验的态势源；只上报客户端自声明字段不能作为强认证依据。
- `obligations` 由 PEP 落地，若 PEP 不支持某条义务（例如水印或只读），PA 应拒绝会话而不是静默忽略。
- 策略与日志都应避免明文令牌、完整设备序列号与客户数据；只保留可关联的哈希或短 ID。

校验配置语法（只读，不加载策略）：

```bash
python -m json.tool <POLICY_FILE> > /dev/null && echo "policy_json=ok"
jq -e '.decision.default == "deny" and (.obligations.session_ttl_minutes | type == "number")' <POLICY_FILE>
```

## 完整命令

1. 核对到 PDP 的 mTLS 与证书链（`--verify_return_error` 使校验失败返回非零；握手成功后关闭，不传业务数据）：

```bash
openssl s_client -connect <PDP_HOST>:<PDP_PORT> \
  -cert <CLIENT_CERT> -key <CLIENT_KEY> -CAfile <CA_CERT> \
  -verify_return_error </dev/null 2>&1 | grep -E 'Protocol|Cipher|Verify return code'
```

2. 以授权测试主体查询一次策略决策（`<TOKEN_FILE>` 仅存短期测试令牌；`jq` 只挑非敏感决策字段，避免把令牌回显进日志）：

```bash
curl -sS --fail --cert <CLIENT_CERT> --key <CLIENT_KEY> --cacert <CA_CERT> \
  -H "Authorization: Bearer $(cat <TOKEN_FILE>)" \
  "<PDP_API_URL>?subject=<USER>&resource=<RESOURCE>" \
  | jq '{decision, policy_id, device_posture, obligations, session_id, evaluated_at}'
```

3. Linux 侧筛选 ZTNA 代理近一小时决策日志（`-u` 限定服务单元，`--since` 限定时间窗，grep 只取决策与策略字段）：

```bash
journalctl -u <ZTNA_AGENT_SERVICE> --since "1 hour ago" --no-pager \
  | grep -E '"decision"|"policy_id"|"device_posture"'
```

4. Windows 侧读取身份与策略相关事件并导出字段摘要（`-FilterHashtable` 按日志名、事件 ID 与时间过滤；`<EVENT_ID>` 写卡时按实际采集配置核对）：

```powershell
Get-WinEvent -FilterHashtable @{LogName='<LOG_NAME>'; Id=<EVENT_ID>; StartTime=(Get-Date).AddHours(-1)} |
  Select-Object TimeCreated, Id, ProviderName, Message |
  Format-Table -Wrap
```

若需按文本条件筛查控制器文件日志，使用只读检索：

```powershell
Select-String -Path '<LOG_PATH>' -Pattern '"decision"|"policy_id"|"obligations"' |
  Select-Object -Last 20 | ForEach-Object { $_.Line }
```

## 预期输出或字段样例

openssl 握手成功样例（合成输出）：

```text
Protocol  : TLSv1.3
Cipher    : TLS_AES_256_GCM_SHA384
Verify return code: 0 (ok)
```

策略决策样例（全部为合成值，不含真实身份或令牌）：

```json
{
  "decision": "allow",
  "policy_id": "ztna-policy-example-001",
  "device_posture": { "mdm_compliant": true, "disk_encryption": true, "edr_online": true },
  "obligations": { "mfa_step_up": true, "session_ttl_minutes": 30 },
  "session_id": "sess-example-0001",
  "evaluated_at": "2026-12-24T09:15:00Z"
}
```

代理日志与 Windows 事件应能由 `session_id` 或 `subject`+`resource`+时间窗关联到同一会话；`decision: "deny"` 时 `obligations` 通常为空并出现 `reason` 字段（例如 `device_non_compliant`）。

## 失败或空结果判据

| 现象 | 含义与下一步 |
| --- | --- |
| `curl` 返回 HTTP 401 | 测试令牌过期、主体未认证或证书不受信任；先核对 `<TOKEN_FILE>` 有效期与 IdP 颁发时间，不扩大权限重试。 |
| `curl` 返回 HTTP 403 或 `decision: "deny"` | 策略显式拒绝或态势不合规；读取 `reason`/`policy_id` 判断是身份、设备还是上下文条件不满足，不要改策略绕过。 |
| `Verify return code` 非 0 | 证书链、主机名或有效期不匹配；核对 `<CA_CERT>` 与 `<PDP_HOST>`，拒绝用 `-k` 跳过校验。 |
| `journalctl`/`Select-String` 无输出 | 服务名或 `<LOG_PATH>` 不对、日志未采集、时间窗不匹配或日志轮转已清理；先核对服务单元与日志留存配置，空结果不等于“无访问”。 |
| Windows `Get-WinEvent` 报“没有找到匹配的事件” | `<LOG_NAME>` 或 `<EVENT_ID>` 未启用审计，或时间窗内无活动；检查本地安全策略的审计子类别，写卡时核对实际事件 ID。 |
| 策略 JSON 校验失败或 `default` 非 `deny` | 配置存在语法错误或默认放行风险；停止部署核对，按产品语法修正。 |

## 对应事件与日志字段

| 日志来源 | 路径或通道占位符 | 关键字段 / `<EVENT_ID>` | 用途 |
| --- | --- | --- | --- |
| ZTNA PDP/PE 决策日志 | `<LOG_PATH>`（如 `/var/log/<ZTNA_SERVICE>/decision.jsonl`） | `subject`、`resource`、`device_posture`、`policy_id`、`decision`、`reason`、`obligations`、`session_id`、`evaluated_at`、`pdp_instance` | 核对策略求值结果与拒绝原因 |
| ZTNA PEP/代理访问日志 | `<LOG_PATH>` | `session_id`、`source_ip`、`destination_host`、`http_method`、`bytes_out`、`created_at` | 核对义务执行与实际放行流量 |
| Windows 安全日志 | `<LOG_NAME>`（如 `Security`）、`<EVENT_ID>` 写卡时核对 | 4624（登录，含 `LogonType`、`IpAddress`）、4672（特权）、4688（进程） | 关联 ZTNA 会话与主机侧身份活动 |
| Linux 身份认证日志 | `/var/log/auth.log` 或 `journalctl -u <PAM_SERVICE>` | `user`、`rhost`、`tty`、`pam_*` 结果 | 关联主机侧登录与会话建立 |
| 工作负载身份日志 | `<LOG_PATH>`、库内 SPIRE 检测映射 | SVID 签发/轮换实体与 `spiffe_id`（字段以版本核对） | 核对服务身份后续按工作负载策略授权 |

## 来源与许可

- NIST SP 800-207 *Zero Trust Architecture*（NIST，2020），`https://csrc.nist.gov/pubs/sp/800/207/final`；NIST SP 800-207A *A Zero Trust Architecture Model for Access Control in Cloud-Native and Multi-Cloud Limited Trust Environments*（版本与状态以 NIST 现行页面核对），`https://csrc.nist.gov/`。许可：美国政府作品，通常可自由引用与复用并注明来源；具体条款以发布页为准。
- RFC 6749（OAuth 2.0）、RFC 7636（PKCE），IETF，许可见 RFC 文档版权条款。
- 库内参考：[SPIRE 零信任工作负载身份机制与源码拆解](../../身份权限/凭据获取与身份攻击/企业身份与信任关系/SPIRE零信任工作负载身份/机制与源码拆解.md)（上游许可见该目录说明）。
- 本卡策略片段、命令组合与字段映射为项目补写，MIT；取得 2026-12-24；仅适用于已授权的测试主体与隔离/自有环境，字段与端点路径须按实际 ZTNA 产品文档核对。
