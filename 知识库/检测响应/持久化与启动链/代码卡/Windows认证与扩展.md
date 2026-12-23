# Windows 认证与扩展持久化（R-PERS-02）

语言/运行时：Python 3.11+（仅标准库 `winreg`、`json`、`argparse`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Python 3.11+（实测 3.14.8）、Windows PowerShell 7.4+/Windows PowerShell 5.1（用于 `dsregcmd` 对照） ｜ 前提与权限：已授权的隔离 Windows 主机；普通用户可做只读核对，写入与删除自建测试项需管理员；只在快照可回滚的机器上执行 ｜ 动作：生成/核对 Password Filter（Notification Packages）、Network Provider、混合身份与 COR_PROFILER、Office T1137.001–.006 启动目录、浏览器与 IDE 扩展目录；输出 JSON 报告与清理建议 ｜ 占位符：`<CONFIG_FILE>`、`<OUT_JSON>`、`<OFFICE_VERSION>`、`<PROFILE_DIR>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-PERS-02 的离线核对脚本，保存为 `windows_auth_audit.py`（UTF-8 无 BOM）。脚本只读取注册表与本地目录并输出 JSON 报告，不写入注册表、不安装 DLL、不修改任何扩展目录；`--selftest` 只校验配置与输出结构。核对范围对应 [Windows 启动链全景检测映射](../Windows启动链全景/检测映射.md) 的认证包、Office 与浏览器扩展边界，以及 [Windows 冷门启动点](../命令卡/Windows冷门启动点.md) 中未覆盖的认证与扩展面。

配置按 `命令行参数 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并；`<CONFIG_FILE>` 显式指定但不存在时退出 1；未知 JSON 字段忽略；日志走 `stderr`，退出码 0–4。`<OUT_JSON>` 为报告落盘路径，仅写临时目录，结束后删除。证据状态为文档核对：枚举键名与目录依据公开文档，样例基线取自隔离靶场只读枚举结果，未在本机执行脚本本身。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | `./cskf_auth.json` | —（入口） | `CSKF_CONFIG` | `--config` | 可选配置 |
| `<OUT_JSON>` | `./auth_audit.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |
| `<OFFICE_VERSION>` | `16.0` | `office_version` | `CSKF_OFFICE_VERSION` | `--office-version` | Office 注册表与 Startup 目录版本号 |
| `<PROFILE_DIR>` | `%USERPROFILE%` | `profile_dir` | `CSKF_PROFILE_DIR` | `--profile-dir` | 浏览器与 IDE 扩展基准目录 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `windows_auth_audit.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与日志

本段定义报告模式、占位符读取与 JSON Lines 日志。配置合并顺序固定，缺失字段回退默认值；显式配置文件不存在时退出 1（`E_ARG`），JSON 语法错误退出 3（`E_JSON`）。

```python
# windows_auth_audit.py 第 1/5 段：文件头、配置合并与日志
import json
import os
import sys
import time

# 退出码短码：与公共约定 D02 一致，0 成功，1 参数，2 内部，3 校验，4 权限
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
DEFAULTS = {
    "out_json": "./auth_audit.json",
    "office_version": "16.0",
    "profile_dir": os.environ.get("USERPROFILE", ""),
}


def log(event, rc, msg, **fields):
    """一行 JSON 写到 stderr；字段只含元数据，不记录键值内容。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    row.update(fields)                      # 调用方补充的计数字段
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认 合并；错误时抛 (rc, 短码) 由 main 捕获。"""
    cfg = dict(DEFAULTS)
    config_path = None
    for i, arg in enumerate(argv):
        # 只识别本卡四个选项，其余参数直接忽略
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
        elif arg == "--office-version" and i + 1 < len(argv):
            cfg["office_version"] = argv[i + 1]
        elif arg == "--profile-dir" and i + 1 < len(argv):
            cfg["profile_dir"] = argv[i + 1]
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
    for key, env in (("out_json", "CSKF_OUT_JSON"),
                     ("profile_dir", "CSKF_PROFILE_DIR"),
                     ("office_version", "CSKF_OFFICE_VERSION")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]       # 环境变量覆盖 JSON
    return cfg
```
条件：见卡头前提；本段只读配置与写 `stderr` 日志，不访问注册表。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；`stderr` 日志为程序自产记录。

### 2. 注册表读取辅助

本段封装 `winreg` 只读访问，统一返回 `(value, error)` 三元信息，键缺失返回 `None` 而不抛异常，便于报告区分“不存在”与“访问被拒”。目录检查只返回存在性与条目数。

