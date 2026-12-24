# SROS2 策略配置

语言/运行时：Python 3.10+（仅标准库 `argparse`/`fnmatch`/`json`/`os`/`sys`/`xml.etree.ElementTree`） ｜ 平台与架构：Linux x86_64/aarch64、Windows 10/11 x64 ｜ 依赖与版本：Python 标准库（3.9+ 的 `xml.etree.ElementTree.indent`）；生成的 XML 对照 SROS2 `0.13.6`（分支 `jazzy`）模板格式 ｜ 前提与权限：离线普通用户权限；只读写显式指定的本地目录，不启动 ROS 节点、不加载 DDS Security 插件、不读写真实私钥 ｜ 动作：把 JSON 策略规格转换为 SROS2 风格 `policy.xml`、DDS Security `permissions.xml` 与 `governance.xml`，审计通配全放行风险并提供本地权限匹配自检 ｜ 占位符：`<SPEC_JSON>`、`<OUT_DIR>` ｜ 证据状态：文档核对

## 用途与范围

SROS2 官方默认策略 `policy.xml` 对 `/*` 同时给了 `publish="ALLOW" subscribe="ALLOW"`（见上游 [policy.xml](../上游原文/sros2/policy/defaults/policy.xml) L7–16），只适合未收敛的最小起步配置。本卡提供一个不依赖 `lxml` 与 ROS 环境的离线生成与审计工具 `sros2_policy_gen.py`，方便离线审阅最小权限策略并把「全放行」配置在部署前拦截下来。

调用链关键约定与易错点：

- SROS2 的 `policy.xml` 版本号为 `0.2.0`，结构是 `<policy><enclaves><enclave path="..."><profiles><profile ns="..." node="...">`；`<topics>` 用 `publish`/`subscribe` 属性，`<services>` 用 `request`/`reply`，`<actions>` 用 `call`/`execute`。
- 转为 DDS `permissions.xml` 时，ROS 话题会加 `rt` 前缀（`permissions.xsl` L118–142 的 `<topic>rt<fqn></topic>`），服务请求/回复映射为 `rq<fqn>Request` 与 `rr<fqn>Reply`（L144–188）；因此离线匹配器比对的是 DDS 线协议话题名（如 `rt/fleet/cmd_vel`），不是裸 ROS 名。
- `permissions.xsl` 先写 `deny_rule` 规则块（L40–51）、再写 `allow_rule` 规则块（L52–63）、最后固定写 `<default>DENY</default>`（L79）；CycloneDDS `access_control.c` 的 `is_readwrite_allowed_by_permissions`（L2027–2040）按链表顺序匹配第一条命中规则。把允许通配规则写在拒绝规则之前或漏掉默认规则都会改变访问结果。
- 本脚本只做离线 XML 生成与匹配自检，**不生成 SMIME 签名**。把文件复制进正式 keystore 前，需用官方 `sros2` 流程（`sros2/keystore/_permission.py` L55–65 的 `_utilities.create_smime_signed_file` 与 L89–92 的 `permissions_xsd.assertValid`）或本地 `openssl smime -sign` 生成 `permissions.p7s` 与 `governance.p7s` 并做 XSD 校验。

校验：将下方 4 个 Python 代码块按顺序拼接为 `sros2_policy_gen.py` 后执行 `python -m py_compile sros2_policy_gen.py` 与 `python sros2_policy_gen.py --selftest`；转换策略规格执行 `python sros2_policy_gen.py --spec <SPEC_JSON> --out-dir <OUT_DIR>`。

## 配置、占位符与日志

JSON 规格 `<SPEC_JSON>` 示例结构（键名固定）：

```text
{
  "domain_id": 7,
  "not_before": "2026-01-01T00:00:00",
  "not_after": "2027-01-01T00:00:00",
  "allow_ros_discovery_topic": true,
  "rules": [
    {"enclave": "/fleet/agv1", "ns": "/fleet", "node": "agv1", "kind": "topics",
     "items": ["/cmd_vel", "/odom"], "publish": "ALLOW", "subscribe": "DENY"}
  ]
}
```

- 顶层可选键：`domain_id`（整数，默认 0）、`not_before`/`not_after`（ISO 时间字符串，格式 `YYYY-MM-DDTHH:MM:SS`）、`allow_ros_discovery_topic`（布尔，默认 `false`，仅在为 `rmw_cyclonedds_cpp` 等内置 RMW 场景部署时按需开启，对照 `_permission.py` L30–35 与 L81–82）。
- `rules[]` 必填键：`enclave`（如 `/fleet/agv1`）、`ns`（命名空间，如 `/fleet`）、`node`（节点名，如 `agv1`）、`kind`（`topics`/`services`/`actions` 之一）、`items`（名称数组，支持 `/` 绝对名、`~` 私有名或相对名）；权限键按 `kind` 取子集：`topics` 用 `publish`/`subscribe`，`services` 用 `request`/`reply`，`actions` 用 `call`/`execute`，值只能是 `ALLOW` 或 `DENY`（未出现的键不写入对应 XML 属性）。
- `<OUT_DIR>`：输出目录，脚本在其中写入 `policy.xml`、`permissions.xml`、`governance.xml` 三个纯文本文件。标准输出打印 JSON 结果，包含 `written` 文件列表与 `findings` 审计发现列表（每项含 `code`、`severity`、`detail`）。

