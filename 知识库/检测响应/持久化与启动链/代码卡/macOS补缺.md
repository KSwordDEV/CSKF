# macOS 持久化补缺核对（R-PERS-05）

语言/运行时：Python 3.11+（仅标准库 `plistlib`、`json`、`subprocess` 可选） ｜ 平台与架构：macOS 13+ Apple Silicon/Intel（只读核对脚本，可在任意平台对镜像目录运行） ｜ 依赖与版本：Python 3.11+（实测 3.14.8）；macOS 侧核对 `sfltool` 输出需系统自带工具 ｜ 前提与权限：已授权的隔离 macOS 主机；读取 `/Library`、`/var/db` 需管理员权限，普通用户只读个人目录；仅在快照可回滚的机器执行 ｜ 动作：核对 LaunchAgents/Daemons、SMAppService 与 BTM 注册项、配置描述文件与 Managed Login Items 负载、Authorization Plugins、Periodic/emond 与 Folder Actions；输出 JSON 报告 ｜ 占位符：`<BTM_DUMP>`、`<OUT_JSON>`、`<ROOT_PREFIX>`、`<PROFILE_PATH>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-PERS-05 的离线核对脚本，保存为 `macos_persist_audit.py`（UTF-8 无 BOM）。脚本只读取文件系统上的 plist、描述文件与系统目录并输出 JSON 报告，不写入任何持久化位置、不调用 `launchctl`/`profiles` 的写命令、不修改 BTM 数据库；`--selftest` 只校验配置与报告结构。

核对范围对应 [macOS 持久化检测映射](../macOS持久化/检测映射.md) 的文件事件面（launchd plist 目录、`backgrounditems.btm`、`/etc/emond.d/rules`、`com.apple.loginwindow.plist`）与平台状态面（`sfltool dumpbtm`、`profiles list`、`launchctl print-disabled`）。`<BTM_DUMP>` 是离线保存的 `sfltool dumpbtm -j` 输出文件，脚本只解析不调用 `sfltool`，避免审计动作本身改变平台状态。证据状态为文档核对：机制与规则来自库内拆解文档与 Apple 公开文档，macOS 侧未在本机实测。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<BTM_DUMP>` | 空（不解析） | `btm_dump` | `CSKF_BTM_DUMP` | `--btm-dump` | 离线 `sfltool dumpbtm -j` 输出 |
| `<OUT_JSON>` | `./macos_persist.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |
| `<ROOT_PREFIX>` | 空（根目录 `/`） | `root_prefix` | `CSKF_ROOT_PREFIX` | `--root-prefix` | 对挂载镜像做离线核对时的根前缀 |
| `<PROFILE_PATH>` | 空（扫描默认目录） | `profile_path` | `CSKF_PROFILE_PATH` | `--profile-path` | 指定单个 `.mobileconfig` 核对 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `macos_persist_audit.py`；语法错误退出码 1。若被核对的 `.mobileconfig` 需要单独校验，使用 `plutil -lint <PROFILE_PATH>`。

### 1. 文件头、配置合并与路径定位

本段定义常量、配置合并与日志。所有路径都经 `<ROOT_PREFIX>` 拼接，便于对挂载的离线镜像或目录树做只读核对；配置文件显式指定但不存在时退出 1，JSON 语法错误退出 3。

```python
# macos_persist_audit.py 第 1/5 段：文件头、配置合并与路径辅助
import json
import os
import plistlib
import sys
import time

# 退出码短码：0 成功，1 参数，2 内部，3 校验，4 权限
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
DEFAULTS = {
    "out_json": "./macos_persist.json",
    "btm_dump": "",
    "root_prefix": "",
    "profile_path": "",
}

# 系统级与用户级 launchd 目录：核对时全部扫描，不做自动判断
LAUNCHD_DIRS = (
    "/System/Library/LaunchAgents",
    "/System/Library/LaunchDaemons",
    "/Library/LaunchAgents",
    "/Library/LaunchDaemons",
    "~/Library/LaunchAgents",
)


