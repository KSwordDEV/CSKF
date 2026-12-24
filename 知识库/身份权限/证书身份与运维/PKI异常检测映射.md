# PKI 异常检测映射：AD CS 事件、Zeek x509/ssl、CT 与信任根/名称约束/OCSP 基线

适用系统与版本：Windows AD CS 企业 CA（Windows Server 2016+，证书服务日志与 Security 事件 4886/4887/4888/4898/4899/4891）、OpenSSL/CFSSL/EJBCA 等通用 CA 签发与 CRL/OCSP 服务、终端信任根存储（Windows `Cert:\LocalMachine\Root`、Linux `/usr/local/share/ca-certificates` 与 `/etc/ssl/certs`、Java cacerts）、Zeek 4.x/5.x/6.x（`ssl.log`、`x509.log`）与 CT（RFC 6962 / RFC 9162）公开日志或内部监控数据源 ｜ 权限与前提：CA 与域控只读查询权限（AD 证书模板与 NTAuthCertificates 读取普通域用户可读大部分属性，SACL/4662 采集需域管理员审计配置）；Zeek/CT 离线日志只读权限；本卡只做被动观测、离线证书链验证与只读 OCSP/CRL 拉取，不发起伪造 CSR 或修改 CA 配置 ｜ 完整命令：见 `## 完整命令`（Get-WinEvent XML 字段解析 4886/4887/4889 等、OpenSSL 证书链/名称约束/CRL 有效期与 OCSP 响应离线校验、Zeek `x509.log`/`ssl.log` Python 异常聚合、CT JSON 导出异常检测） ｜ 预期输出或字段样例：新根/交叉签名偏离基线列表、模板或扩展 SAN 异常计数、名称约束缺失/超限证书指纹、CRL `nextUpdate` 过期与 OCSP 失败率、签发速率突增聚合 JSON 与 Sigma 规则 ｜ 失败或空结果判据：私有企业内部 CA 不推送公共 CT，CT 查不到不等于无签发；AD CS 未启用「审核认证服务」时 4886/4887 为空；CA 关闭 OCSP 改用 CRL 时 `-status` 无 OCSP 响应属配置差异而非 OCSP 被攻击；Zeek `ssl.log` 只能看到未加密握手的证书链，TLS 1.3 证书本身在加密扩展中传输（Suricata/Zeek 对 TLS 1.3 证书提取依赖解密或记录能力，普通被动抓包在 TLS 1.3 下 `x509.log` 可能收不到服务器证书！） ｜ 对应事件与日志字段：Windows Security `<LOG_PATH>` `<EVENT_ID>`（4886/4887/4888/4899/4662/5136）、`Microsoft-Windows-CAPI2/Operational`（`<EVENT_ID>` 写卡时核对）、Zeek `x509.log`/`ssl.log`（`<LOG_PATH>`，字段 `fp`、`issuer`、`subject`、`san_dns`、`basic_constraints_ca`、`cert_chain_fuids`、`validation_status`）、CA/OCSP 服务访问日志 `<LOG_PATH>`（HTTP 状态码 `<EVENT_ID>` 或审计码） ｜ 来源与许可：RFC 5280、RFC 6962/RFC 9162、Microsoft AD CS 与事件文档（本库已归档证书运维与 ADCS 卡交叉核对）、Zeek 文档、OpenSSL 文档；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本页是 [证书运维检测映射](检测映射.md)（侧重 cert-manager/Kubernetes 生命周期）向通用企业 PKI 的扩展，并与 [ADCS 与 PKI 攻击](../凭据获取与身份攻击/ADCS与PKI攻击/README.md)、[CA 权限](../../密码学检查卡/CA权限.md)（B-CRY-03）、[证书清单](../../密码学检查卡/证书清单.md)（B-CRY-02）、[吊销状态](../../密码学检查卡/吊销状态.md)（B-CRY-04）和 [CT 监控](../../密码学检查卡/CT监控.md)（B-CRY-13）衔接。

## 适用系统与版本