## 分段实现

下面按职责把脚本拆成 4 段，按顺序拼接即为完整 `sros2_policy_gen.py`。

### 1. FQN 解析与 policy.xml 生成（第 1/4 段）

本段实现与 `permissions.xsl` L248–286 一致的名字解析规则，以及按 SROS2 `defaults/policy.xml` 结构输出 `policy.xml` 的构造函数。输入校验在生成前完成，非法 `kind`、权限键或权限值直接抛 `SpecError`。

sros2_policy_gen.py 第 1/4 段：常量映射、名字解析与 policy.xml 构造。
```python
# sros2_policy_gen.py 第 1/4 段：常量映射、名字解析与 policy.xml 构造
import argparse
from fnmatch import fnmatchcase
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

# 各类 SROS2 元素允许出现的权限属性，与 permissions.xsl 的 TranslatePermissions 对应。
KIND_ATTRS = {
    "topics": ("publish", "subscribe"),
    "services": ("request", "reply"),
    "actions": ("call", "execute"),
}
# policy.xml 中各类元素对应的标签名。
KIND_TAG = {"topics": "topic", "services": "service", "actions": "action"}
# 校验 ISO 时间字符串 YYYY-MM-DDTHH:MM:SS，供 not_before/not_after 使用。
ISO_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")


class SpecError(ValueError):
    """策略 JSON 规格不合法时抛出的异常，由主入口转换为退出码 3。"""


def delimit_ns(ns: str) -> str:
    """保证命名空间以单个斜杠结尾：输入命名空间字符串，返回带尾斜杠形式。"""
    if not ns or not ns.startswith("/"):
        raise SpecError(f"namespace must start with '/': {ns!r}")
    return ns if ns.endswith("/") else ns + "/"


def resolve_fqn(name: str, ns: str, node: str) -> str:
    """按 permissions.xsl L248-286 解析 FQN：支持 / 绝对名、~ 节点私有名和普通相对名。"""
    # 绝对名直接原样返回，不拼接命名空间。
    if name.startswith("/"):
        return name
    base = delimit_ns(ns)
    # ~ 私有名对应 XSL 的 concat(delimit_ns(ns), node, substring(name, 2))。
    if name.startswith("~"):
        return f"{base}{node}{name[1:]}"
    # 普通相对名拼在带尾斜杠的命名空间之后。
    return base + name


def validate_rule(rule: dict, idx: int) -> None:
    """校验单条规则字典：无返回值；字段缺失、类型错误或非法取值抛 SpecError。"""
    if not isinstance(rule, dict):
        raise SpecError(f"rule {idx} must be a JSON object")
    for key in ("enclave", "ns", "node", "kind", "items"):
        if key not in rule:
            raise SpecError(f"rule {idx} missing key {key}")
    if not rule["enclave"].startswith("/") or not rule["node"]:
        raise SpecError(f"rule {idx} enclave must start with '/' and node non-empty")
    kind = rule["kind"]
    if kind not in KIND_ATTRS:
        raise SpecError(f"rule {idx} kind must be one of {sorted(KIND_ATTRS)}")
    items = rule["items"]
    if not isinstance(items, list) or not items or not all(isinstance(x, str) and x for x in items):
        raise SpecError(f"rule {idx} items must be a non-empty list of non-empty strings")
    chosen = [a for a in KIND_ATTRS[kind] if a in rule]
    if not chosen:
        raise SpecError(f"rule {idx} needs at least one of {KIND_ATTRS[kind]}")
    for attr in chosen:
        if rule[attr] not in ("ALLOW", "DENY"):
            raise SpecError(f"rule {idx} {attr} must be ALLOW or DENY")


def build_policy_element(spec: dict) -> ET.Element:
    """把 JSON 规格构造成 SROS2 policy.xml 的根 Element：相同 enclave 的 profile 归入同一节点。"""
    if not isinstance(spec, dict) or not isinstance(spec.get("rules"), list) or not spec["rules"]:
        raise SpecError("top-level JSON object must contain a non-empty 'rules' list")
    for idx, rule in enumerate(spec["rules"]):
        validate_rule(rule, idx)
    root = ET.Element("policy", {"version": "0.2.0"})
    enclaves = ET.SubElement(root, "enclaves")
    grouped: dict[str, list[dict]] = {}
    for rule in spec["rules"]:
        grouped.setdefault(rule["enclave"], []).append(rule)
    # 按 enclave 字典序输出，保证同一输入每次生成完全相同的字节序。
    for path in sorted(grouped):
        enclave_el = ET.SubElement(enclaves, "enclave", {"path": path})
        profiles_el = ET.SubElement(enclave_el, "profiles")
        for rule in grouped[path]:
            prof = ET.SubElement(profiles_el, "profile", {"ns": rule["ns"], "node": rule["node"]})
            attrs = {a: rule[a] for a in KIND_ATTRS[rule["kind"]] if a in rule}
            sec_el = ET.SubElement(prof, rule["kind"], attrs)
            for item in rule["items"]:
                ET.SubElement(sec_el, KIND_TAG[rule["kind"]]).text = item
    return root


def xml_bytes(root: ET.Element) -> bytes:
    """序列化 Element 为带 XML 声明与两空格缩进的 UTF-8 字节串。"""
    # Python 3.9+ 内置 indent，不依赖 lxml。
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
```
条件：仅处理本地 JSON 策略规格；`items` 中允许 `*` 通配符（用于离线评估），但生成正式生产策略前须查看本卡第 3 段的审计结果。
检测/噪声：本段不产生日志文件；若 `items` 写成了含空格或空字符串的值，`validate_rule` 抛 `SpecError` 并由主入口返回退出码 3。

