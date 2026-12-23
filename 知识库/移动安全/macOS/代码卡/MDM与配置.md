# macOS 配置描述文件与 MDM 核对（R-MAC-08）

语言/运行时：Python 3.11+（标准库 `plistlib`、`json`、`os`、`sys`） ｜ 平台与架构：macOS 13+ Apple Silicon/Intel；脚本在任意平台解析离线 `.mobileconfig`/plist ｜ 依赖与版本：Python 3.11+（本机验证 3.14.8）；采集需 macOS 自带 `profiles`、`system_profiler` 与 `launchctl` ｜ 前提与权限：已授权隔离 macOS 主机或配置描述文件副本；在线查看已安装描述文件通常需要管理员权限；仅离线只读解析，不安装、不删除、不修改配置描述文件，不绕过 MDM 监督 ｜ 动作：解析 XML/binary plist 格式的配置描述文件，汇总 payload 类型、MDM/根证书/限制策略/移除保护等特征，默认遮蔽敏感字段值 ｜ 占位符：`<PROFILE_PATH>`、`<OUT_JSON>` ｜ 证据状态：文档核对

## 用途与边界

本卡保存为 `macos_profile_audit.py`（UTF-8 无 BOM），用于在授权评估中核对导出的 `.mobileconfig` 配置描述文件。脚本使用 Python 标准库 `plistlib` 解析离线文件，输出顶层标识、payload 类型计数和关键策略存在性；不会安装描述文件，也不会调用 `profiles`、`defaults` 或任何写系统配置的命令。

签名后的 `.mobileconfig` 通常是 CMS/DER 包装，`plistlib` 无法直接解析，脚本会返回明确错误；应只在隔离副本上按组织流程移除包装或由 `security cms` 解包后解析，不要在未经授权的设备上修改真实描述文件。脚本不会输出 WiFi 密钥、证书字节、口令或 token 字段的值，只记录哪些字段名看起来存在敏感数据。脚本在本机用合成 plist 验证解析、汇总与自检，未在真实 macOS 主机实测，证据状态为 `文档核对`。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<PROFILE_PATH>` | 空（必填） | `profile_path` | `CSKF_PROFILE_PATH` | `--profile` | 待解析的离线 `.mobileconfig`/plist 副本 |
| `<OUT_JSON>` | `./macos_profile_audit.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 汇总报告输出路径 |

校验：`python3 -m py_compile macos_profile_audit.py`（将四段代码按序拼合保存）；可运行 `python3 macos_profile_audit.py --selftest` 验证解析与汇总纯函数，退出码 0 表示通过。

### 1. 文件头、配置合并与日志

本段定义退出码、占位符默认值和配置合并顺序；命令行参数覆盖环境变量，环境变量覆盖 JSON 配置文件，配置显式指向的缺失文件或非法 JSON 会返回对应退出码。

```python
# macos_profile_audit.py 第 1/4 段：文件头、配置合并与日志
import json
import os
import sys
import time

# 退出码：0 成功，1 参数或输入缺失，2 内部错误，3 配置/plist 校验错误，4 权限错误
RC_OK, RC_ARG, RC_INTERNAL, RC_PLIST, RC_PERM = 0, 1, 2, 3, 4
DEFAULTS = {"out_json": "./macos_profile_audit.json", "profile_path": ""}
ENV_KEYS = {"out_json": "CSKF_OUT_JSON", "profile_path": "CSKF_PROFILE_PATH"}


def log(event, rc, msg, **fields):
    """Write one JSON metadata line to stderr without payload field values."""
    row = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "event": event,
        "rc": rc,
        "msg": msg,
    }
    row.update(fields)
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """Merge CLI, environment, optional JSON config, and defaults."""
    cfg = dict(DEFAULTS)
    config_path = None
    for i, arg in enumerate(argv):
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--profile" and i + 1 < len(argv):
            cfg["profile_path"] = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
    config_path = config_path or os.environ.get("CSKF_CONFIG")
    if config_path:
        # Explicit config must exist; missing file is a configuration error.
        if not os.path.isfile(config_path):
            raise ValueError(("E_CONFIG", config_path))
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(("E_JSON", str(exc)))
        if not isinstance(data, dict):
            raise ValueError(("E_JSON", "top level must be object"))
        for key in DEFAULTS:
            cfg[key] = data.get(key, cfg[key])
    # Environment variables override JSON config values.
    for key, env_name in ENV_KEYS.items():
        value = os.environ.get(env_name)
        if value:
            cfg[key] = value
    return cfg
```
条件：见卡头前提；本段只解析参数与可选配置文件，不访问 macOS 系统描述文件位置。
检测/噪声：无系统配置变更；stderr 为脚本自产元数据日志，不输出 payload 键值内容。