- **信任链攻击面与观测对应**：
  - **非预期新根**：终端/服务器信任锚存储（Windows Root CA 存储、域 GPO 分发根、Linux CA bundle、Java `cacerts`、浏览器企业根策略）出现基线外自签根证书（`subject == issuer` 且 `basic_constraints_ca = true`）。新增信任根意味着持有对应私钥者可对任意域名/内部服务签发被本机信任的证书（拦截 TLS、伪造签名身份）。
  - **交叉签名与信任锚替换**：根 CA 到期迁移时会做交叉签名（新中间/根证书由旧根签发，或同名 Subject 不同公钥）；若交叉签名链中非预期的 `issuer` 出现在本信任锚下、或某内部中间 CA 被外部公共 CA 签发（如企业内部根只应出现在内网，却在公网 Zeek/TLS 被动流量或 CT 里出现），属高价值异常。正常交叉签名应能在变更台账中找到对应 `cross_cert_approval_id`。
  - **名称约束（Name Constraints）**：RFC 5280 §4.2.1.10 规定 CA 证书通过 `nameConstraints` 扩展（含 `permittedSubtrees` / `excludedSubtrees`）限制其签发叶证书/下级 CA 的名称空间。基线核查两点：① 策略要求带名称约束的子 CA 证书**缺失该扩展**或扩展未标 `critical`（部分旧验证器忽略非关键扩展）；② 子 CA 签发的叶证书 `SAN`（DNS/IP/URI/Email）超出 `permittedSubtrees` 范围（在 `openssl verify` 开启 RFC 5280 名称约束检查或离线解析比对时可发现；OpenSSL 3.x 对关键名称约束链验证默认检查，需完整链验证才能触发——只验叶证书而不传中间链测不出约束）。
  - **OCSP/CRL 不可达基线**：CRL `thisUpdate`/`nextUpdate` 过期未刷新（CA 发布点故障或人为篡改发布策略导致验证端永远用旧吊销列表）；OCSP 响应签名验证失败或 `producedAt` 滞后过大（重放旧 OCSP 响应规避吊销，`nextUpdate` 早已过期）。基线应按**各 CA 声明的发布周期**设阈值：CRL 默认 `nextUpdate` 距今过期即不合规；OCSP 不可达率按 `CA` 维度滚动 5 分钟基线对比，与客户端本地网络故障区分（全内网普遍不可达是网络/代理故障，单一内网段到特定 OCSP URL 持续失败才指向局部阻断或降级）。
  - **签发量与 SAN 异常**：单请求者（`RequesterName`）或单服务主体在单位时间签发量突增、单张证书 SAN 条目数显著高于基线（例如正常内网证书 1–5 个 SAN，突现 50+ 个跨业务/跨部门域名的证书）、通配符 `*.` 证书比例突增、公网 CT 中出现内部专用域名后缀或高度相似品牌域名（拼写仿冒 + 证书透明度日志暴露）。
  - **模板与 CA 配置异常（AD CS 特定）**：证书模板被修改（事件 **4899**）如启用「使用者提供 Subject/SAN」（`CT_FLAG_SUBJECT_ALT_REQUIRE_UPN` 等标志位或模板权限变化）、模板 ACL 放宽、CA 策略模块标志或 `NTAuthCertificates` 对象变化（事件 **5136** 目录对象修改、**4662** 目录对象访问）。这些常与 ESC 系列滥用的前置配置准备对应，本卡只给防守审计观测，不写配置修改步骤。

> TLS 1.3 证书可见性提醒：TLS 1.3（RFC 8446）将 `Certificate` 握手消息放在加密握手阶段，未做 TLS 解密镜像的普通被动流量采集器看不到服务端证书明文——Zeek `x509.log` 在纯 TLS 1.3 未解密流量里主要能看到客户端证书（若双向 mTLS 且客户端证书明文发送？同样，TLS 1.3 客户端证书也是加密的！）。因此 Zeek `x509.log` 可见性在 TLS 1.3 下大幅受限（主要依赖 TLS 1.2 握手或被动 SSL/TLS 解密代理输出）；证书链资产核对应同时依赖主机侧证书库扫描、主动 `s_client -showcerts`（在授权窗口）与 CA 签发日志，不能只靠被动 `x509.log` 覆盖率下结论。

## 权限与前提

- Windows 侧查询 Security 日志需要事件日志读取权限（加入 `Event Log Readers` 组或管理员）；`Cert:\LocalMachine\Root` 枚举普通用户可读。Linux 信任根目录与 CRL 文件只读权限。
- 离线链验证使用本地信任根文件 `<ROOT_CA_PEM>`，**不使用 `-partial_chain` 除非明确核对中间 CA 信任策略**。OpenSSL `verify` 默认还会加载系统默认信任根，若系统信任根本身被植入了异常根可能掩盖链外签发；本机可通过 `openssl verify -help` 核对是否支持 `-no-CAfile`/`-no-CApath`（支持时与 `-CAfile <ROOT_CA_PEM>` 同用即只信指定根），下面基础命令统一写 `-CAfile <ROOT_CA_PEM> -untrusted <INT_CA_PEM>` 并在环境核对说明里提示这一点。
- 占位符：`<CA_PEM>`、`<ROOT_CA_PEM>`、`<INT_CA_PEM>`、`<LEAF_PEM>`、`<CRL_PEM>`、`<CRL_URL>`、`<OCSP_URL>`、`<CERT_SERIAL_HEX>`、`<ROOT_BASELINE_CSV>`、`<WINLOG_EVID_PATH>`、`<LOG_DIR>`、`<CT_JSON>`、`<LOG_PATH>`、`<EVENT_ID>`、`<TARGET_IP>`、`<DOMAIN>`。