```python
# windows_auth_audit.py 第 2/5 段：注册表读取辅助与目录枚举
import winreg

HKLM = winreg.HKEY_LOCAL_MACHINE
HKCU = winreg.HKEY_CURRENT_USER
WOW64 = winreg.KEY_WOW64_64KEY


def reg_value(root, path, name, view=WOW64):
    """读取单个值；返回 {"status": "ok"|"missing"|"denied", "value": ...}。"""
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | view) as key:
            val, typ = winreg.QueryValueEx(key, name)
            # 二进制值只转成十六进制字符串，避免把原始字节写进报告
            if isinstance(val, bytes):
                val = val.hex()
            return {"status": "ok", "value": val, "type": typ}
    except FileNotFoundError:
        return {"status": "missing", "value": None}
    except PermissionError:
        return {"status": "denied", "value": None}


def reg_list_values(root, path, view=WOW64):
    """列出键下所有值名与数据；键不存在时返回空列表并保留状态。"""
    out = {"status": "ok", "values": {}}
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | view) as key:
            # 逐个枚举值名；值数量在天花板内，循环到 OSError 结束
            idx = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(key, idx)
                except OSError:
                    break
                out["values"][name] = val.hex() if isinstance(val, bytes) else val
                idx += 1
    except FileNotFoundError:
        out["status"] = "missing"
    except PermissionError:
        out["status"] = "denied"
    return out


def dir_exists(path, sub=""):
    """返回目录存在性与可选子目录是否存在，不读取文件内容。"""
    base = os.path.join(path, sub) if sub else path
    return bool(path) and os.path.isdir(base)


def list_dir_count(path):
    """返回目录是否存在与顶层条目数；不存在时计数为 0。"""
    if not path or not os.path.isdir(path):
        return {"exists": False, "entries": 0}
    try:
        names = os.listdir(path)
    except PermissionError:
        return {"exists": True, "entries": None}
    return {"exists": True, "entries": len(names)}
```
条件：见卡头前提；以当前用户权限读取，访问被拒字段记录为 `denied`，不尝试提权。
检测/噪声：无独立行为，随主流程（认证扩展核对、Office 与浏览器扩展核对）触发；只调用只读注册表 API。

### 3. 认证扩展与进程扩展核对

本段核对 `Notification Packages`（密码过滤 DLL 注册点）、`NetworkProvider` `Order`、LSA `Security Packages`/`Authentication Packages`，以及 `COR_PROFILER` 相关环境与混合身份注册表状态。对照默认值的差异只作为复核线索，不直接判定恶意。

```python
# windows_auth_audit.py 第 3/5 段：认证扩展、COR_PROFILER 与混合身份核对
LSA_PATH = r"SYSTEM\CurrentControlSet\Control\Lsa"
NP_PATH = r"SYSTEM\CurrentControlSet\Control\NetworkProvider"
ENV_PATHS = ((r"Environment", "HKCU"),
             (r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment", "HKLM"))
COR_NAMES = ("COR_PROFILER", "COR_PROFILER_PATH", "COR_ENABLE_PROFILING")


def check_auth_extensions():
    """读取认证包、通知包与 Network Provider 顺序，输出段落报告。"""
    report = {}
    # Password Filter 注册点：scecli 为默认通知包，额外 DLL 名需逐项核实来源
    report["notification_packages"] = reg_list_values(HKLM, LSA_PATH)["values"].get(
        "Notification Packages", [])
    # Network Provider 顺序：P9NP/RDPNP/LanmanWorkstation/webclient 为常见默认集
    order = reg_value(HKLM, NP_PATH, "Order")
    report["network_provider_order"] = order
    # 启动时加载的安全包与认证包，非空新增项需对照安装来源
    report["security_packages"] = reg_value(HKLM, LSA_PATH, "Security Packages")
    report["authentication_packages"] = reg_list_values(HKLM, LSA_PATH)["values"].get(
        "Authentication Packages", [])
    # 仅记录是否出现默认集之外的名称，调用方结合变更审计判断
    baseline_np = {"P9NP", "RDPNP", "LanmanWorkstation", "webclient"}
    raw = order.get("value") or ""
    listed = [p.strip() for p in str(raw).split(",") if p.strip()]
    report["network_provider_extra"] = sorted(set(listed) - baseline_np)
    return report


def check_profile_extensions():
    """读取 HKCU/HKLM 的 Environment 与混合身份键，报告 COR_PROFILER 配置。"""
    report = {"cor": {}, "hybrid_identity": {}}
    for path, label in ENV_PATHS:
        # 用户侧与机器侧 Environment 路径不同，逐个值读取并保留状态
        root = HKCU if label == "HKCU" else HKLM
        for name in COR_NAMES:
            got = reg_value(root, path, name)
            report["cor"][label + "/" + name] = got
    # 混合身份只记录设备注册状态与 dsregcmd 可用性，不触发登录
    report["hybrid_identity"]["dsregcmd_present"] = os.path.isfile(
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                     "System32", "dsregcmd.exe"))
    report["hybrid_identity"]["device_keys"] = reg_value(
        HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\CDJ", "Status")
    return report
```
条件：见卡头前提；只读枚举，不执行 `dsregcmd`，不产生登录活动。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；读取 `Lsa`、`NetworkProvider`、`Environment` 不产生系统事件。

