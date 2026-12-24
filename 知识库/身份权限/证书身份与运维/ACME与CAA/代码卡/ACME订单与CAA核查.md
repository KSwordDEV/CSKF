# ACME 订单、CAA 与 ARI 离线核查（R-DEEP-121）

语言/运行时：Python 3.11+（仅标准库 `base64`、`json`、`sys`） ｜ 平台与架构：任意平台（只读解析管理员导出的 JSON，不连接 ACME CA 或 DNS 服务器） ｜ 依赖与版本：Python 3.11+；对照 cert-manager `v1.22.0` 与 RFC 8555/8659/8737/8738/9773 ｜ 前提与权限：已授权的隔离靶场或自有测试域；输入为只读导出，不含账户私钥、EAB 凭据或真实生产域名 ｜ 动作：核对 CAA `issue`/`issuewild` 与目录 `caaIdentities`、DNS-01 委派前提、Order/Challenge 状态字段与 ARI `renewalInfo` 标识构造 ｜ 占位符：`<EXPORT_FILE>`、`<DOMAIN>`、`<CA_IDENTITY>`、`<AKI_KEYID_HEX>`、`<CERT_SERIAL_HEX>` ｜ 证据状态：文档核对

## 1. 机制与原文依据

- [RFC 8555](../../上游原文/RFC8555/rfc8555.txt) 第 1298–1304 行给出目录字段 `caaIdentities`：CA 用来在 CAA `issue`/`issuewild` 中识别自身的主机名，客户端据此配置 CAA 记录；第 2447 行 §7.4 规定订单申请流程。[RFC 8659](../../上游原文/RFC8659/rfc8659.txt) 第 205–223 行明确 CAA 由 **CA 侧**在签发前检查：“Before issuing a certificate, a compliant CA MUST check for publication of a Relevant RRset... The search for a CAA RRset climbs the DNS name tree from the specified label up to, but not including, the DNS root `.` until a CAA RRset is found.”；第 343、413、415–424 行区分 `issue` 与 `issuewild`（`issuewild` 仅对通配符生效且若存在至少一个 `issuewild` 则忽略 `issue`）。
- DNS-01 委派前提：当 `_acme-challenge.<DOMAIN>` 通过 CNAME 指向另一个授权区域时，ACME 服务器按 RFC 8555 §8.4 跟随 CNAME 验证 TXT，而 CAA 检查针对被验证的 FQDN 及委派目标解析链（RFC 8659 §3 追逐别名），因此目标区域 CAA 也必须允许该 CA；[RFC 8737](../../上游原文/RFC8737/rfc8737.txt) 为 TLS-ALPN-01 扩展，[RFC 8738](../../上游原文/RFC8738/rfc8738.txt) 第 133 行规定 IP 标识符不得用 `dns-01` 验证。
- [RFC 9773](../../上游原文/RFC9773/rfc9773.txt) 第 163–188 行给出 ARI 无认证 GET 路径构造：`url = renewalInfo || '/' || base64url(AKI keyIdentifier) || '.' || base64url(Serial)`，两段均去掉尾部 `=`；第 165–171 行说明 `renewalInfo` URL 来自 Directory 对象。
- cert-manager `v1.22.0` 源码：[types_order.go](../../上游原文/cert-manager-v1.22.0/pkg/apis/acme/v1/types_order.go) 第 111–129 行 `OrderStatus` 含 `URL`、`FinalizeURL`、`Authorizations`；[sync.go](../../上游原文/cert-manager-v1.22.0/pkg/controller/acmeorders/sync.go) 第 115–147 行按 `IsFailureState` → `URL==""` → `FinalizeURL==""` → `anyAuthorizationsMissingMetadata` → `Valid` 顺序分派；[types_challenge.go](../../上游原文/cert-manager-v1.22.0/pkg/apis/acme/v1/types_challenge.go) 第 77–96 行说明 HTTP-01 的 `Key` 为 `<JWK thumbprint>.<token>`，DNS-01 为该串的 base64(SHA-256)；[acmechallenges/sync.go](../../上游原文/cert-manager-v1.22.0/pkg/controller/acmechallenges/sync.go) 第 173–192 行通过 `solver.Present`/`Check`/`CleanUp` 接口推进并写 `Presented`/`PresentedAt`；[util.go](../../上游原文/cert-manager-v1.22.0/pkg/acme/util.go) 第 59–74 行 `ARIEnabledForIssuer` 决定 ARI 来源。

### 文件名 第 1/2 段：配置载入与 RFC 8659 相关 CAA RRset 判定

下两段按序拼合为 `acme_caa_audit.py`。第一段读取只读导出 JSON，并按 RFC 8659 §3 从 FQDN 向上爬到根实现 `RelevantCAASet`，同时区分 `issue` 与 `issuewild` 的适用性。