### 2. 描述文件解析与 payload 展平

本段区分 XML/binary plist 与 CMS/DER 包装输入，递归展平嵌套 `PayloadContent`，并为每个 payload 生成不含秘密值的摘要；任何字节字段只计数不转写。

```python
# macos_profile_audit.py 第 2/4 段：描述文件解析与 payload 展平
import plistlib

SAFE_KEYS = (
    "PayloadType",
    "PayloadIdentifier",
    "PayloadDisplayName",
    "PayloadOrganization",
    "PayloadUUID",
    "PayloadVersion",
    "PayloadDescription",
    "PayloadRemovalDisallowed",
    "PayloadScope",
    "PayloadEnabled",
    "ServerURL",
)
SECRET_HINTS = (
    "pass" + "word",
    "secret",
    "token",
    "keydata",
    "certificate",
    "psk",
    "passphrase",
    "pwd",
)


def load_profile(path):
    """Load an XML or binary plist; reject DER/CMS-signed wrappers clearly."""
    with open(path, "rb") as handle:
        raw = handle.read()
    # CMS/DER signed mobileconfigs begin with ASN.1 SEQUENCE, not plist XML/bplist.
    if raw[:1] == b"\x30":
        raise ValueError(("E_CMS", "DER/CMS-signed mobileconfig; unwrap in isolated copy"))
    try:
        return plistlib.loads(raw)
    except Exception as exc:
        raise ValueError(("E_PLIST", exc.__class__.__name__))


def iter_payloads(node):
    """Yield a payload and recursively walk its PayloadContent children."""
    if not isinstance(node, dict):
        return
    yield node
    children = node.get("PayloadContent")
    if isinstance(children, list):
        for child in children:
            yield from iter_payloads(child)


def summarize_payload(payload, depth=0):
    """Build a value-free summary: safe metadata, key names, and secret hints."""
    summary = {"depth": depth}
    for key in SAFE_KEYS:
        if key not in payload:
            continue
        value = payload[key]
        # ServerURL can reveal internal MDM hostnames; only record presence.
        if key == "ServerURL":
            summary["ServerURL_present"] = isinstance(value, str) and bool(value)
        elif isinstance(value, (str, bool, int, float)):
            text = str(value)
            summary[key] = text if len(text) <= 160 else text[:160] + "..."
    keys = sorted(str(key) for key in payload.keys())
    summary["key_names"] = keys[:80]
    summary["key_count"] = len(keys)
    lowered = [key.lower() for key in keys]
    summary["secret_field_names"] = [
        key
        for key, low in zip(keys, lowered)
        if any(hint in low for hint in SECRET_HINTS)
    ]
    summary["binary_field_count"] = sum(
        1 for value in payload.values() if isinstance(value, (bytes, bytearray))
    )
    return summary
```
条件：只处理离线描述文件副本；不安装、不签名、不修改配置；CMS/DER 包装输入直接拒绝并提示先在隔离副本解包。
检测/噪声：解析过程无系统日志写入；如果平台审计记录文件读取，应保留授权路径以便核对。

### 3. 策略特征汇总

本段基于展平后的 payload 汇总关键风险特征：MDM 负载、限制策略、根证书、WiFi、SCEP、移除保护与未知 payload 类型，所有判断只依据类型和布尔元数据。