## 完整命令

### 1. Windows AD CS 事件读取（按 XML `Data Name` 解析，避免字段名/顺序本地化问题）

```powershell
# 读取 Security 中 AD CS 签发/模板变更与目录对象修改事件，提取每个 Data Name -> 值 的映射
# <EVENT_ID> 可替换为实际检索的 ID 列表；示例查 4886,4887,4888,4899,4891
$ids = @(4886, 4887, 4888, 4899, 4891)
$start = (Get-Date).AddHours(-24)
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = $ids; StartTime = $start } -ErrorAction SilentlyContinue |
    ForEach-Object {
        $x = [xml]$_.ToXml()
        $kv = @{}
        foreach ($d in $x.Event.EventData.Data) {
            if ($d.Name) { $kv[$d.Name] = $d.'#text' }
        }
        [pscustomobject]@{
            TimeCreated = $_.TimeCreated
            EventID     = $_.Id
            RecordId    = $_.RecordId
            Fields      = ($kv.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join '; '
        }
    } | Format-List

# 检查「审核认证服务」子类别是否开启（auditpol 只读 /get）
auditpol /get /subcategory:"审核认证服务" 2>$null
# 英文系统或本地化子类别名差异时按类别 GUID 核对（审核认证服务子类别 GUID 写卡时以 auditpol /get /category:* 输出核对）
auditpol /get /category:* | Select-String -Pattern 'Certification Services|认证服务'
```

### 2. 信任根存储基线比对（Windows PowerShell 与 Linux 文件哈希）

```powershell
# Windows 当前 Root 存储区导出 SHA256 指纹清单并与 <ROOT_BASELINE_CSV>（列 Thumbprint,Subject）比对
$approved = @{}
if (Test-Path '<ROOT_BASELINE_CSV>') {
    Import-Csv '<ROOT_BASELINE_CSV>' | ForEach-Object { $approved[$_.Thumbprint.ToUpper()] = $true }
}
Get-ChildItem 'Cert:\LocalMachine\Root' | ForEach-Object {
    $tp = $_.Thumbprint.ToUpper()
    [pscustomobject]@{
        Thumbprint = $tp
        Subject    = $_.Subject
        Issuer     = $_.Issuer
        NotAfter   = $_.NotAfter.ToString('yyyy-MM-dd')
        IsApproved = $approved.ContainsKey($tp)
        IsSelfSignedRoot = ($_.Subject -eq $_.Issuer)
    }
} | Where-Object { -not $_.IsApproved } | Format-List

# 同时检查受信任的中间 CA（AuthRoot / CA 存储）与 Root 非自签异常项
Get-ChildItem 'Cert:\LocalMachine\CA' -ErrorAction SilentlyContinue |
    Where-Object { $_.Subject -eq $_.Issuer } | Select-Object Thumbprint, Subject, NotAfter | Format-List
```

```bash
# Linux：导出 ca-certificates 目录中每个证书的 SHA256 指纹，供与批准基线 diff（只读）
for f in /usr/local/share/ca-certificates/*.crt /usr/local/share/ca-certificates/*/*.crt; do
    [ -f "$f" ] || continue
    fp=$(openssl x509 -in "$f" -noout -fingerprint -sha256 2>/dev/null | cut -d= -f2)
    subj=$(openssl x509 -in "$f" -noout -subject 2>/dev/null | sed 's/^subject=//')
    echo "$fp|$subj|$f"
done | sort > /tmp/local_extra_roots.txt
# 输出 /usr/local/share/ca-certificates 下自定义根（系统发行版默认根通常放在 /etc/ssl/certs/ca-certificates.crt 内，自定义根单独放此目录即高风险审查对象）
cat /tmp/local_extra_roots.txt
rm -f /tmp/local_extra_roots.txt
```

### 3. 离线证书链、名称约束、CRL 与 OCSP 核查（OpenSSL）