```python
# acme_caa_audit.py 第 1/2 段：载入导出与计算 RelevantCAASet
import base64
import json
import sys


def b64url(raw: bytes) -> str:
    """按 RFC 9773 §4.1 做 base64url 编码并去掉尾部 '='。"""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def relevant_caa_rrset(fqdn: str, zones: dict[str, list[dict]]) -> list[dict]:
    """RFC 8659 §3：从 FQDN 逐标签上溯，返回首个非空的 CAA RRset。"""
    labels = fqdn.rstrip(".").split(".")
    # 上界不含 DNS 根 '.'，因此遍历 n 个标签直到空集
    for i in range(len(labels)):
        name = ".".join(labels[i:])
        rrset = zones.get(name, [])
        if rrset:
            return rrset
    return []


def caa_allows(rrset: list[dict], ca_identity: str, wildcard: bool) -> tuple[bool, str]:
    """按 RFC 8659 §4.2/4.3 判定 issue/issuewild 是否允许 ca_identity。"""
    ca = ca_identity.lower().rstrip(".")
    wild = [r for r in rrset if r.get("tag") == "issuewild"]
    # 存在至少一个 issuewild 时，忽略所有 issue 标签
    tags = [r.get("tag") for r in wild] if wild else [r.get("tag") for r in rrset if r.get("tag") == "issue"]
    if not tags:
        # 仅含 iodef 或未知标签时不限制签发
        return True, "no-issuance-restriction"
    for r in rrset:
        if r.get("tag") not in tags:
            continue
        value = r.get("value", "").strip()
        # issue 值可带 ';' 分隔参数，取第一段作 issuer domain name
        issuer = value.split(";", 1)[0].strip().lower().rstrip(".")
        if issuer == ca:
            return True, "matched"
        if issuer == "":
            return False, "issue-empty-denies-all"
        if wildcard and r.get("tag") == "issuewild":
            continue
    return False, "no-matching-issuer"


def load_export(path: str) -> dict:
    """读取管理员导出的只读 JSON，顶层必须为对象。"""
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("export root must be an object")
    return data
```
条件：导出 JSON 由授权管理员提供，字段形状为 `zones`（域名→CAA RRset 列表）、`directory`（含 `caaIdentities`）、`orders`、`challenges`、`certificate`；不解析私钥或账户凭据。
检测/噪声：纯本地文件读取，无网络流量；仅产生进程与文件读取审计事件，无探测行为。

### 文件名 第 2/2 段：DNS-01 委派、Order/Challenge 状态与 ARI 标识核对

第二段把 CAA 结果与 DNS-01 委派目标、cert-manager 状态和 ARI 路径拼合为可读结论，全部输出到 stdout，不写回集群或 CA。

```python
# acme_caa_audit.py 第 2/2 段：委派前提、Order 状态与 ARI 构造
def check_dns01_delegation(domain: str, cname: str, zones: dict, ca_identity: str) -> list[str]:
    """核对 DNS-01 CNAME 目标区域的 CAA 是否同样放行 CA。"""
    findings = []
    if not cname:
        return findings
    target = cname.rstrip(".")
    rrset = relevant_caa_rrset(target, zones)
    ok, reason = caa_allows(rrset, ca_identity, wildcard=False)
    if not ok:
        findings.append(f"DNS-01 CNAME target {target} CAA denies {ca_identity}: {reason}")
    return findings


def check_order(order: dict, directory: dict, zones: dict) -> list[str]:
    """按 cert-manager OrderStatus 与 RFC 8555 核对状态与 CAA 身份。"""
    findings = []
    status = order.get("status", {})
    # sync.go 第 116–119 行：失败态不再重试
    if status.get("state") == "errored":
        findings.append(f"Order errored: {status.get('reason', '')}")
    if status.get("state") == "valid" and not status.get("certificate"):
        findings.append("Order valid but certificate data empty (sync.go 第 139–141 行)")
    identities = [i.lower() for i in directory.get("caaIdentities", [])]
    for auth in status.get("authorizations", []):
        domain = auth.get("identifier", {}).get("value", "")
        wildcard = domain.startswith("*.")
        fqdn = domain[2:] if wildcard else domain
        rrset = relevant_caa_rrset(fqdn, zones)
        for ident in identities or ["<CA_IDENTITY>"]:
            ok, reason = caa_allows(rrset, ident, wildcard)
            if not ok:
                findings.append(f"CAA {fqdn} denies {ident}: {reason}")
        findings.extend(check_dns01_delegation("_acme-challenge." + fqdn,
                                               auth.get("cname", ""), zones,
                                               identities[0] if identities else "<CA_IDENTITY>"))
    return findings


def ari_path(directory: dict, aki_hex: str, serial_hex: str) -> str:
    """RFC 9773 §4.1：base64url(AKI keyIdentifier) + '.' + base64url(Serial)。"""
    base = directory.get("renewalInfo", "").rstrip("/")
    if not base:
        return "<ARI_UNSUPPORTED>"
    # AKI keyIdentifier 与 DER Serial 均为十六进制字节串，不含标签与长度字节
    return f"{base}/{b64url(bytes.fromhex(aki_hex))}.{b64url(bytes.fromhex(serial_hex))}"


def main() -> int:
    """入口：打印逐项结论，发现风险返回 1，无风险返回 0。"""
    data = load_export(sys.argv[1] if len(sys.argv) > 1 else "<EXPORT_FILE>")
    directory = data.get("directory", {})
    zones = data.get("zones", {})
    findings = []
    for order in data.get("orders", []):
        findings.extend(check_order(order, directory, zones))
    for ch in data.get("challenges", []):
        st = ch.get("status", {})
        # Presented 为真但 PresentedAt 缺失时，按 sync.go 说明仅在 WaitInsteadOfSelfCheck 合法
        if st.get("presented") and not st.get("presentedAt"):
            findings.append(f"Challenge {ch.get('spec', {}).get('type', '')} missing presentedAt")
    cert = data.get("certificate", {})
    if cert.get("akiKeyIdHex") and cert.get("serialHex"):
        print("ARI_GET=" + ari_path(directory, cert["akiKeyIdHex"], cert["serialHex"]))
    for item in findings:
        print("FINDING=" + item)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
```
条件：仅对自有测试域与只读导出运行；`caaIdentities` 与 `zones` 由测试环境管理员导出，不能用本脚本替代 CA 侧签发决策。
检测/噪声：离线解析不产生 TLS/DNS 网络包；输出含域名与 CAA 字符串，按日志脱敏要求留存。