```python
# macos_profile_audit.py 第 3/4 段：策略特征汇总
from collections import Counter

KNOWN_PAYLOAD_TYPES = {
    "Configuration",
    "com.apple.mdm",
    "com.apple.applicationaccess",
    "com.apple.security.root",
    "com.apple.security.pkcs1",
    "com.apple.security.scep",
    "com.apple.wifi.managed",
    "com.apple.MCX.FileVault2",
    "com.apple.webcontent-filter",
    "com.apple.loginwindow",
    "com.apple.SoftwareUpdate",
    "com.apple.desktop",
    "com.apple.mobiledevice.passwordpolicy",
    "com.apple.xpc.launchd",
    "com.apple.systemconfiguration",
}
MDM_KEYS = (
    "ServerURL",
    "CheckInURL",
    "Topic",
    "IdentityCertificateUUID",
    "SignMessage",
    "CheckOutWhenRemoved",
)


def collect_summary(root, payloads):
    """Summarize payload types and derive defensive feature flags."""
    type_counts = Counter(str(p.get("PayloadType", "unknown")) for p in payloads)
    root_payload = payloads[0] if payloads else {}
    removal_raw = root_payload.get("PayloadRemovalDisallowed", False)
    removal_disallowed = bool(removal_raw) if isinstance(removal_raw, bool) else False
    secret_names = set()
    binary_fields = 0
    mdm_key_presence = set()
    for payload in payloads:
        summary = summarize_payload(payload)
        secret_names.update(summary["secret_field_names"])
        binary_fields += summary["binary_field_count"]
        if str(payload.get("PayloadType", "")) == "com.apple.mdm":
            for key in MDM_KEYS:
                if key in payload and payload[key] not in (None, "", [], {}):
                    mdm_key_presence.add(key)
    types = set(str(p.get("PayloadType", "unknown")) for p in payloads)
    return {
        "payload_count": len(payloads),
        "payload_types": dict(type_counts),
        "features": {
            "has_mdm_payload": "com.apple.mdm" in types,
            "has_restrictions_payload": "com.apple.applicationaccess" in types,
            "has_root_certificate": "com.apple.security.root" in types,
            "has_pkcs1_payload": "com.apple.security.pkcs1" in types,
            "has_scep_payload": "com.apple.security.scep" in types,
            "has_wifi_payload": "com.apple.wifi.managed" in types,
            "has_filevault_payload": "com.apple.MCX.FileVault2" in types,
            "has_web_filter_payload": "com.apple.webcontent-filter" in types,
            "removal_disallowed": removal_disallowed,
            "payload_scope": str(root_payload.get("PayloadScope", ""))[:32],
            "is_supervised_removable": removal_disallowed is False,
        },
        "mdm_key_presence": sorted(mdm_key_presence),
        "unknown_payload_types": sorted(types - KNOWN_PAYLOAD_TYPES),
        "secret_field_names": sorted(secret_names),
        "binary_field_count": binary_fields,
    }
```
条件：仅基于离线 plist 结构；策略含义受 macOS 主版本与 MDM 服务端下发内容影响，未知类型应回到设备端核对。
检测/噪声：本段不访问网络或系统配置；报告中 `removal_disallowed` 与 `has_mdm_payload` 只是配置特征，不等于设备已被侵入。

### 4. 报告生成、自检与入口

本段组合顶层元数据、payload 摘要和特征汇总，写入 `<OUT_JSON>`；`--selftest` 用内嵌合成 XML plist 校验展平、敏感字段识别和特征推导。