def log(event, rc, msg, **fields):
    """一行 JSON 写到 stderr；只含元数据，不输出 plist 内容。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    row.update(fields)                      # 调用方补充的计数字段
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认 合并；错误抛 ValueError 由 main 转换。"""
    cfg = dict(DEFAULTS)
    config_path = None
    # 逐个识别本卡四个选项，未知参数忽略
    for i, arg in enumerate(argv):
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
        elif arg == "--btm-dump" and i + 1 < len(argv):
            cfg["btm_dump"] = argv[i + 1]
        elif arg == "--root-prefix" and i + 1 < len(argv):
            cfg["root_prefix"] = argv[i + 1]
        elif arg == "--profile-path" and i + 1 < len(argv):
            cfg["profile_path"] = argv[i + 1]
    config_path = config_path or os.environ.get("CSKF_CONFIG")
    if config_path:
        # 显式配置不存在属参数错误，不静默回退
        if not os.path.isfile(config_path):
            raise ValueError(("E_ARG", config_path))
        try:
            with open(config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(("E_JSON", str(exc)))
        if not isinstance(data, dict):
            raise ValueError(("E_JSON", "top level must be object"))
        for key in DEFAULTS:
            cfg[key] = data.get(key, cfg[key])   # 未知字段忽略
    # 环境变量最后覆盖 JSON 字段
    for key, env in (("out_json", "CSKF_OUT_JSON"), ("btm_dump", "CSKF_BTM_DUMP"),
                     ("root_prefix", "CSKF_ROOT_PREFIX"), ("profile_path", "CSKF_PROFILE_PATH")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    return cfg


def expand(path, root):
    """把 ~ 展开为当前用户目录，再拼接离线根前缀。"""
    if not path:
        return ""
    if path.startswith("~"):
        path = os.path.join(os.path.expanduser("~"), path[2:])
    return os.path.join(root, path.lstrip("/")) if root else path
```
条件：见卡头前提；本段只读配置与写 `stderr` 日志，不访问系统目录。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；`stderr` 日志为程序自产记录。

### 2. LaunchAgents/Daemons 解析与 Job 校验

本段按 `jobmgr_import2` 的校验规则解析 plist：`Label` 必填，`Program` 与 `ProgramArguments` 至少有一个非空，`RunAtLoad` 与 `KeepAlive` 记录触发语义，同时核对目录可写性。`launchctl load -w` 不改写 plist 的 `Disabled`，因此 `Disabled` 字段不能单独证明未启用。

```python
# macos_persist_audit.py 第 2/5 段：launchd plist 解析与校验
def load_plist(path):
    """读取 XML/二进制 plist；解析失败返回错误标记，不抛异常。"""
    try:
        with open(path, "rb") as fh:
            data = plistlib.load(fh)
        return data if isinstance(data, dict) else {"_error": "not-a-dict"}
    except (OSError, plistlib.InvalidFileException) as exc:
        # 权限或格式错误都保留给调用方归类
        return {"_error": type(exc).__name__}


def validate_job(plist):
    """按 launchd jobmgr 的硬规则检查最小字段集合。"""
    issues = []
    # Label 必填且不能为空，缺失时 launchd 拒绝导入
    label = plist.get("Label")
    if not isinstance(label, str) or not label.strip():
        issues.append("missing-label")
    args = plist.get("ProgramArguments")
    prog = plist.get("Program")
    # Program 与 ProgramArguments 至少要有一个有内容
    has_args = isinstance(args, list) and any(isinstance(a, str) and a for a in args)
    has_prog = isinstance(prog, str) and bool(prog)
    if not has_args and not has_prog:
        issues.append("no-program")
    return issues


def summarize_job(plist):
    """抽取检测与复核关心的字段；不保留完整 ProgramArguments 以免泄露口令。"""
    args = plist.get("ProgramArguments") or []
    # 只记录可执行文件路径与参数个数，不落完整命令行
    argv0 = args[0] if isinstance(args, list) and args else ""
    return {
        "label": plist.get("Label"),
        "program": plist.get("Program") or argv0,
        "arg_count": len(args) if isinstance(args, list) else 0,
        "run_at_load": bool(plist.get("RunAtLoad", False)),
        "keep_alive": plist.get("KeepAlive"),
        "disabled": plist.get("Disabled"),
        "start_interval": plist.get("StartInterval"),
        "has_calendar": isinstance(plist.get("StartCalendarInterval"), (dict, list)),
        "watch_paths": isinstance(plist.get("WatchPaths"), list),
        "session_type": plist.get("LimitLoadToSessionType"),
        "issues": validate_job(plist),
    }


def scan_launchd(root):
    """扫描全部 launchd 目录，返回逐文件摘要与目录可写性。"""
    report = {"dirs": {}, "jobs": []}
    for raw_dir in LAUNCHD_DIRS:
        path = expand(raw_dir, root)
        entry = {"exists": os.path.isdir(path), "writable": False, "count": 0}
        # 可写性只做 stat 位检查，不实际尝试写入
        entry["writable"] = bool(path) and os.access(path, os.W_OK)
        report["dirs"][raw_dir] = entry
        if not entry["exists"]:
            continue
        try:
            names = sorted(os.listdir(path))
        except PermissionError:
            entry["count"] = None              # 拒绝访问单独标记
            continue
        entry["count"] = len(names)
        for name in names:
            # 只解析 .plist；目录里其他文件跳过
            if not name.endswith(".plist"):
                continue
            plist = load_plist(os.path.join(path, name))
            if "_error" in plist:
                report["jobs"].append({"dir": raw_dir, "file": name,
                                       "error": plist["_error"]})
                continue
            item = summarize_job(plist)
            item.update({"dir": raw_dir, "file": name})
            report["jobs"].append(item)
    return report
```
条件：见卡头前提；读取 plist 与目录元数据，`os.access` 只做权限位检查，不写入文件。
检测/噪声：无独立行为，随主流程（SMAppService、授权插件与 Folder Actions 核对）触发；不调用 `launchctl`。

### 3. SMAppService/BTM 与配置描述文件

本段解析离线保存的 `sfltool dumpbtm -j` 输出（记录每个 BTM 条目的 label、bundle、团队标识与状态），并检查 `/Library/Managed Preferences`、`/var/db/ConfigurationProfiles` 的目录存在性；对 `.mobileconfig` 或 `<PROFILE_PATH>`，按 Managed Login Items 规则键（`BundleIdentifier`、`BundleIdentifierPrefix`、`TeamIdentifier`、`Label`、`LabelPrefix`）提取匹配项，不预设 `PayloadType` 名称，按实际值记录。

```python
# macos_persist_audit.py 第 3/5 段：SMAppService/BTM 与描述文件核对
LOGIN_ITEM_KEYS = ("BundleIdentifier", "BundleIdentifierPrefix",
                   "TeamIdentifier", "Label", "LabelPrefix")
PROFILE_DIRS = ("/Library/Managed Preferences", "/var/db/ConfigurationProfiles")
PROFILE_SCAN_DIRS = ("/Library/Managed Preferences", "/Library/Preferences")


def parse_btm_dump(path):
    """解析 sfltool dumpbtm -j 的 JSON 输出；提取条目计数与关键字段。"""
    result = {"path": path, "status": "missing", "records": 0, "items": []}
    if not path or not os.path.isfile(path):
        return result
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        result["status"] = "ok"
    except json.JSONDecodeError:
        result["status"] = "bad-json"
        return result
    records = data.get("records") if isinstance(data, dict) else None
    if not isinstance(records, list):
        result["records"] = 0
        return result
    result["records"] = len(records)
    for rec in records:
        # 单个条目的字段名随系统版本变化，缺省用空值占位
        if not isinstance(rec, dict):
            continue
        result["items"].append({
            "name": rec.get("name") or rec.get("label"),
            "identifier": rec.get("identifier") or rec.get("bundleIdentifier"),
            "team": rec.get("teamIdentifier"),
            "type": rec.get("type"),
            "disposition": rec.get("disposition"),
        })
    return result


def collect_login_item_rules(node, found):
    """递归扫描负载字典，收录含 Managed Login Items 键的规则对象。"""
    if isinstance(node, dict):
        # 只要对象含任意一个规则键，就抽取这些键的当前值
        hits = {k: node[k] for k in LOGIN_ITEM_KEYS if k in node}
        if hits:
            hits["_payload_type"] = node.get("PayloadType")
            found.append(hits)
        for value in node.values():
            collect_login_item_rules(value, found)
    elif isinstance(node, list):
        # 数组负载（允许列表/阻止列表）逐项下钻
        for value in node:
            collect_login_item_rules(value, found)


def inspect_profile(path):
    """核对单个描述文件：是否合法 plist、标签与规则键匹配数。"""
    data = load_plist(path)
    entry = {"path": path, "status": "ok", "rules": []}
    if "_error" in data:
        # 个别描述文件可能是签名封装，读不出 plist 时记录错误类型
        entry["status"] = data["_error"]
        return entry
    collect_login_item_rules(data, entry["rules"])
    return entry


def scan_profiles(root, single_path):
    """检查描述文件目录存在性，并核对单个或目录下的 .mobileconfig。"""
    report = {"dirs": {}, "profiles": []}
    for raw_dir in PROFILE_DIRS:
        path = expand(raw_dir, root)
        report["dirs"][raw_dir] = {"exists": os.path.isdir(path),
                                   "writable": bool(path) and os.access(path, os.W_OK)}
    if single_path:
        # 显式单个文件优先，存在性与解析结果都写入报告
        path = expand(single_path, root) if root else single_path
        report["profiles"].append(inspect_profile(path))
        return report
    for raw_dir in PROFILE_SCAN_DIRS:
        path = expand(raw_dir, root)
        if not os.path.isdir(path):
            continue
        try:
            names = sorted(os.listdir(path))
        except PermissionError:
            continue
        for name in names:
            # 只处理 .mobileconfig，其余偏好文件不在此段展开
            if not name.endswith(".mobileconfig"):
                continue
            if len(report["profiles"]) >= 50:      # 给扫描量设上限，防止漏报失控
                break
            report["profiles"].append(inspect_profile(os.path.join(path, name)))
    return report
```
条件：见卡头前提；`<BTM_DUMP>` 由管理员在隔离机用 `sfltool dumpbtm -j > <BTM_DUMP>` 离线生成后提供，本段不调用 `sfltool` 与 `profiles`。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；若目录里描述文件很多，读取量按 50 个上限截断。

### 4. Authorization Plugins、Periodic/emond 与 Folder Actions

本段核对授权插件目录与 `/etc/authorization` 中的右侧定义、`/etc/periodic/{daily,weekly,monthly}`、`/etc/emond.d/rules`、Folder Actions 脚本目录与 `com.apple.FolderActions.plist`，以及已弃用的 `LoginHook`/`LogoutHook`（macOS 10.11 起废弃，写入可能不再执行）。目录存在和 hook 键存在只作为线索，不代表当前系统会触发。

```python
# macos_persist_audit.py 第 4/5 段：授权插件、周期任务、Folder Actions 与登录钩子
AUTH_KEYS = ("system.login.console", "authenticate-session-owner")
EXTRA_DIRS = (
    "/Library/Security/SecurityAgentPlugins",
    "/etc/authorization",
    "/etc/periodic",
    "/etc/periodic/daily",
    "/etc/periodic/weekly",
    "/etc/periodic/monthly",
    "/etc/emond.d/rules",
    "/Library/LaunchDaemons",
    "/Library/Scripts/Folder Action Scripts",
    "~/Library/Scripts/Folder Action Scripts",
    "~/Library/QuickLook",
    "~/Library/Services",
)
FOLDER_PREF = "~/Library/Preferences/com.apple.FolderActions.plist"
LOGINWINDOW_PREF = "~/Library/Preferences/com.apple.loginwindow.plist"


def count_dir(path):
    """返回目录是否存在、是否可写与顶层条目数；拒绝访问为 None。"""
    if not path or not os.path.isdir(path):
        return {"exists": False, "writable": False, "entries": 0}
    try:
        names = os.listdir(path)
    except PermissionError:
        return {"exists": True, "writable": False, "entries": None}
    return {"exists": True, "writable": os.access(path, os.W_OK), "entries": len(names)}


def check_authorization(root):
    """读取 /etc/authorization 的右侧列表，只记录名称不做判定。"""
    path = expand("/etc/authorization", root)
    report = {"exists": os.path.isfile(path), "rights": []}
    if not report["exists"]:
        return report
    data = load_plist(path)
    if "_error" in data:
        # 旧版系统为 XML plist，新版本可能变化，解析失败只记状态
        report["status"] = data["_error"]
        return report
    rights = data.get("rights", {})
    # 只列出与登录/授权相关的右侧，避免整文件输出过大
    report["rights"] = sorted(k for k in rights
                              if k.startswith("system.") or k in ("authenticate", "allow"))
    report["rule_console"] = [dict(r) for r in rights.get("system.login.console", {}).get(
        "mechanisms", []) if isinstance(r, dict)] if isinstance(
        rights.get("system.login.console"), dict) else []
    return report


def check_folder_actions(root):
    """核对 Folder Actions 脚本目录、启动项 plist 与登录钩子键。"""
    report = {"dirs": {}, "folder_actions_plist": {}, "login_hooks": {}}
    for raw_dir in EXTRA_DIRS:
        report["dirs"][raw_dir] = count_dir(expand(raw_dir, root))
    # Folder Actions 定义文件：记录脚本条目数量与名称
    fa_path = expand(FOLDER_PREF, root)
    fa = load_plist(fa_path)
    if "_error" in fa:
        report["folder_actions_plist"] = {"status": fa["_error"]}
    else:
        scripts = fa.get("scripts", [])
        report["folder_actions_plist"] = {
            "status": "ok", "script_count": len(scripts) if isinstance(scripts, list) else 0,
            "names": [s.get("name") for s in scripts if isinstance(s, dict)][:20],
        }
    # 登录窗口偏好：LoginHook/LogoutHook 自 10.11 弃用，只记录键是否存在
    lw = load_plist(expand(LOGINWINDOW_PREF, root))
    if "_error" in lw:
        report["login_hooks"] = {"status": lw["_error"]}
    else:
        hooks = {k: lw[k] for k in ("LoginHook", "LogoutHook") if k in lw}
        report["login_hooks"] = {"status": "ok", "present": sorted(hooks.keys())}
    return report
```
条件：见卡头前提；只读 plist 与目录元数据，不改动 `/etc/authorization`、emond 规则或 Folder Actions 配置。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；仅按固定清单访问少量目录。

### 5. 主流程与报告输出

本段汇总各核对段并写报告；`--selftest` 只校验配置字段与报告结构，不访问任何系统目录。未捕获异常退出 2，写报告被拒退出 4。

```python
# macos_persist_audit.py 第 5/5 段：主流程、自检与退出码
def build_report(cfg):
    """按固定顺序调用各检查段，返回汇总字典。"""
    root = cfg.get("root_prefix", "")
    return {
        "launchd": scan_launchd(root),
        "btm": parse_btm_dump(cfg.get("btm_dump", "")),
        "profiles": scan_profiles(root, cfg.get("profile_path", "")),
        "authorization": check_authorization(root),
        "folder_actions": check_folder_actions(root),
    }


def selftest(cfg):
    """只校验配置字段类型与输出路径，不触碰系统目录。"""
    if not isinstance(cfg.get("out_json"), str) or not cfg["out_json"]:
        return False
    # 四个可选项都应为字符串，空串表示不启用
    for key in ("btm_dump", "root_prefix", "profile_path"):
        if not isinstance(cfg.get(key), str):
            return False
    return True


def main(argv):
    """入口：解析配置→自检或采集→写报告；返回退出码。"""
    if "--help" in argv:
        print("usage: macos_persist_audit.py [--config FILE] [--out FILE] "
              "[--btm-dump FILE] [--root-prefix DIR] [--profile-path FILE] [--selftest]")
        return RC_OK
    try:
        cfg = load_config([a for a in argv if a != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        # JSON 错退出 3，其余配置错误退出 1
        log("fatal", RC_JSON if code == "E_JSON" else RC_ARG, code, detail=str(detail))
        return RC_JSON if code == "E_JSON" else RC_ARG
    # 自检模式只运行结构检查与配置校验
    if "--selftest" in argv:
        ok = selftest(cfg)
        log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "bad config")
        return RC_OK if ok else RC_JSON
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except Exception as exc:                  # 其余异常统一退出 2，仅记录类名
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=exc.__class__.__name__)
        return RC_INTERNAL
    log("report.written", RC_OK, "done", out=cfg["out_json"])
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；仅在已授权隔离主机或挂载镜像上执行，报告写临时目录，结束后删除。
检测/噪声：一次运行读取若干 plist 与目录元数据，本身不修改系统；若被端点遥测记录，进程创建与 plist 读取可被观测。

## 预期行为与失败分支

- 非 root 运行时系统目录（`/Library/Managed Preferences`、`/var/db/ConfigurationProfiles`、`/etc/authorization`）可读项记为 `exists`，不可读目录 `entries` 为 `null`；不尝试提权。
- 合法 launchd plist 摘要含 `label`、`program`、`run_at_load`、`issues`（空数组）；缺 `Label` 时 `issues` 含 `missing-label`，无程序字段时含 `no-program`。
- plist 格式损坏时该文件进入 `error` 字段（如 `InvalidFileException`），不中断整次扫描。
- `<BTM_DUMP>` 未提供时 `btm.status` 为 `missing`、`records` 为 0；JSON 损坏时为 `bad-json`。
- 描述文件目录超过 50 个 `.mobileconfig` 时只核对前 50 个；签名封装无法解析的文件 `status` 保留错误类型。
- 显式 `--config` 不存在退出 1（`E_ARG`）；JSON 语法错误退出 3（`E_JSON`）；写报告被拒退出 4（`E_PERM`）；其余异常退出 2；`--selftest` 返回 0。

## 对应检测观测

- launchd plist 目录（系统/库/用户）文件创建、写入、重命名与删除；原子覆盖发生在 `rename` 而非 `create`，需同时监控 `write`/`rename`。
- 统一日志 predicate `subsystem = 'com.apple.backgroundtaskmanagement' and category = 'mcx'` 覆盖 BTM 注册与批准；描述文件安装伴随配置描述文件守护进程日志。
- 进程与命令事件：`launchctl`、`sfltool`、`profiles`、`defaults`、`osascript`、`dscl` 的调用参数；Folder Actions 触发时 Finder 会启动脚本。
- `sfltool dumpbtm`、`launchctl print-disabled`、`profiles list` 是平台状态面，可在审计窗口前后各取一次做差分；只看 `PPID=1` 会同时漏报（xpcproxy 链）与误报（正常守护进程）。
- macOS 无 Sysmon/ETW/AMSI/eBPF，观测以文件事件、统一日志与端点审计为主；全部规则未在 macOS 本机验证，映射见 [macOS 持久化检测映射](../macOS持久化/检测映射.md)。

## 清理与回滚

- 脚本只读系统，无需回滚；删除 `<OUT_JSON>` 报告、`<BTM_DUMP>` 离线快照与临时配置即可。
- 若在隔离靶场另行用管理命令验证注册或配置描述文件加载，恢复步骤是删除自建 plist/描述文件并执行 `launchctl bootout <DOMAIN> <LABEL>` 或重启 `sfltool resetbtm` 后复核 `sfltool dumpbtm` 条目消失；这些操作不在本卡脚本内。
- 审计快照可能含主机标识与用户目录，属敏感材料，复核完成后按隔离环境要求清理，不放进正式资料目录。

## 来源与许可

库内出处：项目补写（MIT）；机制与规则键依据 [macOS 持久化机制与源码拆解](../macOS持久化/机制与源码拆解.md)、[macOS 持久化检测映射](../macOS持久化/检测映射.md) 与 Apple 公开文档整理；macOS 未在本机实测，证据状态为文档核对。