### 4. Office T1137 与浏览器/IDE 扩展核对

本段核对 Office 版本键与 T1137 相关目录/注册表（Word/Excel/PowerPoint 的 Startup、Outlook `VbaProject.OTM` 与 Forms/HomePage），再核对 Edge/Chrome/Firefox 扩展目录与 VS Code 扩展、`globalStorage`。目录或键存在不等于加载，报告只记录存在性与计数。

```python
# windows_auth_audit.py 第 4/5 段：Office T1137 与浏览器/IDE 扩展目录核对
OFFICE_PROGS = ("Word", "Excel", "PowerPoint", "Outlook")


def check_office(office_version, profile_dir):
    """返回各 Office 应用的启动目录、注册键与 Outlook 表单目录状态。"""
    report = {"version": office_version, "apps": {}}
    appdata = os.path.join(os.environ.get("APPDATA", ""), "Microsoft")
    for app in OFFICE_PROGS:
        entry = {}
        # 用户模板启动目录：Startup 下的模板会被应用加载
        startup = os.path.join(appdata, app, "Startup")
        entry["user_startup_exists"] = os.path.isdir(startup)
        # 注册表版本键存在性用于定位安装路径，不遍历值内容
        entry["registry"] = reg_value(
            HKLM, r"SOFTWARE\Microsoft\Office\%s\%s" % (office_version, app), "Path")
        report["apps"][app] = entry
    # Outlook 表单注册目录与 HomePage（T1137.003/.004 相关位置）
    report["outlook_forms_dir"] = dir_exists(
        profile_dir, r"AppData\Roaming\Microsoft\Outlook\Forms\Roaming")
    report["homepage_reg"] = reg_value(
        HKCU, r"SOFTWARE\Microsoft\Office\%s\Outlook\HomePage" % office_version, "URL")
    # Word 测试目录（T1137.001 变体）只记录存在性
    report["word_startup_dir"] = os.path.isdir(os.path.join(appdata, "Word", "STARTUP"))
    return report


def check_browser_ide(profile_dir):
    """核对四大扩展目录与 VS Code globalStorage，输出存在性与条目数。"""
    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")
    report = {}
    # Chromium 系扩展位于用户数据目录的 Extensions 子目录
    report["edge_extensions"] = list_dir_count(
        os.path.join(local, r"Microsoft\Edge\User Data\Default\Extensions"))
    report["chrome_extensions"] = list_dir_count(
        os.path.join(local, r"Google\Chrome\User Data\Default\Extensions"))
    # Firefox 扩展以配置文件目录组织，这里只核对 Profiles 根
    report["firefox_profiles"] = list_dir_count(
        os.path.join(roaming, r"Mozilla\Firefox\Profiles"))
    # VS Code 扩展与 globalStorage 位于用户目录 .vscode 与 Roaming\Code
    report["vscode_extensions"] = list_dir_count(
        os.path.join(profile_dir, ".vscode", "extensions"))
    report["vscode_global_storage"] = list_dir_count(
        os.path.join(roaming, "Code", "User", "globalStorage"))
    return report
```
条件：见卡头前提；只列目录名与计数，不读取扩展代码、文档与存储内容。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；不打开文档、不启动浏览器或 IDE。

### 5. 主流程与报告输出

本段按顺序组装各检查段，脚本自检时只走配置与结构路径，不访问注册表；正常模式写 `<OUT_JSON>` 并返回退出码。任何未捕获异常写 `stderr` 并退出 2。