```bash
# A) 指定唯一信任根验证链并打印名称约束、SAN、BasicConstraints 扩展
openssl verify -CAfile <ROOT_CA_PEM> -untrusted <INT_CA_PEM> -x509_strict <LEAF_PEM> 2>&1
openssl x509 -in <INT_CA_PEM> -noout -text | grep -A4 -E 'Basic Constraints|Name Constraints|Key Usage'
openssl x509 -in <LEAF_PEM> -noout -ext subjectAltName,basicConstraints 2>&1

# B) 检查 CRL 文件时间窗口与签发者是否匹配（PEM 格式 CRL）
openssl crl -in <CRL_PEM> -noout -issuer -lastupdate -nextupdate -crlnumber 2>&1
# 用 Python 解析 nextupdate 是否已过期
python3 - "<CRL_PEM>" <<'PY'
import subprocess, sys, datetime
out = subprocess.run(["openssl", "crl", "-in", sys.argv[1], "-noout", "-nextupdate", "-lastupdate"],
                     capture_output=True, text=True, check=True).stdout
vals = dict(line.strip().split("=", 1) for line in out.splitlines() if "=" in line)
fmt = "%b %d %H:%M:%S %Y %Z"
nu = datetime.datetime.strptime(vals["nextUpdate"], fmt)
now = datetime.datetime.utcnow()
print({"nextUpdate": vals["nextUpdate"], "lastUpdate": vals.get("lastUpdate"), "crl_expired": now > nu,
       "age_hours": round((now - datetime.datetime.strptime(vals["lastUpdate"], fmt)).total_seconds()/3600, 1)})
PY

# C) OCSP 在线只读查询（仅对授权 CA 的 OCSP 地址发查询请求；不向业务服务发攻击载荷）
# 准备叶证书 <LEAF_PEM> 与签发者证书 <ISSUER_PEM>
openssl x509 -in <LEAF_PEM> -noout -ocsp_uri 2>&1
timeout 15 openssl ocsp -issuer <ISSUER_PEM> -cert <LEAF_PEM> -url <OCSP_URL> \
  -CAfile <ROOT_CA_PEM> -verify_other <ISSUER_PEM> -noverify 2>&1 | head -n 40
```

参数就地说明：`openssl verify` 必须同时传 `-untrusted <INT_CA_PEM>`（中间链）才触发名称约束链检查；`-x509_strict` 启用严格 RFC 5280 检查（部分旧内部 CA 因缺 AKI/SKI 等字段在 `-x509_strict` 下报错，遇到报错先去掉 `-x509_strict` 再复测以区分严格度差异与真实链问题）。`openssl ocsp` 示例加了 `-noverify` 是为了先只看返回的 OCSP `Cert Status` 状态文本（`good`/`revoked`/`unknown`）而忽略 OCSP 签名链验证失败——正式判据必须**去掉 `-noverify` 并配 `-verify_other`** 验证 OCSP 响应签名（无签名验证的 `revoked` 或 `good` 都可能被伪造中间响应欺骗）。下面正则脚本也提醒这一点。

### 4. Zeek `x509.log` 与 CT 导出离线异常脚本（Python 3.11+ 标准库）

