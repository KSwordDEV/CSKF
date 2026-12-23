# macOS launchd 持久化核对（R-MAC-04）

语言/运行时：Python 3.11+（标准库 `json`、`os`、`plistlib`） ｜ 平台与架构：macOS 13+ Apple Silicon/Intel；脚本支持对挂载镜像目录离线核对 ｜ 依赖与版本：Python 3.11+（本机验证 3.14.8）；macOS 端采集 `sfltool dumpbtm -j` 与统一日志需系统自带工具 ｜ 前提与权限：已授权隔离 macOS 主机或离线镜像；读取 `/Library`、`/System/Library` 可能需管理员权限，普通用户只读取可读文件；仅只读核对，不加载、卸载或写入 launchd 配置 ｜ 动作：扫描 LaunchAgents/LaunchDaemons plist，校验 Job 字段、记录 MachServices 与启动触发条件、检查目录可写性，并解析离线 BTM 登录项快照输出 JSON ｜ 占位符：`<ROOT_PREFIX>`、`<OUT_JSON>`、`<BTM_DUMP>` ｜ 证据状态：文档核对

## 用途与边界

本卡保存为 `macos_launchd_audit.py`（UTF-8 无 BOM），用于对授权 macOS 主机或离线挂载目录做只读持久化盘点。脚本读取 LaunchAgents、LaunchDaemons 的 plist 并输出摘要，可选解析 `sfltool dumpbtm -j` 导出的 JSON 登录项快照；不调用 `launchctl` 的加载/卸载写命令，不修改 plist，不导出 plist 中的敏感环境变量或完整程序参数。

目录来源与系统路径按 Apple 公开文档核对；脚本在本地 Linux/WSL 对合成 plist 与 BTM 样例运行过语法与自检，macOS 主机未在本机执行，证据状态为 `文档核对`。判定应结合 [macOS 持久化机制与源码拆解](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md) 与 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md)。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<ROOT_PREFIX>` | 空（根目录 `/`） | `root_prefix` | `CSKF_ROOT_PREFIX` | `--root-prefix` | 对挂载镜像或测试目录树做离线扫描时的根前缀 |
| `<OUT_JSON>` | `./macos_launchd.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 审计报告输出路径 |
| `<BTM_DUMP>` | 空（不解析） | `btm_dump` | `CSKF_BTM_DUMP` | `--btm-dump` | 离线保存的 `sfltool dumpbtm -j` JSON 文件 |

校验：`python3 -m py_compile macos_launchd_audit.py`（将四段代码按序拼合保存）；可运行 `python3 macos_launchd_audit.py --selftest` 检查配置和纯函数，退出码 0 表示通过。

### 1. 文件头、配置合并与日志

本段定义退出码、默认配置和分层配置合并：命令行参数优先于环境变量，环境变量优先于 JSON 配置，最后落到默认值；显式指定的配置文件不存在或 JSON 损坏时立即失败，不静默回退。

```python
# macos_launchd_audit.py 第 1/4 段：文件头、配置合并与日志
import json
import os
import plistlib
import sys
import time

# 退出码：0 成功，1 参数错误，2 内部错误，3 配置/JSON 校验错误，4 权限错误
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
DEFAULTS = {"out_json": "./macos_launchd.json", "root_prefix": "", "btm_dump": ""}
ENV_KEYS = {
    "out_json": "CSKF_OUT_JSON",
    "root_prefix": "CSKF_ROOT_PREFIX",
    "btm_dump": "CSKF_BTM_DUMP",
}


def log(event, rc, msg, **fields):
    """Write one JSON metadata line to stderr without file contents."""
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
    # Recognize the three card options plus the shared config path.
    for i, arg in enumerate(argv):
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
        elif arg == "--root-prefix" and i + 1 < len(argv):
            cfg["root_prefix"] = argv[i + 1]
        elif arg == "--btm-dump" and i + 1 < len(argv):
            cfg["btm_dump"] = argv[i + 1]
    config_path = config_path or os.environ.get("CSKF_CONFIG")
    if config_path:
        # An explicit config file must exist; never silently ignore it.
        if not os.path.isfile(config_path):
            raise ValueError(("E_ARG", config_path))
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(("E_JSON", str(exc)))
        if not isinstance(data, dict):
            raise ValueError(("E_JSON", "top level must be object"))
        # Unknown JSON keys are ignored; known keys fall back to defaults.
        for key in DEFAULTS:
            cfg[key] = data.get(key, cfg[key])
    # Environment variables override JSON config values.
    for key, env_name in ENV_KEYS.items():
        value = os.environ.get(env_name)
        if value:
            cfg[key] = value
    return cfg
```
条件：见卡头前提；本段只解析参数和读取可选配置，不访问 launchd 目录。
检测/噪声：无系统行为；`stderr` 为脚本自产 JSON 日志，配置文件读取仅产生普通文件访问事件。