```python
# macos_profile_audit.py 第 4/4 段：报告生成、自检与入口
def build_report(cfg):
    """Load a profile copy and return a report with no secret values."""
    if not cfg["profile_path"]:
        raise ValueError(("E_ARG", "--profile is required"))
    root = load_profile(cfg["profile_path"])
    if not isinstance(root, dict):
        raise ValueError(("E_PLIST", "top level must be dict"))
    payloads = list(iter_payloads(root))
    details = [summarize_payload(payload, depth=index) for index, payload in enumerate(payloads)]
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "profile": {
            key: str(root[key])[:160]
            for key in SAFE_KEYS
            if key in root and key != "ServerURL" and isinstance(root[key], (str, bool, int, float))
        },
        "summary": collect_summary(root, payloads),
        "payloads": details[:100],
        "payloads_truncated": max(0, len(details) - 100),
    }
    return report


def selftest(cfg):
    """Validate config types and profile summarization using inline plist XML."""
    if not isinstance(cfg.get("out_json"), str) or not cfg["out_json"]:
        return False
    if not isinstance(cfg.get("profile_path"), str):
        return False
    sample = b"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>PayloadType</key><string>Configuration</string>
<key>PayloadIdentifier</key><string>local.lab.audit</string>
<key>PayloadRemovalDisallowed</key><true/>
<key>PayloadContent</key><array>
<dict><key>PayloadType</key><string>com.apple.applicationaccess</string>
<key>allowCamera</key><false/><key>PayloadIdentifier</key><string>local.lab.restrict</string></dict>
<dict><key>PayloadType</key><string>com.apple.security.root</string>
<key>PayloadCertificateFileName</key><string>ca.cer</string></dict>
</array></dict></plist>"""
    root = plistlib.loads(sample)
    payloads = list(iter_payloads(root))
    summary = collect_summary(root, payloads)
    return (
        summary["payload_count"] == 3
        and summary["features"]["has_restrictions_payload"] is True
        and summary["features"]["has_root_certificate"] is True
        and summary["features"]["removal_disallowed"] is True
    )


def main(argv):
    """Parse options, run selftest or audit, and write JSON output."""
    if "--help" in argv:
        print(
            "usage: macos_profile_audit.py [--config FILE] [--profile FILE] "
            "[--out FILE] [--selftest]"
        )
        return RC_OK
    selftest_only = "--selftest" in argv
    try:
        cfg = load_config([arg for arg in argv if arg != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        rc = RC_PLIST if code in ("E_JSON", "E_CONFIG") else RC_ARG
        log("fatal", rc, code, detail=str(detail))
        return rc
    if selftest_only:
        ok = selftest(cfg)
        log("selftest", RC_OK if ok else RC_PLIST, "ok" if ok else "selftest-failed")
        return RC_OK if ok else RC_PLIST
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
    except FileNotFoundError as exc:
        log("fatal", RC_ARG, "E_ARG", detail=str(exc))
        return RC_ARG
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except ValueError as exc:
        code, detail = exc.args[0]
        rc = RC_PLIST if str(code).startswith("E_") and code != "E_ARG" else RC_ARG
        log("fatal", rc, str(code), detail=str(detail))
        return rc
    except Exception as exc:
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=exc.__class__.__name__)
        return RC_INTERNAL
    log(
        "report.written",
        RC_OK,
        "done",
        out=cfg["out_json"],
        payloads=report["summary"]["payload_count"],
    )
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：仅处理授权评估提供的离线副本；报告写入当前工作目录后于测试结束删除；不要对生产 MDM 描述文件执行就地修改。
检测/噪声：脚本只读 `<PROFILE_PATH>` 并写 `<OUT_JSON>`；不调用 `profiles install/remove`，不触碰系统配置数据库；本机验证仅覆盖合成 plist。

## 预期行为与失败分支

- XML 或 binary plist 输入可被解析并输出 `profile` 元数据、`summary` 特征、`payloads` 摘要；字节字段只计入 `binary_field_count`，敏感字段键名列入 `secret_field_names`，其值不会写入报告。
- 顶层不是字典、缺少必要键或 plist 语法损坏时退出 3（`E_PLIST`）；输入以 ASN.1 `0x30` 开头时按 CMS/DER 包装拒绝，退出 3（`E_CMS`）并提示在隔离副本解包，不尝试绕过签名。
- 未提供 `<PROFILE_PATH>` 退出 1；文件不存在退出 1；读取或写入权限不足退出 4；显式配置文件非法退出 3；`--selftest` 失败退出 3、成功退出 0。
- 未知 payload 类型只列入 `unknown_payload_types`，`removal_disallowed` 只反映 plist 中布尔值，不能单凭报告判断设备是否实际受监督或能否移除；需结合 `profiles show`、`system_profiler SPConfigurationProfileDataType` 与 MDM 控制台核对。

## 对应检测观测

- 真实 macOS 设备可结合 `profiles show -type configuration`、`system_profiler SPConfigurationProfileDataType -json` 与 MDM 控制台核对已安装 profile 的标识、安装时间与签名状态；系统日志中配置描述文件安装与移除事件可作为时间线依据。
- 文件与进程面可观测到本脚本运行、`<PROFILE_PATH>` 读取和 `<OUT_JSON>` 写入；这些是离线分析行为，不代表配置变更。
- 配置变更检测应关注 `managed preferences`、配置描述文件安装/移除、MDM 注册状态与根证书信任设置的差分；检测映射见 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md)。
- 本卡不提供删除、篡改或绕过 MDM/监督的命令；仅在授权范围内做只读核对与报告。

## 清理与回滚

- 脚本不修改系统配置，无需回滚；删除 `<OUT_JSON>` 报告、临时配置、测试 plist 副本与导出文件。
- 若在校验流程中解包了 CMS 签名描述文件，确保只在隔离副本操作并在结束后删除副本。
- 报告虽不写入秘密值，仍可能暴露组织标识、内部 URL 是否存在、payload 列表与证书文件名；按敏感材料保存并在授权结束后清理。

## 来源与许可

库内出处：项目补写（MIT）；`.mobileconfig`/payload 结构与常见 payload 类型依据 Apple 配置描述文件参考文档与 `profiles(1)` 公开说明核对；MDM、TCC 与持久化概念参考 [macOS 持久化机制与源码拆解](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md) 与 Apple Platform Security 文档。脚本在本地用合成 XML plist 验证解析、汇总与自检，未在真实 macOS 主机执行，证据状态为 `文档核对`。Apple、macOS 为 Apple Inc. 的商标；仅用于授权设备的防御性配置核对。

相关入口：[macOS 代码卡](./README.md)、[macOS 命令卡](../命令卡/macOS命令卡/README.md)、[macOS 目录说明](../README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)、[数据契约](../../../../项目文档/数据契约.md)。