### 2. permissions.xml 与 governance.xml 生成（第 2/4 段）

本段用纯 Python 复现 `permissions.xsl` 的核心翻译：按 `DENY` 在前、`ALLOW` 在后生成规则块，可选插入 `ros_discovery_info` 放行块，话题按字母序排序去重，最后固定写 `<default>DENY</default>`。同时按 `defaults/dds/governance.xml` 生成加固治理文件。

sros2_policy_gen.py 第 2/4 段：权限规则映射、governance.xml 与校验逻辑。
```python
# sros2_policy_gen.py 第 2/4 段：权限规则映射、governance.xml 与校验逻辑
# 服务与动作在 DDS 线协议中的 Request/Reply 主题映射，逐字对应 permissions.xsl L144-246。
ACTION_REQ_SUFFIXES = (
    "/_action/cancel_goalRequest", "/_action/get_resultRequest", "/_action/send_goalRequest")
ACTION_REP_SUFFIXES = (
    "/_action/cancel_goalReply", "/_action/get_resultReply", "/_action/send_goalReply")


def mapped_topics(kind: str, attr: str, fqns: list[str]) -> tuple[list[str], list[str]]:
    """返回 (publish_topics, subscribe_topics)：按 permissions.xsl 加 rt/rq/rr 前缀并展开动作主题。"""
    pubs, subs = [], []
    for fqn in fqns:
        if kind == "topics":
            t = f"rt{fqn}"
            if attr == "publish":
                pubs.append(t)
            elif attr == "subscribe":
                subs.append(t)
        elif kind == "services":
            rq, rr = f"rq{fqn}Request", f"rr{fqn}Reply"
            if attr == "request":
                pubs.append(rq)
                subs.append(rr)
            elif attr == "reply":
                pubs.append(rr)
                subs.append(rq)
        elif kind == "actions":
            reqs = [f"rq{fqn}{s}" for s in ACTION_REQ_SUFFIXES]
            reps = [f"rr{fqn}{s}" for s in ACTION_REP_SUFFIXES]
            extra_pub = [f"rt{fqn}/_action/feedback", f"rt{fqn}/_action/status"]
            if attr == "call":
                pubs.extend(reqs)
                subs.extend(reps + extra_pub)
            elif attr == "execute":
                pubs.extend(reps)
                subs.extend(reqs)
    return pubs, subs


def add_rule_block(grant: ET.Element, tag: str, domain_id: int,
                   pub_list: list[str], sub_list: list[str]) -> None:
    """向 grant 追加一条 allow_rule 或 deny_rule：主题排序去重，跳过两侧均为空的块。"""
    pubs, subs = sorted(set(pub_list)), sorted(set(sub_list))
    if not pubs and not subs:
        return
    rule_el = ET.SubElement(grant, tag)
    domains_el = ET.SubElement(rule_el, "domains")
    ET.SubElement(domains_el, "id").text = str(domain_id)
    for sec_name, values in (("publish", pubs), ("subscribe", subs)):
        if not values:
            continue
        sec_el = ET.SubElement(rule_el, sec_name)
        topics_el = ET.SubElement(sec_el, "topics")
        for t in values:
            ET.SubElement(topics_el, "topic").text = t


def build_permissions_element(policy_root: ET.Element, domain_id: int, not_before: str,
                              not_after: str, allow_discovery: bool) -> ET.Element:
    """从 policy.xml 根节点生成 permissions.xml 根节点，保持 deny 先于 allow 的规则顺序。"""
    if not (ISO_TS_RE.match(not_before) and ISO_TS_RE.match(not_after)):
        raise SpecError("not_before / not_after must use YYYY-MM-DDTHH:MM:SS format")
    dds = ET.Element("dds")
    perms = ET.SubElement(dds, "permissions")
    for enclave in policy_root.findall("enclaves/enclave"):
        epath = enclave.attrib["path"]
        grant = ET.SubElement(perms, "grant", {"name": epath})
        ET.SubElement(grant, "subject_name").text = f"CN={epath}"
        validity = ET.SubElement(grant, "validity")
        ET.SubElement(validity, "not_before").text = not_before
        ET.SubElement(validity, "not_after").text = not_after
        # 先收集 DENY 再收集 ALLOW，与 permissions.xsl L40-63 一致。
        for qualifier, tag in (("DENY", "deny_rule"), ("ALLOW", "allow_rule")):
            pubs, subs = [], []
            for prof in enclave.findall("profiles/profile"):
                ns, node = prof.attrib["ns"], prof.attrib["node"]
                for kind, attrs in KIND_ATTRS.items():
                    sec = prof.find(kind)
                    if sec is None:
                        continue
                    for attr in attrs:
                        if sec.attrib.get(attr) != qualifier:
                            continue
                        names = [x.text or "" for x in sec.findall(KIND_TAG[kind])]
                        fqns = [resolve_fqn(n, ns, node) for n in names]
                        p, s = mapped_topics(kind, attr, fqns)
                        pubs.extend(p)
                        subs.extend(s)
            add_rule_block(grant, tag, domain_id, pubs, subs)
        # 对应 permissions.xsl L64-78 与 _permission.py L81-82 的 ROS 图发现信息主题例外。
        if allow_discovery:
            add_rule_block(grant, "allow_rule", domain_id,
                           ["ros_discovery_info"], ["ros_discovery_info"])
        # 默认拒绝规则固定为 DENY，绝不从输入配置覆盖。
        ET.SubElement(grant, "default").text = "DENY"
    return dds


def build_governance_element(domain_id: int, allow_unauth: bool = False) -> ET.Element:
    """生成加固版 governance.xml：拒绝未认证参与者，开启接入控制与发现/RTPS/主题加密签名。"""
    dds = ET.Element("dds")
    rules = ET.SubElement(dds, "domain_access_rules")
    rule = ET.SubElement(rules, "domain_rule")
    domains = ET.SubElement(rule, "domains")
    ET.SubElement(domains, "id").text = str(domain_id)
    vals = {
        "allow_unauthenticated_participants": "true" if allow_unauth else "false",
        "enable_join_access_control": "true",
        "discovery_protection_kind": "ENCRYPT",
        "liveliness_protection_kind": "ENCRYPT",
        "rtps_protection_kind": "ENCRYPT",
    }
    for tag, text in vals.items():
        ET.SubElement(rule, tag).text = text
    ta_rules = ET.SubElement(rule, "topic_access_rules")
    ta_rule = ET.SubElement(ta_rules, "topic_rule")
    ET.SubElement(ta_rule, "topic_expression").text = "*"
    for tag in ("enable_discovery_protection", "enable_liveliness_protection",
                "enable_read_access_control", "enable_write_access_control"):
        ET.SubElement(ta_rule, tag).text = "true"
    ET.SubElement(ta_rule, "metadata_protection_kind").text = "ENCRYPT"
    ET.SubElement(ta_rule, "data_protection_kind").text = "ENCRYPT"
    return dds
```
条件：`domain_id` 必须与运行时 ROS_DOMAIN_ID 一致（对应 `_permission.py` L53 的 `_utilities.domain_id()` 与 L85–87 的域号覆写逻辑）；本函数故意不把 `rtps_protection_kind` 降为 `NONE`，若现场确有兼容需求应先改代码常量并记录审批。
检测/噪声：生成的 `governance.xml` 属于安全配置文本而非运行日志；上线前仍须用 `sros2` 的 XSD 与 SMIME 流程签名（`governance.p7s` / `permissions.p7s`），否则 DDS Security 不会加载未签名文件。