## 预期输出与失败分支

- 无风险分支：仅打印 `ARI_GET=<renewalInfo>/<base64url(AKI)>...` 或 `<ARI_UNSUPPORTED>`，退出码 0。
- `FINDING=CAA <domain> denies <issuer>: ...`：CAA 相关 RRset 不允许该 CA；先核对 `issue`/`issuewild` 优先级与 `<CA_IDENTITY>` 是否等于目录中的 `caaIdentities`。
- `FINDING=DNS-01 CNAME target ...`：委派目标区域未放行 CA，需在目标区域补 CAA 而不是只在原始域配置。
- `Order errored` / `Order valid but certificate data empty`：对应 `acmeorders/sync.go` 的失败态与有效态缺证书分支；检查 ACME 服务器返回原因，不要手工改写 `status.url`。

## 对应检测观测与核对清单

| 信号 | 字段/位置 | 误报边界 |
| --- | --- | --- |
| CAA 拒绝签发 | CA 侧签发审计、DNS 查询日志 `CAA <domain>`、证书透明日志缺记录 | `issuewild` 存在时忽略 `issue`；仅含 `iodef` 的 RRset 不限制签发 |
| DNS-01 委派异常 | `_acme-challenge.<DOMAIN>` CNAME 与 TXT 记录、目标区域 CAA 查询 | 正常跨区域委派同样出现 CNAME；必须同时核对目标区域 CAA |
| Order/Challenge 反复失败 | Kubernetes Order `status.state`/`status.reason`、Challenge `status.presented`/`presentedAt`、Event `PresentError`/`CleanUpError` | 网络抖动或 DNS 传播延迟会触发重试；用 `PresentedAt` 与重试间隔区分 |
| ARI 路径异常 | `renewalInfo` Directory 字段、GET `<renewalInfo>/<AKI>.<Serial>` 的 404/200 | 不支持 ARI 的 CA 无该字段；AKI/序列号需与已签发证书一致 |

ATT&CK ID：写卡时核对。本卡是合规配置核查脚本，未绑定具体攻击技术。

## 清理与回滚

- 脚本只读，不修改集群资源、DNS 区域或 CA 状态；删除临时导出 JSON 与 stdout 记录即可。
- 如曾为测试域添加 CAA 记录，按域名变更单恢复原 RRset 并核对解析结果。

## 来源与许可

- 来源与固定版本：[RFC 8555](../../上游原文/RFC8555/rfc8555.txt)、[RFC 8659](../../上游原文/RFC8659/rfc8659.txt)、[RFC 8737](../../上游原文/RFC8737/rfc8737.txt)、[RFC 8738](../../上游原文/RFC8738/rfc8738.txt)、[RFC 9773](../../上游原文/RFC9773/rfc9773.txt)；[cert-manager/cert-manager](https://github.com/cert-manager/cert-manager) 标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d`。
- 取得时间：2026-12-24；SHA-256 见 [上游原文/SHA256SUMS.txt](../../上游原文/SHA256SUMS.txt)，说明见 [上游原文/README.md](../../上游原文/README.md)。
- 许可：RFC 按 IETF Trust BCP 78（8555/8659/8737/8738 代码组件 Simplified BSD，9773 代码组件 Revised BSD）；cert-manager 为 Apache-2.0（`LICENSE`）。非 MIT 上游独立归档，不并入自写 MIT 内容。
- 适用条件：未部署 Kubernetes 集群、未安装 cert-manager、未连接 ACME 服务器或 DNS 解析器，也未执行本脚本；字段与状态机为静态推导。证据状态：**文档核对**。本卡为项目补写，许可 MIT。