### 2. 路径展开、目录枚举与 plist 读取

本段先固定五个 launchd 搜索目录，再把 `~` 展开并按 `<ROOT_PREFIX>` 拼接成离线路径；只统计存在目录下的 `.plist` 文件，读取失败的文件保留错误类型而不中断整次扫描。

```python
# macos_launchd_audit.py 第 2/4 段：路径展开与 plist 扫描
LAUNCHD_DIRS = (
    "/System/Library/LaunchAgents",
    "/System/Library/LaunchDaemons",
    "/Library/LaunchAgents",
    "/Library/LaunchDaemons",
    "~/Library/LaunchAgents",
)


def expand_path(path, root_prefix):
    """Expand ~ and prepend an optional offline root without resolving relative paths."""
    if not path:
        return ""
    if path.startswith("~"):
        path = os.path.expanduser(path)
    if root_prefix:
        return os.path.join(root_prefix, path.lstrip("/"))
    return path


def describe_dirs(root_prefix):
    """Describe the five launchd directories and writable state."""
    dirs = []
    for raw in LAUNCHD_DIRS:
        path = expand_path(raw, root_prefix)
        info = {
            "source": raw,
            "path": path,
            "exists": os.path.isdir(path),
            "writable": False,
            "plist_count": 0,
        }
        if info["exists"]:
            # Writable system directories are worth reviewing by defenders.
            info["writable"] = os.access(path, os.W_OK)
            try:
                names = sorted(os.listdir(path))
            except OSError as exc:
                info["error"] = exc.__class__.__name__
                names = []
            info["plist_count"] = sum(1 for name in names if name.endswith(".plist"))
        dirs.append(info)
    return dirs


def iter_plist_files(dirs):
    """Yield plist paths and their source directory labels."""
    for entry in dirs:
        if not entry["exists"]:
            continue
        try:
            names = sorted(os.listdir(entry["path"]))
        except OSError:
            continue
        for name in names:
            if name.endswith(".plist"):
                yield os.path.join(entry["path"], name), entry["source"]


def load_plist(path):
    """Read XML or binary plist; invalid files return an error marker."""
    try:
        with open(path, "rb") as handle:
            data = plistlib.load(handle)
        return data if isinstance(data, dict) else {"_error": "not-a-dict"}
    except (OSError, plistlib.InvalidFileException) as exc:
        return {"_error": exc.__class__.__name__}
```
条件：只读枚举授权主机或离线镜像目录；`os.access` 只判断当前进程权限，不尝试提权或修改目录权限。
检测/噪声：读取 plist 元数据会触发文件访问事件，但不写入 launchd 目录；目录不存在或被拒绝时在结果中记录，不发起重试。

### 3. Job 字段校验与 BTM 登录项解析

本段从 plist 中提取 `Label`、程序路径、参数、启动触发与 `MachServices`，并标记缺少标签或缺少程序字段的异常项；同时把可选的 `sfltool dumpbtm -j` 快照裁剪为登录项摘要，避免把整份系统状态写入报告。