### 3. 静态策略审计与离线匹配器（第 3/4 段）

本段扫描 `policy.xml` 中的全放行与通配 `ALLOW`，并提供与 CycloneDDS 按文档顺序首条命中语义一致的离线匹配函数，方便在写入 keystore 前验证「允许什么、拒绝什么」。

sros2_policy_gen.py 第 3/4 段：静态风险审计与按顺序匹配的权限判定。
```python
# sros2_policy_gen.py 第 3/4 段：静态风险审计与按顺序匹配的权限判定


def audit_policy(policy_root: ET.Element) -> list[dict]:
    """静态检查策略风险：返回 findings 列表，severity 取 high/medium/info；无问题时返回空列表。"""
    findings = []
    for enclave in policy_root.findall("enclaves/enclave"):
        epath = enclave.attrib["path"]
        for prof in enclave.findall("profiles/profile"):
            ns, node = prof.attrib["ns"], prof.attrib["node"]
            for kind, attrs in KIND_ATTRS.items():
                sec = prof.find(kind)
                if sec is None:
                    continue
                for attr in attrs:
                    if sec.attrib.get(attr) != "ALLOW":
                        continue
                    for item_el in sec.findall(KIND_TAG[kind]):
                        raw = item_el.text or ""
                        fqn = resolve_fqn(raw, ns, node)
                        # 裸 /* 全放行与上游默认 policy.xml L8-L15 等效，定为高危。
                        if kind == "topics" and fqn == "/*":
                            findings.append({
                                "code": "ALLOW_ALL_ROOT", "severity": "high",
                                "enclave": epath, "attr": attr, "topic": fqn,
                                "detail": "publish/subscribe ALLOW on /* matches upstream permissive default",
                            })
                        elif "*" in fqn or "?" in fqn:
                            findings.append({
                                "code": "WILDCARD_ALLOW", "severity": "medium",
                                "enclave": epath, "attr": attr, "topic": fqn,
                                "detail": "ALLOW rule contains glob wildcard; narrow to explicit topics if possible",
                            })
    return findings


def _topics_in_rule(rule_el: ET.Element, section: str) -> list[str]:
    """提取单条规则中指定 section（publish 或 subscribe）下的全部主题表达式。"""
    out = []
    for sec in rule_el.findall(section):
        for t in sec.findall("topics/topic"):
            if t.text:
                out.append(t.text)
    return out


def evaluate_permissions(perm_root: ET.Element, cn: str, domain_id: int,
                         section: str, topic_name: str) -> bool:
    """模拟访问控制判定：按 grant 中规则出现顺序匹配首个命中项，未命中回退 default 标签值。"""
    if section not in ("publish", "subscribe"):
        raise ValueError("section must be 'publish' or 'subscribe'")
    for grant in perm_root.findall("permissions/grant"):
        subject = grant.findtext("subject_name") or ""
        if subject != f"CN={cn}":
            continue
        # 在允许/拒绝子节点中按文档顺序遍历（deny_rule 由本生成器排在前面）。
        for child in list(grant):
            if child.tag not in ("allow_rule", "deny_rule"):
                continue
            ids = [el.text for el in child.findall("domains/id")]
            if str(domain_id) not in ids:
                continue
            for pattern in _topics_in_rule(child, section):
                # fnmatchcase 近似 DDS 的通配主题匹配；生产结果以 DDS 插件实测为准。
                if fnmatchcase(topic_name, pattern):
                    return child.tag == "allow_rule"
        # 所有规则都未命中时读取 default，缺失时保守按 DENY 处理。
        return (grant.findtext("default", "DENY") or "DENY").strip() == "ALLOW"
    # 找不到对应身份的 grant 时一律拒绝。
    return False
```
条件：`evaluate_permissions` 只用于离线策略预览，不等同于 DDS 实现中分区（Partition QoS）与主题类型表达式（`topic_expression` 与类型名绑定）的完整求值；`access_control.c` L2036 同时检查 `is_partition_qos_in_criteria`，本函数未展开分区维度。
检测/噪声：`ALLOW_ALL_ROOT` 命中时应阻断直接投入生产；`WILDCARD_ALLOW` 属于收敛提示，对于隔离 SITL 内部的日志订阅节点可能是预期配置。