```bash
python3 - "<LOG_DIR>" "<CT_JSON>" "<ROOT_BASELINE_CSV>" <<'PY'
import collections, csv, json, os, sys, datetime, re

log_dir, ct_json, baseline_csv = sys.argv[1], sys.argv[2], sys.argv[3]
approved_subjects = set()
approved_fps = set()
if os.path.isfile(baseline_csv):
    with open(baseline_csv, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("subject"): approved_subjects.add(r["subject"].strip())
            if r.get("fp"): approved_fps.add(r["fp"].strip().lower())
            if r.get("Thumbprint"): approved_fps.add(r["Thumbprint"].strip().lower())

# 1) Zeek x509.log 解析（制表符分隔，按 #fields 对齐）
x509_fields = []
roots_seen, ca_sans, sig_algs, expiring_soon = [], collections.Counter(), collections.Counter(), []
x509_path = os.path.join(log_dir, "x509.log")
fp_to_row = {}
if os.path.isfile(x509_path):
    with open(x509_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("#fields"):
                x509_fields = line.rstrip("\n").split("\t")[1:]
            elif line.startswith("#") or not line.strip():
                continue
            else:
                r = dict(zip(x509_fields, line.rstrip("\n").split("\t")))
                fp_to_row[r.get("fp", "")] = r

for fp, r in fp_to_row.items():
    is_ca = str(r.get("basic_constraints_ca", "F")) in ("T", "true", "True", "1")
    subj = r.get("subject", "")
    issuer = r.get("issuer", "")
    if is_ca and subj and subj == issuer and fp and (fp.lower() not in approved_fps and subj not in approved_subjects):
        roots_seen.append({"fp": fp, "subject": subj, "not_after": r.get("not_after")})
    sig_algs[r.get("sig_alg", "unknown")] += 1
    # 名称约束/SAN 初筛：非 CA 证书若 san_dns 含内部保留域后缀或通配过多，标记复核
    san = r.get("san_dns", "")
    if not is_ca and san and san != "-":
        dns_list = [x for x in re.split(r'\\x18|\x18|,|\s+', san) if x and x != "-"]
        wc = sum(1 for d in dns_list if d.startswith("*."))
        if len(dns_list) >= 20 or wc >= 5:
            ca_sans["san_count_or_wildcard_spike"] += 1

# 2) CT JSON 导出（crt.sh JSON 数组结构字段 id, issuer_name, common_name, name_value, not_before, not_after, serial_number, entry_timestamp）
ct_internal_tld, ct_lookalike = [], []
internal_markers = (".corp", ".local", ".internal", ".lan", ".test", ".example", ".invalid")
if os.path.isfile(ct_json):
    try:
        entries = json.load(open(ct_json, encoding="utf-8"))
    except Exception:
        entries = []
    for e in entries if isinstance(entries, list) else []:
        names = str(e.get("name_value", "")) + "\n" + str(e.get("common_name", ""))
        for nm in names.splitlines():
            nm = nm.strip().lower().lstrip("*.")
            if nm.endswith(internal_markers):
                ct_internal_tld.append({"id": e.get("id"), "domain": nm, "issuer": str(e.get("issuer_name", ""))[:80]})

print(json.dumps({
    "x509_records_total": len(fp_to_row),
    "unapproved_self_signed_roots_in_zeek": roots_seen[:30],
    "unapproved_self_signed_roots_count": len(roots_seen),
    "sig_alg_distribution": dict(sig_algs.most_common(12)),
    "san_anomaly_counts": dict(ca_sans),
    "ct_internal_tld_hits_count": len(ct_internal_tld),
    "ct_internal_tld_samples": ct_internal_tld[:20]
}, ensure_ascii=False, indent=2))
PY
```

> Zeek TSV 的向量字段默认用 `\x18`（ASCII 24）分隔而非逗号，落盘前 Zeek 常对非打印字符做 `\xHH` 转义（表现为字面四字符 `\x18`）——`san_dns` 解析时同时兼容 `\x18`、字面 `\\x18`、逗号与空白分隔，避免把整个向量当一个域名：用 `re.split(r'\\x18|\x18|,|\s+', san)` 拆分并过滤空串与 `-`。

## 预期输出或字段样例

PowerShell 4887 XML 解析输出合成样例：

```text
TimeCreated : 2026-12-24 02:15:11
EventID     : 4887
RecordId    : 9012345
Fields      : RequesterName=corp.example.test\svc-legacy; SerialNumber=1a04b9c2; CertificateTemplate=WebServer; CertificateEffectiveDate=2026-12-24 02:15:11; CertificateExpirationDate=2027-12-24 02:15:11
```

> 上面 `RequesterName`、`SerialNumber`、`CertificateTemplate` 字段名与本库 [ADCS 防守检查卡](../../Windows/防守检查命令卡/ADCS.md) 一致，SAN 内容若在请求属性中则出现在 `Attributes` 字符串里（如 `san:dnsname=<DOMAIN>` 格式），解析 `Attributes` 字段搜 `san:` 前缀即可提取请求者自定义 SAN。

CRL 检查输出合成样例：

```json
{"nextUpdate": "Dec 20 03:00:00 2026 GMT", "lastUpdate": "Dec 13 03:00:00 2026 GMT", "crl_expired": true, "age_hours": 263.4}
```

CT/信任根脚本合成输出：

```json
{
  "x509_records_total": 420,
  "unapproved_self_signed_roots_in_zeek": [{"fp": "<SHA1_FP_PLACEHOLDER>", "subject": "CN=Unapproved Internal Root CA, O=<LAB_ORG>", "not_after": "2036-12-24 00:00:00"}],
  "unapproved_self_signed_roots_count": 1,
  "sig_alg_distribution": {"sha256WithRSAEncryption": 380, "ecdsa-with-SHA256": 39, "sha1WithRSAEncryption": 1},
  "san_anomaly_counts": {"san_count_or_wildcard_spike": 2},
  "ct_internal_tld_hits_count": 3,
  "ct_internal_tld_samples": [{"id": 1234567890, "domain": "intranet.corp", "issuer": "CN=Public Test CA (<SYNTHETIC>)"}]
}
```

## 失败或空结果判据