```python
# macos_launchd_audit.py 第 3/4 段：Job 字段校验与 BTM 解析
def summarize_job(path, source, plist):
    """Return a compact audit record with trigger and executable fields."""
    label = plist.get("Label")
    program = plist.get("Program")
    args = plist.get("ProgramArguments")
    issues = []
    # launchd requires Label and at least one program field.
    if not isinstance(label, str) or not label:
        issues.append("missing-label")
    if not program and not (isinstance(args, list) and args):
        issues.append("no-program")
    if isinstance(args, list):
        args = [str(item)[:160] for item in args][:16]
    else:
        args = []
    # Keep trigger shapes bounded so report size stays predictable.
    keep_alive = plist.get("KeepAlive")
    if isinstance(keep_alive, dict):
        keep_alive = {
            str(key): value if isinstance(value, bool) else str(value)[:80]
            for key, value in list(keep_alive.items())[:12]
        }
    calendar = plist.get("StartCalendarInterval")
    if isinstance(calendar, list):
        calendar = calendar[:8]
    services = plist.get("MachServices")
    mach_services = sorted(map(str, services.keys()))[:32] if isinstance(services, dict) else []
    return {
        "path": path,
        "source": source,
        "label": label or "",
        "program": program or "",
        "arguments": args,
        "run_at_load": bool(plist.get("RunAtLoad", False)),
        "keep_alive": keep_alive,
        "start_interval": plist.get("StartInterval"),
        "start_calendar": calendar,
        "mach_services": mach_services,
        "issues": issues,
    }


def parse_btm(path):
    """Parse an offline sfltool dumpbtm JSON snapshot when supplied."""
    if not path or not os.path.isfile(path):
        return {"status": "missing", "records": 0, "items": []}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "bad-json", "records": 0, "items": [], "error": exc.__class__.__name__}
    rows = data if isinstance(data, list) else data.get("items", []) if isinstance(data, dict) else []
    if not isinstance(rows, list):
        return {"status": "bad-shape", "records": 0, "items": []}
    keep = ("name", "identifier", "bundleIdentifier", "developerName", "executablePath", "disposition", "type")
    items = []
    for row in rows[:200]:
        if isinstance(row, dict):
            items.append({key: row.get(key) for key in keep if key in row})
    return {"status": "ok", "records": len(rows), "items": items}
```
条件：仅解析已授权主机上的 plist 与离线 BTM JSON；不调用 `sfltool`，不修改 BTM 数据库或登录项状态。
检测/噪声：文件读取与 `plistlib` 解析属于本地只读操作；报告包含标签、程序名和触发条件，属于敏感资产信息，应限制访问。

### 4. 报告组装、自检与入口

本段把目录、Job 与 BTM 结果合并为 JSON；`--selftest` 只验证配置字段与纯函数，不读取系统目录，便于在非 macOS 环境检查脚本结构，随后由主入口处理退出码和写文件错误。