### 4. 自检与命令行入口（第 4/4 段）

本段覆盖 FQN 三种写法、服务与动作前缀映射、`DENY` 优先于通配 `ALLOW`、域号隔离、`default DENY`、默认全放行审计识别以及文件落盘路径，全部用纯标准库断言完成。

sros2_policy_gen.py 第 4/4 段：内存自检、文件输出与退出码约定。
```python
# sros2_policy_gen.py 第 4/4 段：内存自检、文件输出与退出码约定
def run_selftest() -> list[str]:
    """执行内存自检：全部通过返回用例名列表；任何断言失败抛 AssertionError。"""
    passed = []
    # 1. FQN 解析与 permissions.xsl L248-286 的三个分支对齐。
    assert resolve_fqn("/global/cmd", "/fleet", "agv1") == "/global/cmd"
    assert resolve_fqn("cmd", "/fleet", "agv1") == "/fleet/cmd"
    assert resolve_fqn("~/cmd", "/fleet", "agv1") == "/fleet/agv1/cmd"
    passed.append("fqn_resolution")

    # 2. 构造含通配拒绝 + 通配允许的最小权限策略并生成 permissions/governance。
    spec = {
        "domain_id": 7, "not_before": "2026-01-01T00:00:00", "not_after": "2027-01-01T00:00:00",
        "allow_ros_discovery_topic": True,
        "rules": [
            {"enclave": "/fleet/agv1", "ns": "/fleet", "node": "agv1", "kind": "topics",
             "items": ["admin/*"], "publish": "DENY", "subscribe": "DENY"},
            {"enclave": "/fleet/agv1", "ns": "/fleet", "node": "agv1", "kind": "topics",
             "items": ["/cmd_vel", "/odom", "/fleet/*"], "publish": "ALLOW", "subscribe": "DENY"},
            {"enclave": "/fleet/agv1", "ns": "/fleet", "node": "agv1", "kind": "services",
             "items": ["call_taxi"], "request": "ALLOW"},
        ],
    }
    pol = build_policy_element(spec)
    assert pol.attrib["version"] == "0.2.0" and pol.find("enclaves/enclave").attrib["path"] == "/fleet/agv1"
    perm = build_permissions_element(pol, 7, spec["not_before"], spec["not_after"], True)
    gov = build_governance_element(7, allow_unauth=False)
    # XML 往返解析必须成功。
    perm2 = ET.fromstring(xml_bytes(perm))
    assert perm2.find("permissions/grant/default").text == "DENY"
    assert perm2.find("permissions/grant/validity/not_before").text == spec["not_before"]
    # domains/id 已按传入 domain_id 写入。
    assert perm2.find("permissions/grant/allow_rule/domains/id").text == "7"
    passed.append("xml_roundtrip_and_domain_id")

    # 3. 拒绝规则先命中：/fleet/admin/x 被拒，/fleet/cmd_vel 放行，/other 默认拒绝。
    assert evaluate_permissions(perm2, "/fleet/agv1", 7, "publish", "rt/fleet/admin/x") is False
    assert evaluate_permissions(perm2, "/fleet/agv1", 7, "publish", "rt/fleet/cmd_vel") is True
    assert evaluate_permissions(perm2, "/fleet/agv1", 7, "subscribe", "rt/fleet/cmd_vel") is False
    assert evaluate_permissions(perm2, "/fleet/agv1", 7, "publish", "rt/not_listed") is False
    # 域号不匹配时拒绝。
    assert evaluate_permissions(perm2, "/fleet/agv1", 8, "publish", "rt/fleet/cmd_vel") is False
    # CN 不匹配时拒绝。
    assert evaluate_permissions(perm2, "/other", 7, "publish", "rt/fleet/cmd_vel") is False
    # ros_discovery_info 显式放行但无 rt 前缀。
    assert evaluate_permissions(perm2, "/fleet/agv1", 7, "subscribe", "ros_discovery_info") is True
    passed.append("deny_precedence_domain_cn_default")

    # 4. 服务 request 映射到发布 rq...Request 与订阅 rr...Reply。
    svc_pub = perm2.findall(".//allow_rule/publish/topics/topic")
    pub_texts = {t.text for t in svc_pub}
    assert "rq/fleet/call_taxiRequest" in pub_texts, pub_texts
    assert "rr/fleet/call_taxiReply" not in pub_texts
    passed.append("service_request_mapping")

    # 5. 治理文件拒绝未认证参与者，默认策略审计能报出 ALLOW_ALL_ROOT 高危。
    assert gov.find(".//allow_unauthenticated_participants").text == "false"
    default_spec = {
        "rules": [{"enclave": "/e", "ns": "/", "node": "d", "kind": "topics",
                   "items": ["/*"], "publish": "ALLOW", "subscribe": "ALLOW"}]
    }
    findings = audit_policy(build_policy_element(default_spec))
    assert any(f["code"] == "ALLOW_ALL_ROOT" and f["severity"] == "high" for f in findings), findings
    # 严格策略审计不会报 ALLOW_ALL_ROOT（本例第三条 ALLOW 是 /*，会报；单独窄策略验证）。
    narrow = {"rules": [{"enclave": "/e", "ns": "/f", "node": "n", "kind": "topics",
                         "items": ["/odom"], "subscribe": "ALLOW"}]}
    assert audit_policy(build_policy_element(narrow)) == []
    passed.append("audit_flags_permissive_default")

    # 6. 非法属性值被 SpecError 拒绝。
    try:
        build_policy_element({"rules": [{"enclave": "/e", "ns": "/", "node": "n",
                                         "kind": "topics", "items": ["/a"], "publish": "MAYBE"}]})
    except SpecError:
        passed.append("invalid_value_rejected")
    else:
        raise AssertionError("SpecError not raised for invalid permission value")
    return passed


def main(argv: list[str] | None = None) -> int:
    """命令行入口：退出码 0 成功、2 参数缺失、3 规格非法、4 读写失败、5 自检失败、6 严格模式高危。"""
    parser = argparse.ArgumentParser(description="Offline SROS2 policy and permissions generator")
    parser.add_argument("--selftest", action="store_true", help="run in-memory tests")
    parser.add_argument("--spec", help="input JSON policy specification path")
    parser.add_argument("--out-dir", help="output directory for policy/permissions/governance XML")
    parser.add_argument("--strict", action="store_true", help="exit 6 if any high severity finding exists")
    args = parser.parse_args(argv)
    if args.selftest:
        try:
            names = run_selftest()
        except AssertionError as exc:
            print(f"SELFTEST_FAIL: {exc}", file=sys.stderr)
            return 5
        print(json.dumps({"selftest": "PASS", "cases": names}, ensure_ascii=False))
        return 0
    if not args.spec or not args.out_dir:
        print("provide --selftest or both --spec and --out-dir", file=sys.stderr)
        return 2
    try:
        with open(args.spec, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
        pol = build_policy_element(spec)
        domain_id = int(spec.get("domain_id", 0))
        if domain_id < 0 or domain_id > 232:
            raise SpecError("domain_id must be between 0 and 232")
        nb = spec.get("not_before", "2026-01-01T00:00:00")
        na = spec.get("not_after", "2027-01-01T00:00:00")
        disc = bool(spec.get("allow_ros_discovery_topic", False))
        perm = build_permissions_element(pol, domain_id, nb, na, disc)
        gov = build_governance_element(domain_id, allow_unauth=False)
    except (OSError, ValueError, SpecError) as exc:
        print(f"SPEC_ERROR: {exc}", file=sys.stderr)
        return 3
    findings = audit_policy(pol)
    if args.strict and any(f["severity"] == "high" for f in findings):
        print(json.dumps({"written": [], "blocked_by_strict": True, "findings": findings},
                         ensure_ascii=False, indent=2))
        return 6
    try:
        os.makedirs(args.out_dir, exist_ok=True)
        written = []
        for name, root in (("policy.xml", pol), ("permissions.xml", perm), ("governance.xml", gov)):
            p = os.path.join(args.out_dir, name)
            with open(p, "wb") as fh:
                fh.write(xml_bytes(root))
            written.append(p)
    except OSError as exc:
        print(f"WRITE_ERROR: {exc}", file=sys.stderr)
        return 4
    print(json.dumps({"domain_id": domain_id, "written": written, "findings": findings},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```