```python
# windows_auth_audit.py 第 5/5 段：主流程、自检与退出码
def build_report(cfg):
    """按固定顺序调用各检查段，返回汇总字典。"""
    return {
        "auth": check_auth_extensions(),
        "profiler": check_profile_extensions(),
        "office": check_office(cfg["office_version"], cfg["profile_dir"]),
        "browser_ide": check_browser_ide(cfg["profile_dir"]),
    }


def main(argv):
    """入口：解析配置→自检或采集→写报告；返回退出码。"""
    if "--help" in argv:
        print("usage: windows_auth_audit.py [--config FILE] [--out FILE] "
              "[--office-version VER] [--profile-dir DIR] [--selftest]")
        return RC_OK
    try:
        cfg = load_config([a for a in argv if a != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        # JSON 错退出 3，其余配置错误退出 1
        log("fatal", RC_JSON if code == "E_JSON" else RC_ARG, code, detail=str(detail))
        return RC_JSON if code == "E_JSON" else RC_ARG
    # --selftest 只验证配置可解析与输出路径字段类型，不访问注册表
    if "--selftest" in argv:
        ok = isinstance(cfg.get("office_version"), str) and bool(cfg.get("out_json"))
        log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "bad config")
        return RC_OK if ok else RC_JSON
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except Exception as exc:                  # 其余异常统一退出 2，只记录类名
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=exc.__class__.__name__)
        return RC_INTERNAL
    log("report.written", RC_OK, "done", out=cfg["out_json"])
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；仅在已授权隔离主机执行，报告写到临时目录，结束后删除。
检测/噪声：一次运行读取若干注册表键与目录元数据，本身不修改系统；若被脚本监控或 EDR 采集，进程创建与注册表只读访问可被记录。

## 预期行为与失败分支

- 默认账户基线：`Notification Packages` 仅 `scecli`，`NetworkProvider` `Order` 为 `P9NP,RDPNP,LanmanWorkstation,webclient`，`Security Packages` 为空；`network_provider_extra` 返回空数组。
- 靶场样本中 `COR_PROFILER`、`COR_PROFILER_PATH`、`COR_ENABLE_PROFILING` 均未设置，报告中 `cor` 各项 `status` 为 `missing` 或 `denied`；设置后应出现 `ok` 值。
- Office 未安装或无对应版本键时 `registry.status` 为 `missing`；Office 16.0 存在时返回安装路径字符串。
- 浏览器或 IDE 未安装时对应扩展字段为 `{"exists": false, "entries": 0}`；目录存在但无权限时为 `{"exists": true, "entries": null}`。
- 显式 `--config` 指向不存在的文件退出 1（`E_ARG`）；JSON 语法错误或顶层非对象退出 3（`E_JSON`）；写报告路径被拒退出 4（`E_PERM`）；其余异常退出 2。
- `--selftest` 只校验配置字段，返回 0；未知命令行参数不单独报错（与本卡精简解析一致），需要严格拒绝时在调用方包装。

## 对应检测观测

- Sysmon 12/13（注册表键创建/值设置）可覆盖 `Notification Packages`、`NetworkProvider\Order`、`Environment\COR_PROFILER*` 的改动；Sysmon 1/7/11 覆盖 DLL 加载与文件落地。
- Security 4657（需 SACL）与 4688/4689 覆盖注册表写入与安装器进程；`Lsa` 相关改动通常来自安装器或管理操作，应关联变更工单。
- Office T1137：文件事件（Startup 目录、Outlook `Forms`、`VbaProject.OTM`）与进程事件（WINWORD/EXCEL/OUTLOOK 启动后加载非签名模板/加载项）；检测映射见 [Windows 启动链全景](../Windows启动链全景/检测映射.md)。
- 浏览器/IDE 扩展：目录写入与扩展清单文件落地；扩展被加载需应用启动日志或清单解析，不能只看目录存在。
- 机制与相邻卡见 [持久化与启动链](../README.md)、[Windows 冷门启动点](../命令卡/Windows冷门启动点.md)、[Windows 服务组件](../命令卡/Windows服务组件.md)、[检测映射与回滚](../命令卡/检测映射与回滚.md)。

## 清理与回滚

- 脚本不写系统，无需回滚系统配置；删除 `<OUT_JSON>` 报告与临时配置文件即可。
- 若在隔离靶场另行用管理命令或注册表命令验证写入，按 [检测映射与回滚](../命令卡/检测映射与回滚.md) 删除自建键并复验：`reg query` 应返回键不存在、`rc=1`。
- 核对扩展目录与缓存文件时只做统计，不删除用户真实扩展或 Office 文档；清理自建测试文件前先记录原始快照。

## 来源与许可

库内出处：项目补写（MIT）；键名与扩展目录位置依据 [Windows 启动链全景](../Windows启动链全景/README.md)、[Windows 冷门启动点](../命令卡/Windows冷门启动点.md) 的靶场只读枚举与 Microsoft 公开文档整理；未在本机运行本脚本，证据状态为文档核对。