- **Security 日志查 4886/4887 返回空且 `auditpol` 显示「无审核」**：审核策略未启用「证书服务」/「审核认证服务」审计。下一步：在授权基线整改流程中开启审核并配置日志大小覆盖周期；不要以当前空日志证明「无异常签发」。另外 CA 数据库（`certutil -view`）本身记录已签发证书，可作为绕过事件缺失的补查来源。
- **Zeek `x509.log` 为空或根证书数极少**：① 网络镜像只采到 TLS 1.3 加密流量（见前文提醒）；② Zeek `x509` 日志默认写入但日志保留策略轮转过早；③ 流量不在 Zeek 监听接口上。先用 `ls -lh <LOG_DIR>/ssl.log <LOG_DIR>/x509.log` 和 `zeekctl` 状态核对采集健康，再用主机侧证书库盘点与主动证书核对补齐。
- **OCSP `openssl ocsp` 返回 `Error querying OCSP server` 或 `Timeout`（退出码非 0）**：区分网络 ACL（防火墙只放行 CA 服务器到 OCSP，不放行测试工作站）、OCSP responder 宕机、或 DNS 解析失败（加 `-url http://<TARGET_IP>:<PORT>` 直连 IP 测试时注意 OCSP 校验签名不受 URL 影响但审计归属需记录）。单次超时不能告警「OCSP 被阻断」，按基线脚本连续 3 次重试均失败才标记服务异常。
- **CRL `nextUpdate` 过期但业务验证仍返回 `OK`**：OpenSSL `verify` **默认不检查 CRL**！不加 `-crl_check` / `-crl_check_all` 时只建链不查吊销；同理 OCSP stapling（`s_client -status`）客户端是否强制校验取决于应用配置（大量客户端只检查 stapling 存在而不拒绝 stapled `revoked` 或忽略无 stapling）。必须显式加 `-crl_check` 并配 CRL 文件或 AIA 拉取能力测试。

```bash
# 显式启用 CRL 检查（CRL 文件经 openssl verify 的 -CRLfile 或目录哈希提供，按 OpenSSL 版本核对参数名）
openssl verify -help 2>&1 | grep -i crl
openssl verify -CAfile <ROOT_CA_PEM> -untrusted <INT_CA_PEM> -crl_check -CRLfile <CRL_PEM> <LEAF_PEM> 2>&1
```

## 对应事件与日志字段

| 数据源与路径占位符 | 事件 ID / 类型 | 关键字段 | 判读要点 |
| --- | --- | --- | --- |
| Windows Security `<LOG_PATH>` | **4886**（收到证书请求）、**4887**（批准并签发）、**4888**（拒绝签发）、**4898**（加载模板）、**4899**（模板更新）、**4891**（检索归档私钥，启用审计时） | `RequesterName`、`SerialNumber`、`CertificateTemplate`、`RequestId`（4886/4887/4888，字段名按 XML `Data Name` 核对）；4899 的模板名称字段（如 `TemplateName` 或 `ObjectName`）写卡时以本机事件 XML 为准；`SubjectUserName`（执行操作账号） | 非运维窗口模板修改（4899）或大批量同 `RequesterName` 4887 为高危前置信号 |
| Windows Security `<LOG_PATH>` | **5136**（目录服务对象被修改）、**4662**（目录服务对象访问） | `ObjectDN`/`ObjectName`（如 CN=<TEMPLATE_NAME>,CN=Certificate Templates,CN=Public Key Services,CN=Services,CN=Configuration,... 或 NTAuthCertificates DN）、`AttributeLDAPDisplayName`、`AttributeValue`、`SubjectUserName` | 监测模板 `msPKI-Certificate-Name-Flag`/`msPKI-Enrollment-Flag`/权限属性或 `NTAuthCertificates` 被改；需开启「审核目录服务更改」 |
| Linux 信任根文件 `<LOG_PATH>`（auditd watch 或定时基线扫描） | auditd `type=SYSCALL`/`PATH`（`<EVENT_ID>` 为 audit 序列号）或自定义定时扫描事件 `<EVENT_ID>` | `name`（如 `/usr/local/share/ca-certificates/<FILE>.crt` 或 `/etc/pki/ca-trust/source/anchors/<FILE>.pem`）、`exe`（`update-ca-certificates`、`update-ca-trust`）、`auid` | 非配置管理工具或人工运维账号向信任锚目录写入新 `.crt`/`.pem` 文件，直接指向新根植入 |
| Zeek `ssl.log` 与 `x509.log` `<LOG_PATH>` | Zeek 日志类型 `ssl`/`x509`（`<EVENT_ID>` 在 SIEM 占位 `<EVENT_ID>`） | `ssl.log`：`uid`、`server_name`、`validation_status`、`cert_chain_fuids`、`issuer`、`subject`、`ja3`；`x509.log`：`fp`、`issuer`、`subject`、`serial`、`key_type`、`key_length`、`sig_alg`、`basic_constraints_ca`、`san_dns`、`not_before`、`not_after` | 通过 `ssl.log.cert_chain_fuids`（证书 FUID 列表）关联 `x509.log` 文件或 `x509` 记录（Zeek 证书链 FUID 与 `x509.log` `fp` 的关联方式按本机版本核对，最稳关联键是 `uid` 或证书 `fp`/文件 FUID 映射） |
| CT 监控导出 JSON `<LOG_PATH>` | CT 日志条目 `id`（占位 `<EVENT_ID>` 作外部监控记录编号） | `id`、`issuer_name`、`common_name`、`name_value`、`not_before`、`not_after`、`serial_number`、`entry_timestamp` | CT 只反映写入对应公共/专用 CT 日志的证书；攻击者用私有不受 CT 约束的 CA 不会出现在公共 CT |
| OCSP/CRL 服务 Web 访问日志 `<LOG_PATH>` | HTTP 访问日志（`<EVENT_ID>` 映射 Web 状态码或自定义事件码） | `$status`（200/403/404/500）、`$request_time`、`$http_user_agent`、`$remote_addr`、请求 URI（OCSP POST 路径 `/` 或 CRL 路径 `.crl`） | CRL 请求在基线内 404 或 500 骤增说明客户端开始拿不到 CRL（发布点故障或阻断） |