条件：生成目录 `<OUT_DIR>` 建议放在空目录或新建的临时配置目录中；若目录下已有同名 `policy.xml`、`permissions.xml`、`governance.xml`，本脚本会直接覆盖，执行前先备份。
检测/噪声：脚本只写本地三个 XML 文件与标准输出 JSON，不调用外部进程、不修改环境变量、不创建私钥；返回码 6 表示 `--strict` 审计拦截成功，不是程序崩溃。

## 预期行为与失败分支

证据状态为 `文档核对`：拼接后的 `sros2_policy_gen.py` 在本机通过了 `py_compile` 与 `--selftest` 断言，但未在 ROS 2 Humble/Jazzy 运行时或 CycloneDDS 安全插件中实际加载，也未生成 SMIME `.p7s` 签名文件，不能标 `靶场实测`。

- `--selftest`：标准输出打印 `{"selftest": "PASS", "cases": [...]}`，退出码 0；失败时标准错误打印 `SELFTEST_FAIL: ...` 并返回退出码 5。
- 正常转换 `--spec <SPEC_JSON> --out-dir <OUT_DIR>`：标准输出 JSON 中 `written` 列出 3 个生成文件的绝对/相对路径，`findings` 列出审计结果，退出码 0（若有 medium 发现，仍返回 0，由人审阅）。
- `--strict` 拦截：当 `findings` 存在 `severity == "high"`（如 `ALLOW_ALL_ROOT`）时不写任何 XML 文件，`written` 为空并带 `blocked_by_strict: true`，退出码 6。
- 退出码 2：参数不足（只给了 `--spec` 未给 `--out-dir` 等），标准错误提示 `provide --selftest or both --spec and --out-dir`。
- 退出码 3：`SPEC_ERROR`（JSON 解析失败、`items` 为空、权限值不是 `ALLOW`/`DENY`、时间格式不匹配、非法 `domain_id` 或文件读取失败），不落盘文件。
- 退出码 4：`WRITE_ERROR`，通常是 `<OUT_DIR>` 不可写、路径被同名文件占用或无目录创建权限；可能已写入前 1–2 个文件，需手工清理残留文件。
- 生成的 XML 与官方 `sros2` 输出的差异：本卡省略了根元素上的 `xsi:noNamespaceSchemaLocation` 属性，以便零依赖纯标准库生成；正式部署时官方 `_permission.py` 会执行 XSLT 与 `permissions_xsd.assertValid`（L68–92），建议将本卡产物作为审阅稿交给官方 `ros2 security create_permission` 流程产出最终签名文件。