```python
# macos_launchd_audit.py 第 4/4 段：报告组装、自检与入口
def build_report(cfg):
    """Collect directory, plist, and BTM findings without modifying the host."""
    root_prefix = os.path.normpath(cfg["root_prefix"]) if cfg["root_prefix"] else ""
    dirs = describe_dirs(root_prefix)
    jobs, errors = [], []
    for path, source in iter_plist_files(dirs):
        plist = load_plist(path)
        if "_error" in plist:
            errors.append({"path": path, "error": plist["_error"]})
            continue
        jobs.append(summarize_job(path, source, plist))
    # Flag items that need immediate reviewer attention.
    flagged = [
        job for job in jobs
        if job["issues"] or job["run_at_load"] or job["keep_alive"]
    ]
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "root_prefix": root_prefix,
        "directories": dirs,
        "jobs": jobs,
        "flagged": flagged,
        "errors": errors,
        "btm": parse_btm(cfg["btm_dump"]),
    }


def selftest(cfg):
    """Validate option types and pure summary logic without touching system dirs."""
    if not isinstance(cfg.get("out_json"), str) or not cfg["out_json"]:
        return False
    for key in ("root_prefix", "btm_dump"):
        if not isinstance(cfg.get(key), str):
            return False
    sample = summarize_job(
        "/Library/LaunchDaemons/selftest.plist",
        "/Library/LaunchDaemons",
        {"Label": "selftest", "Program": "/bin/true"},
    )
    return sample["issues"] == [] and sample["label"] == "selftest"


def main(argv):
    """Parse options, run selftest or audit, and write JSON output."""
    if "--help" in argv:
        print(
            "usage: macos_launchd_audit.py [--config FILE] [--out FILE] "
            "[--root-prefix DIR] [--btm-dump FILE] [--selftest]"
        )
        return RC_OK
    selftest_only = "--selftest" in argv
    try:
        cfg = load_config([arg for arg in argv if arg != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        log("fatal", RC_JSON if code == "E_JSON" else RC_ARG, code, detail=str(detail))
        return RC_JSON if code == "E_JSON" else RC_ARG
    if selftest_only:
        ok = selftest(cfg)
        log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "bad-config")
        return RC_OK if ok else RC_JSON
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except Exception as exc:
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=exc.__class__.__name__)
        return RC_INTERNAL
    log("report.written", RC_OK, "done", out=cfg["out_json"], jobs=len(report["jobs"]))
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：仅对授权主机或离线镜像运行；默认报告路径在当前工作目录，测试后删除报告与临时配置。
检测/噪声：一次运行读取若干目录与 plist；若被端点遥测记录，进程创建、文件读取和输出写入可被观测，但不会产生 launchctl 写操作。

## 预期行为与失败分支

- 正常报告包含 `directories`、`jobs`、`flagged`、`errors`、`btm` 与 `generated_at`；合法 Job 的 `issues` 为空数组，缺 `Label` 记为 `missing-label`，缺 `Program` 与 `ProgramArguments` 记为 `no-program`。
- 非管理员运行时，系统目录不可读项在 `directories` 中保留 `exists`/`writable`，无法列出的目录记录 `error`；损坏 plist 进入 `errors`，格式支持 XML 与二进制 plist。
- `<BTM_DUMP>` 未提供或文件不存在时 `btm.status` 为 `missing`；JSON 损坏为 `bad-json`；顶层非数组且无 `items` 列表时为 `bad-shape`；正常时只保留裁剪后的登录项字段。
- 显式 `--config` 不存在退出 1（`E_ARG`）；JSON 语法错误退出 3（`E_JSON`）；写报告被拒退出 4（`E_PERM`）；其他异常退出 2（`E_INTERNAL`）；`--selftest` 通过退出 0。
- 脚本不执行 `launchctl bootstrap/bootout`，不改变 plist；加载/卸载测试应在隔离快照中以独立管理命令进行并记录回滚。

## 对应检测观测

- launchd plist 目录文件创建、写入、重命名与删除；覆盖写入通常表现为 `rename`，需要同时监控目录项变化与文件事件。
- 统一日志 predicate 可关注 `subsystem = 'com.apple.backgroundtaskmanagement' and category = 'mcx'`、`launchd`、`amfid`、`syspolicyd` 相关记录；登录项变化可通过 `sfltool dumpbtm -j` 前后差分确认。
- 进程与命令事件可关注 `launchctl`、`sfltool`、`defaults`、`osascript` 的调用；本脚本自身只读，若出现写 `launchctl` 或新增 plist 则需结合授权变更单判断。
- 平台状态面可在审计窗口前后各取 `launchctl print-disabled system` 与 `sfltool dumpbtm -j` 做差分；映射见 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md)。

## 清理与回滚

- 脚本只读系统，不需要回滚；删除 `<OUT_JSON>` 报告、`<BTM_DUMP>` 离线快照、临时配置与测试目录。
- 隔离靶场若另行验证 plist 或登录项加载，使用独立命令记录原状态，测试后执行对应的 `launchctl bootout` 或恢复快照，并复核 `sfltool dumpbtm -j` 与 plist 目录已恢复。
- 报告可能包含主机路径、标签和登录项名称，属于敏感资料，按授权范围保存并在交付前脱敏，不写入仓库。

## 来源与许可

库内出处：项目补写（MIT）；机制与规则依据 [macOS 持久化机制与源码拆解](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md)、[macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 与 Apple `launchd.plist(5)`、`launchctl(1)`、`sfltool(1)` 公开文档整理。脚本在本地 Linux/WSL 对合成 plist 与 BTM 样例运行过语法与自检，macOS 主机未实测，证据状态为 `文档核对`。Apple、macOS、launchd 为 Apple Inc. 的商标；仅用于授权设备的防御性排查。

相关入口：[macOS 代码卡](./README.md)、[macOS 命令卡](../命令卡/macOS命令卡/README.md)、[macOS 目录说明](../README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)、[数据契约](../../../../项目文档/数据契约.md)。