规则方向（Sigma：非授权模板修改 + 私钥/高权限证书签发观察；字段名按本机 XML `Data Name` 核对）：

```yaml
title: AD CS certificate template modified or archived private key retrieved
status: experimental
logsource:
  product: windows
  service: security
detection:
  sel_template_update:
    EventID: 4899
  sel_archived_key:
    EventID: 4891
  condition: sel_template_update or sel_archived_key
fields:
  - TimeCreated
  - Computer
  - SubjectUserName
  - EventID
falsepositives:
  - 证书模板生命周期例行维护（PKI 团队变更窗口与双人审批单核对）
  - 备份/密钥恢复作业读取已归档私钥（须核对备份服务专用账号白名单与工单号）
level: high
```

Sigma 规则（模板策略关键属性被目录修改，需启用审核目录服务更改）：

```yaml
title: AD CS certificate template critical policy attribute modified
status: experimental
logsource:
  product: windows
  service: security
detection:
  sel_eid:
    EventID: 5136
  sel_attr:
    AttributeLDAPDisplayName:
      - msPKI-Certificate-Name-Flag
      - msPKI-Enrollment-Flag
      - msPKI-Private-Key-Flag
      - nTSecurityDescriptor
  condition: sel_eid and sel_attr
fields:
  - TimeCreated
  - SubjectUserName
  - ObjectDN
  - AttributeLDAPDisplayName
falsepositives:
  - AD CS 升级或安装新模板时管理员正常初始化这些属性（核对变更窗口与 Schema/模板基线）
level: high
```

CT 与签发量异常阈值（SIEM/脚本侧聚合，非单事件 Sigma）：

| 检测面 | 建议初始阈值（按基线调整） | 窗口与分组 | 误报来源与调优 |
| --- | --- | --- | --- |
| 单请求者证书签发量 | 1 小时签发数 > 过去 30 天同请求者 P99 的 3 倍且绝对值 > 50（或按服务常态调小） | 1 小时滚动，按 `RequesterName` 分组（CA 代理账号本身可能批量签发，先剔除已知 SCEP/MDM/NDES 代理机器账号） | 新员工入职批量开户、服务器批量上线窗口；与 CMDB 入职/发布批次对齐 |
| 单证书 SAN 数量与通配符 | `count(san_dns) >= 20` 或单证书 `*.` 通配 ≥ 5 个 | 每张新证书 `fp` 或 `SerialNumber` | 负载均衡共享 SAN 证书（CDN/泛域名证书按批准证书模板白名单豁免） |
| 非预期新自签根（主机侧） | 任意一次非批准 `Thumbprint` 出现在 Root 存储 | 每日扫描 diff（或文件/registry watch 实时） | Windows 更新根证书计划或域管理员推送内部根（变更单号关联；Sysmon 13 监控注册表键需开对应规则） |
| CRL 过期或 OCSP 不可达 | CRL `nextUpdate < now`（0 容忍过期）或同一 CA OCSP 连续 3 次验证签名失败/超时 | 每 15–30 分钟探测一次，按 `ca_id` 汇总 | CA 正常发布窗口切换短暂抖动（重试 3 次、间隔 60 秒再告警）；OCSP 签名验证失败单独报高危（防伪造响应） |
| CT 中内部保留后缀或品牌仿冒 | 内部专用后缀（`.corp` 等）任意 1 条即报；外部域名与品牌 Levenshtein 距离 ≤ 2 的新证书首次出现 | 按 CT `id` 去重增量拉取 | 公开 `.test` 测试域名本身允许公共注册（把 `.test`/`.example` 与真实内部后缀分开配置，真实内部后缀如企业私有 `.corp` 优先级更高） |