## 对应检测观测

- 策略过宽信号：对照 [policy.xml](../上游原文/sros2/policy/defaults/policy.xml) L7–16 的 `ALLOW` + `/*` 默认配置，审计发现 `ALLOW_ALL_ROOT` 或大量 `WILDCARD_ALLOW` 时说明节点权限未收敛，易受未授权话题注入或窃听影响。CycloneDDS 侧运行时若出现权限拒绝，日志来自 `access_control.c`（如 `is_allowed_by_rule` / `is_allowed_by_default_rule` 拒绝分支，L2000–2040 附近函数）。
- 身份与授权失败观测：DDS Security 插件启用后，握手或访问失败对应 CycloneDDS 日志中的 `DDS_SECURITY_ERR_*` 与 `validate_local_identity`（`authentication.c` L655–689 检查 `identity_cert`、`identity_ca`、`private_key` 三个属性缺失即报错）异常；现场日志字段通常含 participant GUID、identity handle、异常 code 与消息文本。
- 发现层与权限层关联：CycloneDDS 的 `access_control.c` L87–88 声明了按 `domain_id`、主题名、`identity_subject_name` 判定参与者与主题权限的函数（`is_participant_allowed_by_permissions` 定义在 L2000–2010）；策略中 `subject_name`（`CN=<enclave path>`）必须与身份证书 Common Name 严格一致，否则 `evaluate_permissions` 返回 False、运行端也会因找不到匹配 grant 而拒绝。
- ATT&CK 映射：针对 ROS/DDS 发布订阅的未授权消息注入与发现协议滥用没有唯一固定的 ATT&CK 子编号，写卡时核对；可在工业控制/网络类 ATT&CK 条目（如网络嗅探 T1040、协议操纵相关技术）旁注明「写卡时核对」，不要硬编不适用的编号。策略静态审计本身链接本目录 [检测映射.md](../检测映射.md)。

## 清理与回滚

- 清理离线产物：直接删除 `<OUT_DIR>` 下的 `policy.xml`、`permissions.xml`、`governance.xml`（脚本不创建其他文件），以及拼接测试用的 `sros2_policy_gen.py` 和 `__pycache__/`。
- 回滚到宽松 SITL 基线：仅在隔离 SITL 环境中，用 SROS2 官方工具重新生成 keystore/enclave（默认模板即 [policy.xml](../上游原文/sros2/policy/defaults/policy.xml) 的宽松策略），或通过环境变量 `ROS_SECURITY_ENABLE=false` / 取消 `ROS_SECURITY_KEYSTORE` 临时关闭安全加载（该操作仅限本地隔离测试，严禁在生产或共用现场网络执行）。
- 不要把回滚用的宽松 `policy.xml` 替换正式生产 enclave；回滚后必须重新运行 `sros2` 的签名步骤并重启对应 DDS 参与者才能生效。

## 来源与许可

- 策略与权限结构：ros2/sros2 分支 `jazzy`（commit `80a08ffa1bccd2de602c2acd120b209ad5f8ce83`，包版本 `0.13.6`），归档路径（仓库原路径为 `sros2/sros2/...`）：
  - `policy.xml` 默认宽松模板：[上游原文/sros2/policy/defaults/policy.xml](../上游原文/sros2/policy/defaults/policy.xml)（L1–21）。
  - `governance.xml` 默认治理模板：[上游原文/sros2/policy/defaults/dds/governance.xml](../上游原文/sros2/policy/defaults/dds/governance.xml)（L4–25）。
  - XSLT 翻译模板：[上游原文/sros2/policy/templates/dds/permissions.xsl](../上游原文/sros2/policy/templates/dds/permissions.xsl)（L9–17 validity、L25–79 allow/deny/discovery/default、L118–286 主题与服务/动作映射与 FQN 解析）。
  - 权限签名与 XSD 校验流程：[上游原文/sros2/keystore/_permission.py](../上游原文/sros2/keystore/_permission.py)（L30–35 RMW 列表、L50–65 enclave 路径与 SMIME 签名、L68–95 XSD 校验与域号覆写）。
- DDS Security 权限判定与身份属性：Eclipse CycloneDDS `0.10.5`（commit `2cdd114cbd18340c606573b4cc8dc20cc161ec5a`）`access_control.c`（L1977–1987 按 domain 过滤规则迭代器、L2000–2040 参与者/主题/读写权限首条命中与 `<default>` 回退）、`authentication.c`（L655–689 本地身份证书属性校验）；归档见 [access_control.c](../上游原文/cyclonedds/src/security/builtin_plugins/access_control/src/access_control.c) 与 [authentication.c](../上游原文/cyclonedds/src/security/builtin_plugins/authentication/src/authentication.c)。
- 许可与独立性：SROS2 为 Apache-2.0（见归档 [LICENSE](../上游原文/sros2/LICENSE)），CycloneDDS 为 EPL-2.0（见归档 [LICENSE](../上游原文/cyclonedds/LICENSE)），上游材料**独立归档，不并入自写 MIT 内容**。本卡代码为按公开行为自写的独立实现，项目补写部分采用 MIT。
- 官方设计文档：ROS 2 `DDS-Security integration`（<https://design.ros2.org/articles/ros2_dds_security.html>，CC BY 3.0，归档见 [ros2-dds-security-design.html](../上游原文/docs/ros2-dds-security-design.html)），其中说明 enclave 目录内 `governance.p7s` 与 `permissions.p7s` 需由 Permissions CA 签名。取得时间统一为 **2026-12-24**。适用条件：ROS 2 DDS-Security 权限设计离线审阅；正式运行须以官方 SROS2 工具链签名与 XSD 校验结果为准。