## 来源与许可

- IETF RFC 5280（X.509 证书与 CRL Profile、`basicConstraints`、`nameConstraints` §4.2.1.10、CRL `nextUpdate`）：<https://www.rfc-editor.org/rfc/rfc5280.txt>，IETF Trust 版权条款（库内已归档纯文本：[上游原文/RFC5280/rfc5280.txt](上游原文/RFC5280/rfc5280.txt)）。版本 RFC 5280（2008-05），取得时间 2026-12-24。
- IETF RFC 6962（Certificate Transparency v1）与 RFC 9162（Certificate Transparency Version 2.0）：<https://www.rfc-editor.org/rfc/rfc6962.txt>、<https://www.rfc-editor.org/rfc/rfc9162.txt>，IETF Trust 条款，取得时间 2026-12-24。
- Microsoft Learn：证书服务审核策略与事件 4886/4887/4888/4891/4898/4899、5136/4662 事件参考（<https://learn.microsoft.com/windows-server/identity/ad-cs/> 与 <https://learn.microsoft.com/windows/security/threat-protection/auditing/> 下对应事件页，字段名在部署机按 XML `Data Name` 核对）；Windows CAPI2 日志（`Microsoft-Windows-CAPI2/Operational`）文档。Microsoft 文档许可，取得时间 2026-12-24。
- OpenSSL 3.x 文档：`verify(1)`（`-CAfile`、`-untrusted`、`-crl_check`、`-CRLfile`、`-x509_strict`）、`x509(1)`（`-ext`）、`crl(1)`（`-nextupdate`）、`ocsp(1)`（`-issuer`、`-cert`、`-CAfile`、`-verify_other`）：<https://www.openssl.org/docs/>（Apache-2.0）。本机 OpenSSL 3.6.3 已通过只读 `-help` 核对 `x509` 的 `-ext`、`-checkend`、`verify` 相关参数存在性（`openssl verify -help` 已在上方命令中作为用户执行核对命令给出，本机未执行网络 OCSP 查询）。
- Zeek 文档（`ssl.log`、`x509.log` 字段与 Zeek TSV `#separator`/`vector_separator` 格式说明，<https://docs.zeek.org/>）与 crt.sh JSON 接口字段说明（<https://crt.sh/>，crt.sh 查询结果版权属证书公开数据，查询接口按服务条款使用，本卡仅读离线 JSON）。取得时间 2026-12-24。
- 库内关联：[证书运维检测映射](检测映射.md)、[机制与源码拆解](机制与源码拆解.md)、[ADCS 与 PKI 攻击](../凭据获取与身份攻击/ADCS与PKI攻击/README.md)、[ADCS 防守检查卡](../../Windows/防守检查命令卡/ADCS.md)、[证书清单](../../密码学检查卡/证书清单.md)、[吊销状态](../../密码学检查卡/吊销状态.md)、[CT 监控](../../密码学检查卡/CT监控.md)。
- 许可与适用条件：本页自写正文、脚本与 Sigma 草案采用 MIT，见 [本项目自写片段](../../参考资料/来源说明/本项目自写片段.md)；RFC/微软/Zeek/OpenSSL 文档按原许可。适用条件：仅用于自有或授权 PKI 的被动日志与离线证书核验；未对真实 CA 或 OCSP 服务发请求，未修改 AD 或证书模板。

## 证据状态

证据状态：文档核对

- 事件号与基础字段交叉核对自库内已核对卡片 [ADCS 防守检查卡](../../Windows/防守检查命令卡/ADCS.md) 与证书运维源码专题；OpenSSL `x509` 参数已由本机 3.6.3 `-help` 核对，`verify`/`crl`/`ocsp` 参数按官方文档核对（脚本内保留 `openssl verify -help | grep -i crl` 供本机核对）。
- 未运行 Zeek、Suricata、CT 在线拉取或 AD CS 真实环境测试；4899/4891 完整字段名、Zeek `ssl.log` 证书链 FUID 关联细节与 Windows 根证书注册表监控路径均标注了部署前核对项。
